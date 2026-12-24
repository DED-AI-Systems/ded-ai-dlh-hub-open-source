"""Destinos relacionais e não relacionais: full_refresh troca tudo, incremental faz upsert pela chave.

SQLite e DynamoDB (moto) rodam sempre. MySQL, MongoDB e OpenSearch rodam quando as variáveis
HUB_TESTE_MYSQL, HUB_TESTE_MONGO e HUB_TESTE_BUSCA apontam para um servidor de teste.
"""

from __future__ import annotations

import os
from datetime import datetime

import pyarrow as pa
import pytest

from hub.connectors.base import WriteContext
from hub.connectors.registry import DESTINATIONS


def ctx(modo: str, run: str, pk=("id",)) -> WriteContext:
    return WriteContext("c1", "aurora", "x1", "erp", "clientes", modo, list(pk), run, "2026-12-24", "postgres")


def lote(linhas):
    return pa.table(
        {
            "id": pa.array([r[0] for r in linhas], pa.int64()),
            "nome": pa.array([r[1] for r in linhas], pa.string()),
            "ativo": pa.array([True] * len(linhas), pa.bool_()),
            "valor": pa.array([1.5] * len(linhas), pa.float64()),
            "criado": pa.array([datetime(2026, 12, 1, 10)] * len(linhas), pa.timestamp("us")),
        }
    )


def gravar(dest, modo, run, linhas, extra=False):
    t = lote(linhas)
    if extra:
        t = t.append_column("cidade", pa.array(["BH"] * len(linhas)))
    w = dest.open_stream(ctx(modo, run), t.schema)
    w.write(t)
    return w.close()


def ciclo(dest, ler):
    dest.check()
    assert gravar(dest, "full_refresh", "r1", [(1, "a"), (2, "b"), (3, "c")]).rows == 3
    assert ler() == {1: "a", 2: "b", 3: "c"}
    gravar(dest, "incremental", "r2", [(2, "B"), (4, "d")], extra=True)  # upsert + coluna nova
    assert ler() == {1: "a", 2: "B", 3: "c", 4: "d"}
    gravar(dest, "full_refresh", "r3", [(9, "z")])
    assert ler() == {9: "z"}


def test_sqlite(tmp_path):
    import sqlalchemy as sa

    dest = DESTINATIONS["sqlite_destino"]({"path": str(tmp_path / "h.sqlite")})

    def ler():
        with dest.engine().connect() as c:
            return dict(c.execute(sa.text("select id, nome from erp__clientes")).all())

    ciclo(dest, ler)
    with dest.engine().connect() as c:
        cols = [r[1] for r in c.execute(sa.text("pragma table_info(erp__clientes)"))]
        assert "cidade" in cols
        tabelas = [r[0] for r in c.execute(sa.text("select name from sqlite_master where type='table'"))]
    assert tabelas == ["erp__clientes"]  # tabela temporária apagada


def test_dynamodb(monkeypatch):
    moto = pytest.importorskip("moto")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "x")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "x")
    with moto.mock_aws():
        dest = DESTINATIONS["dynamodb_destino"]({"region": "us-east-1"})

        def ler():
            itens = dest.recurso().Table("hub_erp__clientes").scan()["Items"]
            return {int(i["id"]): i["nome"] for i in itens}

        ciclo(dest, ler)


@pytest.mark.skipif(not os.getenv("HUB_TESTE_MYSQL"), reason="sem MySQL de teste")
def test_mysql():
    import sqlalchemy as sa

    h, p = os.environ["HUB_TESTE_MYSQL"].split(":")
    dest = DESTINATIONS["mysql_destino"](
        {"host": h, "port": int(p), "database": "hub", "username": "root", "password": "x"}
    )
    with dest.engine().begin() as c:
        c.execute(sa.text("drop table if exists erp__clientes"))

    def ler():
        with dest.engine().connect() as c:
            return dict(c.execute(sa.text("select id, nome from erp__clientes")).all())

    ciclo(dest, ler)


@pytest.mark.skipif(not os.getenv("HUB_TESTE_MONGO"), reason="sem MongoDB de teste")
def test_mongodb():
    dest = DESTINATIONS["mongodb_destino"]({"uri": os.environ["HUB_TESTE_MONGO"], "database": "hubteste"})
    dest.cliente().drop_database("hubteste")

    def ler():
        return {d["id"]: d["nome"] for d in dest.cliente()["hubteste"]["erp__clientes"].find()}

    ciclo(dest, ler)
    assert dest.cliente()["hubteste"].list_collection_names() == ["erp__clientes"]


@pytest.mark.skipif(not os.getenv("HUB_TESTE_BUSCA"), reason="sem OpenSearch de teste")
def test_opensearch():
    dest = DESTINATIONS["elasticsearch_destino"]({"url": os.environ["HUB_TESTE_BUSCA"]})
    h = dest.http()
    h.delete("/hub_erp__clientes*")

    def ler():
        h.post("/hub_erp__clientes/_refresh")
        r = h.post("/hub_erp__clientes/_search", json={"size": 100}).json()
        return {d["_source"]["id"]: d["_source"]["nome"] for d in r["hits"]["hits"]}

    ciclo(dest, ler)


@pytest.mark.skipif(not os.getenv("HUB_TESTE_SQLSERVER"), reason="sem SQL Server de teste")
def test_sqlserver():
    import sqlalchemy as sa

    h, p = os.environ["HUB_TESTE_SQLSERVER"].split(":")
    dest = DESTINATIONS["sqlserver_destino"](
        {"host": h, "port": int(p), "database": "master", "username": "sa", "password": "Hub@teste123"}
    )
    with dest.engine().begin() as c:
        c.execute(sa.text("drop table if exists dbo.erp__clientes"))

    def ler():
        with dest.engine().connect() as c:
            return dict(c.execute(sa.text("select id, nome from dbo.erp__clientes")).all())

    ciclo(dest, ler)


@pytest.mark.skipif(not os.getenv("HUB_TESTE_ORACLE"), reason="sem Oracle de teste")
def test_oracle():
    import sqlalchemy as sa

    h, p = os.environ["HUB_TESTE_ORACLE"].split(":")
    dest = DESTINATIONS["oracle_destino"](
        {"host": h, "port": int(p), "service_name": "FREEPDB1", "username": "hub", "password": "Teste123"}
    )
    with dest.engine().begin() as c:
        c.execute(
            sa.text("begin execute immediate 'drop table erp__clientes purge'; exception when others then null; end;")
        )

    def ler():
        with dest.engine().connect() as c:
            return {int(a): b for a, b in c.execute(sa.text("select id, nome from erp__clientes")).all()}

    ciclo(dest, ler)
