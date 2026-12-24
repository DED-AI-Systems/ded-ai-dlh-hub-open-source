"""Ponta a ponta com o schema do Supabase: o painel (RPCs, como admin da organização) monta fonte,
destino e conexão; o worker testa, lista as tabelas, sincroniza para o lakehouse e para um
Postgres, com LGPD e incremental."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from conftest import requires_pg
from sqlalchemy import create_engine, text

ORIGEM = os.environ.get("HUB_TEST_SOURCE_PG", "")  # host:porta de um Postgres com o banco "origem"
ADMIN = "00000000-0000-0000-0000-00000000000a"
ORG = "10000000-0000-0000-0000-00000000000a"


def como_admin(conn):
    conn.execute(
        text("select set_config('request.jwt.claims', :c, true)"),
        {"c": json.dumps({"sub": ADMIN, "role": "authenticated", "email": "admin@padaria.com"})},
    )


def preparar_bancos(host, port):
    """Origem com 2 pedidos (CPF, e-mail e nome) e destino vazio, recriados a cada execução."""
    with create_engine(f"postgresql+psycopg://postgres@{host}:{port}/origem").begin() as conn:
        conn.execute(text("drop schema if exists vendas cascade; create schema vendas"))
        conn.execute(
            text("""create table vendas.pedidos (id serial primary key, cliente text, cpf text, email text,
                             valor numeric(12,2), atualizado_em timestamp not null)""")
        )
        conn.execute(
            text("""insert into vendas.pedidos (cliente, cpf, email, valor, atualizado_em) values
                             ('Ana Souza', '123.456.789-01', 'ana@exemplo.com', 10, '2026-12-01'),
                             ('Bruno Lima', '987.654.321-00', 'bruno@exemplo.com', 20, '2026-12-02')""")
        )
    with create_engine(f"postgresql+psycopg://postgres@{host}:{port}/destino").begin() as conn:
        conn.execute(text("drop schema if exists hub cascade"))


@requires_pg
@pytest.mark.skipif(not ORIGEM, reason="defina HUB_TEST_SOURCE_PG")
def test_fluxo_completo(db, tmp_path):
    from hub.connectors.registry import publish_catalog
    from hub.db import session_scope
    from hub.engine.worker import process_once

    host, port = ORIGEM.split(":")
    preparar_bancos(host, port)
    with session_scope() as s:
        assert publish_catalog(s) >= 15
    with db.begin() as conn:
        conn.execute(text("insert into auth.users (id, email) values (:u, 'admin@padaria.com')"), {"u": ADMIN})
        conn.execute(
            text("""insert into "HubDedAI".organizacoes (id, nome, plano_id, status)
                             values (:o, 'Padaria São João', 'profissional', 'ativa')"""),
            {"o": ORG},
        )
        conn.execute(
            text("""insert into "HubDedAI".membros (organizacao_id, user_id, papel) values (:o, :u, 'admin')"""),
            {"o": ORG, "u": ADMIN},
        )

    # 1. Cliente envia o acesso ao banco pelo link (anônimo); senha vai para o Vault.
    with db.begin() as conn:
        como_admin(conn)
        token = conn.execute(
            text("""select "HubDedAI".criar_pedido_credenciais(:o, 'postgres', 'ERP', '')"""), {"o": ORG}
        ).scalar()
        conn.execute(text("select set_config('request.jwt.claims', '{\"role\":\"anon\"}', true)"))
        fonte = conn.execute(
            text("""select "HubDedAI".enviar_credenciais(:t, cast(:v as jsonb))"""),
            {
                "t": token,
                "v": json.dumps(
                    {
                        "host": host,
                        "port": int(port),
                        "database": "origem",
                        "username": "postgres",
                        "password": "qualquer",
                    }
                ),
            },
        ).scalar()["fonte_id"]
        segredo = conn.execute(
            text("""select config::text from "HubDedAI".fontes where id = :f"""), {"f": fonte}
        ).scalar()
        assert "qualquer" not in segredo

    # 2. Worker testa a fonte (tarefa criada pelo envio) e lista as tabelas a pedido do painel.
    process_once()
    with db.begin() as conn:
        como_admin(conn)
        conn.execute(text("""select "HubDedAI".pedir_tarefa('listar_streams', :f)"""), {"f": fonte})
    process_once()
    with db.connect() as conn:
        ok, catalogo = conn.execute(
            text("""select ultimo_teste_ok, catalogo from "HubDedAI".fontes where id = :f"""), {"f": fonte}
        ).one()
        assert ok
        pedidos = next(s for s in catalogo["streams"] if s["name"] == "vendas.pedidos")
        assert pedidos["primary_key"] == ["id"]

    # 3. Destinos e conexões pelo painel (RPC grava o segredo do Postgres de destino no Vault).
    streams = json.dumps(
        [
            {
                "name": "vendas.pedidos",
                "selected": True,
                "sync_mode": "incremental",
                "cursor": "atualizado_em",
                "primary_key": ["id"],
            }
        ]
    )
    with db.begin() as conn:
        como_admin(conn)
        lake = conn.execute(
            text("""select "HubDedAI".salvar_destino(null, :o, 'Lakehouse', 'lakehouse',
                                    cast(:c as jsonb), '{}')"""),
            {"o": ORG, "c": json.dumps({"uri": str(tmp_path / "lake")})},
        ).scalar()
        pg = conn.execute(
            text("""select "HubDedAI".salvar_destino(null, :o, 'BI', 'postgres_destino', cast(:c as jsonb),
                                  '{"password": "x"}')"""),
            {
                "o": ORG,
                "c": json.dumps(
                    {"host": host, "port": int(port), "database": "destino", "username": "postgres", "schema": "hub"}
                ),
            },
        ).scalar()
        c1 = conn.execute(
            text("""insert into "HubDedAI".conexoes (organizacao_id, nome, fonte_id, destino_id, streams,
                                  agenda, politica_pii, excecoes_pii)
                                  values (:o, 'Pedidos ERP', :f, :d, cast(:s as jsonb), '0 6 * * *', 'mask', '{"email": "hash"}')
                                  returning id"""),
            {"o": ORG, "f": fonte, "d": lake, "s": streams},
        ).scalar()
        c2 = conn.execute(
            text("""insert into "HubDedAI".conexoes (organizacao_id, nome, fonte_id, destino_id, streams, politica_pii)
                                  values (:o, 'Pedidos BI', :f, :d, cast(:s as jsonb), 'drop') returning id"""),
            {"o": ORG, "f": fonte, "d": pg, "s": streams},
        ).scalar()
        # Estas duas rodam no worker (o padrão é o Airflow: DAG gerada do banco, ver ded-ai-dlh-airflow).
        conn.execute(text("""reset role"""))
        conn.execute(
            text("""update "HubDedAI".processos set orquestrador = 'worker' where conexao_id in (:a, :b)"""),
            {"a": c1, "b": c2},
        )
        como_admin(conn)
        conn.execute(text("""select "HubDedAI".executar_conexao(:c)"""), {"c": c1})
        conn.execute(text("""select "HubDedAI".executar_conexao(:c)"""), {"c": c2})
    while process_once():
        pass

    with db.connect() as conn:
        rows = conn.execute(
            text("""select conexao_id, status, linhas, estatisticas, log, erro
                                    from "HubDedAI".execucoes""")
        ).all()
        assert {r.status for r in rows} == {"ok"}, [(r.erro, r.log) for r in rows]
        e1 = next(r for r in rows if r.conexao_id == c1)
        stats = e1.estatisticas["vendas.pedidos"]
        assert e1.linhas == 2 and stats["pii"]["cpf"] == {"tipo": "cpf", "politica": "mask"}
        assert stats["pii"]["email"]["politica"] == "hash"
        assert conn.execute(text("""select count(*) from "HubDedAI".tarefas where status <> 'ok'""")).scalar() == 0

    part = next(Path(tmp_path / "lake").rglob("dt=*"))
    table = pq.read_table(next(part.glob("*.parquet")))
    assert sorted(table["cpf"].to_pylist()) == ["***.456.789-**", "***.654.321-**"]
    assert all(len(v) == 64 for v in table["email"].to_pylist())
    manifest = json.loads((part / "_manifest.json").read_text())
    assert {c["name"]: c["pii_policy"] for c in manifest["contract"]["schema"] if c["pii"]} == {
        "cliente": "mask",
        "cpf": "mask",
        "email": "hash",
    }

    dest = create_engine(f"postgresql+psycopg://postgres@{host}:{port}/destino")
    with dest.connect() as conn:
        assert conn.execute(text("select count(*) from hub.pedidos_bi__vendas_pedidos")).scalar() == 2

    # 4. Incremental: só a linha nova/alterada vai; no Postgres, upsert pela chave.
    origem = create_engine(f"postgresql+psycopg://postgres@{host}:{port}/origem")
    with origem.begin() as conn:
        conn.execute(text("update vendas.pedidos set valor = 999, atualizado_em = '2026-12-05 10:00' where id = 1"))
        conn.execute(
            text("insert into vendas.pedidos (cliente, valor, atualizado_em) values ('Carla', 5, '2026-12-06')")
        )
    with db.begin() as conn:
        como_admin(conn)
        conn.execute(text("""select "HubDedAI".executar_conexao(:c)"""), {"c": c2})
    process_once()
    with dest.connect() as conn:
        assert conn.execute(text("select count(*) from hub.pedidos_bi__vendas_pedidos")).scalar() == 3
        assert conn.execute(text("select valor from hub.pedidos_bi__vendas_pedidos where id = 1")).scalar() == 999
    with db.connect() as conn:
        estado = conn.execute(
            text("""select estado from "HubDedAI".estados_stream where conexao_id = :c"""), {"c": c2}
        ).scalar()
        assert estado["value"].startswith("2026-12-06")

    # 5. Organização suspensa: a execução falha com aviso claro.
    with db.begin() as conn:
        conn.execute(text("""update "HubDedAI".organizacoes set status = 'suspensa' where id = :o"""), {"o": ORG})
        conn.execute(
            text("""insert into "HubDedAI".execucoes (conexao_id, organizacao_id) values (:c, :o)"""),
            {"c": c1, "o": ORG},
        )
    process_once()
    with db.connect() as conn:
        erro = conn.execute(text("""select erro from "HubDedAI".execucoes where status = 'falhou'""")).scalar()
        assert "suspensa" in erro
