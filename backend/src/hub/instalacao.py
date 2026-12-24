"""Instalação própria (docker compose): prepara o banco, aplica a licença e cria o primeiro admin.

Roda no serviço "instalar" do docker-compose a cada subida. Pode rodar de novo: só aplica o que mudou.

  HUB_DATABASE_URL      Postgres da instalação (usuário postgres)
  HUB_SQL_DIR           pasta com ORDEM.txt e os schema*.sql (na imagem: /opt/hub/supabase)
  HUB_LICENSE_KEY       chave comprada da DED AI (vazio = Community)
  HUB_ADMIN_EMAIL       primeiro admin (só na primeira vez)
  HUB_ADMIN_PASSWORD
  HUB_ORG_NOME          nome da organização inicial
  SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY   o serviço de login (GoTrue) da instalação
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from pathlib import Path

import httpx
import psycopg

from hub.config import settings
from hub.licenca import Licenca, LicencaInvalida, verificar

log = logging.getLogger("hub.instalar")


def _url_psycopg(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


def esperar_banco(url: str, tentativas: int = 90) -> None:
    """Espera o Postgres e as tabelas do login (o GoTrue cria o schema auth na primeira subida)."""
    for i in range(tentativas):
        try:
            with psycopg.connect(url, connect_timeout=5) as c:
                if c.execute("select to_regclass('auth.users') is not null").fetchone()[0]:
                    return
                motivo = "o serviço de login ainda está criando as tabelas"
        except psycopg.OperationalError as e:
            motivo = str(e).splitlines()[0]
        if i % 5 == 0:
            log.info("aguardando o banco (%s)…", motivo)
        time.sleep(2)
    raise SystemExit("O banco não ficou pronto. Veja os logs dos serviços db e auth (docker compose logs db auth).")


def aplicar_migracoes(url: str, pasta: Path) -> int:
    arquivos = [
        linha.strip()
        for linha in (pasta / "ORDEM.txt").read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.lstrip().startswith("#")
    ]
    aplicados = 0
    with psycopg.connect(url, autocommit=True) as c:
        c.execute('create schema if not exists "HubDedAI"')
        c.execute(
            'create table if not exists "HubDedAI"._migracoes (arquivo text primary key, sha256 text not null,'
            " aplicado_em timestamptz not null default now())"
        )
        c.execute('alter table "HubDedAI"._migracoes enable row level security')
        refazer = False
        for nome in arquivos:
            sql = (pasta / nome).read_text(encoding="utf-8").replace("\r", "")
            sha = hashlib.sha256(sql.encode()).hexdigest()
            atual = c.execute('select sha256 from "HubDedAI"._migracoes where arquivo = %s', (nome,)).fetchone()
            if not refazer and atual and atual[0] == sha:
                continue
            refazer = True  # um arquivo mudou: ele e todos os seguintes são aplicados
            log.info("aplicando %s", nome)
            with c.transaction():
                c.execute(sql)
                c.execute(
                    'insert into "HubDedAI"._migracoes (arquivo, sha256) values (%s, %s) on conflict (arquivo)'
                    " do update set sha256 = excluded.sha256, aplicado_em = now()",
                    (nome, sha),
                )
            aplicados += 1
    return aplicados


def ler_licenca() -> Licenca | None:
    chave = os.environ.get("HUB_LICENSE_KEY", "").strip()
    if not chave:
        return None
    try:
        return verificar(chave)
    except LicencaInvalida as e:
        raise SystemExit(f"Licença: {e}") from e


def configurar_edicao(url: str, lic: Licenca | None) -> None:
    edicao = "autogerida" if lic else "community"
    plano = lic.plano if lic else "community"
    with psycopg.connect(url) as c:
        c.execute(
            """insert into "HubDedAI".config (chave, valor) values ('edicao', %s)
                     on conflict (chave) do update set valor = excluded.valor, atualizado_em = now()""",
            (json.dumps(edicao),),
        )
        if lic:
            c.execute(
                """insert into "HubDedAI".config (chave, valor) values ('licenca', %s)
                         on conflict (chave) do update set valor = excluded.valor, atualizado_em = now()""",
                (json.dumps(lic.para_banco()),),
            )
        else:
            c.execute("""delete from "HubDedAI".config where chave = 'licenca'""")
        # Instalação própria: sem as fontes públicas e o Lakehouse da DED AI (são da nuvem DED AI).
        c.execute("""delete from "HubDedAI".processos where tipo = 'publico'""")
        c.execute("""update "HubDedAI".conectores set ativo = false where id = 'dedai_lakehouse'""")
        c.execute("""update "HubDedAI".processos set orquestrador = 'worker' where orquestrador = 'airflow'""")
        c.execute(
            """update "HubDedAI".organizacoes set plano_id = %s, status = 'ativa', teste_ate = null,
                            recursos = recursos || '{"sem_creditos": true}'""",
            (plano,),
        )
    log.info("edição %s, plano %s%s", edicao, plano, f" ({lic.cliente})" if lic else "")


def _auth() -> httpx.Client:
    cfg = settings()
    if not cfg.supabase_url or not cfg.supabase_service_key:
        raise SystemExit("Defina SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY (o configurar.sh gera o .env).")
    h = {"apikey": cfg.supabase_service_key, "Authorization": f"Bearer {cfg.supabase_service_key}"}
    return httpx.Client(base_url=f"{cfg.supabase_url}/auth/v1", headers=h, timeout=30)


def criar_primeiro_admin(url: str) -> None:
    email = os.environ.get("HUB_ADMIN_EMAIL", "").strip().lower()
    senha = os.environ.get("HUB_ADMIN_PASSWORD", "")
    with psycopg.connect(url) as c:
        if c.execute('select exists (select 1 from "HubDedAI".super_admins)').fetchone()[0]:
            return
    if not email or len(senha) < 8:
        log.warning("Sem admin: defina HUB_ADMIN_EMAIL e HUB_ADMIN_PASSWORD (8+ caracteres) no .env e suba de novo.")
        return
    for i in range(60):  # o GoTrue pode estar terminando de subir
        try:
            with _auth() as auth:
                r = auth.post("/admin/users", json={"email": email, "password": senha, "email_confirm": True})
                if r.status_code in (422, 400) and "already" in r.text.lower():
                    users = auth.get("/admin/users", params={"filter": email}).json().get("users", [])
                    uid = next(u["id"] for u in users if u.get("email", "").lower() == email)
                else:
                    r.raise_for_status()
                    uid = r.json()["id"]
            break
        except httpx.HTTPError as e:
            if i == 59:
                raise SystemExit(f"Não consegui criar o admin no serviço de login: {e}") from e
            time.sleep(2)
    nome_org = os.environ.get("HUB_ORG_NOME", "").strip() or "Minha empresa"
    with psycopg.connect(url) as c:
        c.execute('insert into "HubDedAI".super_admins (user_id) values (%s) on conflict do nothing', (uid,))
        org = c.execute('select id from "HubDedAI".organizacoes order by criada_em limit 1').fetchone()
        if org is None:
            sql = 'insert into "HubDedAI".organizacoes (nome) values (%s) returning id'
            org = c.execute(sql, (nome_org,)).fetchone()
        c.execute(
            """insert into "HubDedAI".membros (organizacao_id, user_id, papel, email) values (%s, %s, 'admin', %s)
                     on conflict do nothing""",
            (org[0], uid, email),
        )
    log.info("admin %s criado na organização %s", email, nome_org)


def instalar() -> int:
    url = _url_psycopg(settings().database_url)
    pasta = Path(os.environ.get("HUB_SQL_DIR", "/opt/hub/supabase"))
    lic = ler_licenca()
    esperar_banco(url)
    with psycopg.connect(url, autocommit=True) as c:  # permissões do login e cofre (Supabase Vault)
        c.execute((pasta / "instalacao_propria.sql").read_text(encoding="utf-8"))
    n = aplicar_migracoes(url, pasta)
    log.info("%s migração(ões) aplicada(s)", n)
    configurar_edicao(url, lic)
    criar_primeiro_admin(url)
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("notify pgrst, 'reload schema'")
    log.info("pronto")
    return 0
