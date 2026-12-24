"""Tarefas pedidas pelo painel (tabela tarefas): o que precisa rodar no servidor."""

from __future__ import annotations

import logging

import httpx
from sqlalchemy.orm import Session

from hub.ai import builder
from hub.config import settings
from hub.connectors.base import ConnectorError
from hub.engine.downloads import baixar_dados
from hub.engine.runner import build_destination, build_source
from hub.models import Conector, Destino, Fonte, Membro, Tarefa
from hub.timeutil import now

log = logging.getLogger("hub.tasks")


TESTE_SEGUNDOS = 55  # o painel espera 60 s; o worker desiste antes e devolve o erro


def com_tempo_limite(fn, oque: str):
    """Roda o teste de conexão com prazo: servidor que não responde vira erro de conexão."""
    from concurrent.futures import ThreadPoolExecutor
    from concurrent.futures import TimeoutError as Prazo

    pool = ThreadPoolExecutor(max_workers=1)
    try:
        return pool.submit(fn).result(timeout=TESTE_SEGUNDOS)
    except Prazo:
        raise ConnectorError(
            f"{oque} não respondeu em 1 minuto. Confira endereço, porta, usuário e senha, "
            "e se o servidor aceita conexões de fora (firewall/liberação de IP)."
        ) from None
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def testar_fonte(session: Session, t: Tarefa) -> dict:
    fonte = session.get(Fonte, t.alvo_id)
    if fonte is None:
        raise ConnectorError("Fonte não existe mais.")
    try:
        src = build_source(session, fonte)

        def checar():
            try:
                src.check()
            finally:
                src.close()

        com_tempo_limite(checar, "A fonte")
        fonte.ultimo_teste_ok, fonte.ultimo_teste_msg = True, "Conexão testada com sucesso."
    except ConnectorError as exc:
        fonte.ultimo_teste_ok, fonte.ultimo_teste_msg = False, str(exc)
    fonte.ultimo_teste_em = now()
    return {"ok": fonte.ultimo_teste_ok, "mensagem": fonte.ultimo_teste_msg}


def listar_streams(session: Session, t: Tarefa) -> dict:
    fonte = session.get(Fonte, t.alvo_id)
    if fonte is None:
        raise ConnectorError("Fonte não existe mais.")
    src = build_source(session, fonte)
    try:
        streams = src.discover()
    finally:
        src.close()
    fonte.catalogo = {"listado_em": now().isoformat(), "streams": [s.as_dict() for s in streams]}
    fonte.ultimo_teste_ok, fonte.ultimo_teste_msg, fonte.ultimo_teste_em = True, "Conexão testada com sucesso.", now()
    return {"streams": len(streams)}


def testar_destino(session: Session, t: Tarefa) -> dict:
    destino = session.get(Destino, t.alvo_id)
    if destino is None:
        raise ConnectorError("Destino não existe mais.")
    try:
        dest = build_destination(session, destino)
        com_tempo_limite(dest.check, "O destino")
        destino.ultimo_teste_ok, destino.ultimo_teste_msg = True, "Destino testado com sucesso."
    except ConnectorError as exc:
        destino.ultimo_teste_ok, destino.ultimo_teste_msg = False, str(exc)
    destino.ultimo_teste_em = now()
    return {"ok": destino.ultimo_teste_ok, "mensagem": destino.ultimo_teste_msg}


def ia_gerar(session: Session, t: Tarefa) -> dict:
    e = t.entrada
    definicao = builder.generate(e.get("titulo", "Conector"), e.get("documentacao", ""), e.get("notas", ""))
    return {"definicao": definicao, "validacao": builder.validate(definicao)}


def ia_validar(session: Session, t: Tarefa) -> dict:
    e = t.entrada
    result = builder.validate(e.get("definicao", ""), e.get("valores_teste"))
    if e.get("salvar") and result.get("valid"):
        key = "personalizado_" + "".join(ch if ch.isalnum() else "_" for ch in e.get("id", "").lower()).strip("_")
        row = session.get(Conector, key)
        if row is None:
            row = Conector(id=key, tipo="fonte", categoria="api", personalizado=True)
            session.add(row)
        else:
            row.versao += 1
        row.titulo = e.get("titulo") or result["title"]
        row.descricao = e.get("descricao", "")
        row.definicao, row.campos = e["definicao"], result["fields"]
        row.criado_por_ia, row.ativo, row.atualizado_em = bool(e.get("criado_por_ia")), True, now()
        result["salvo_como"] = key
    return result


def convidar_usuario(session: Session, t: Tarefa) -> dict:
    """Cria (ou reaproveita) o usuário no Supabase Auth e manda o convite por e-mail."""
    cfg = settings()
    if not cfg.supabase_url or not cfg.supabase_service_key:
        raise ConnectorError("Configure SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY no worker.")
    email, papel, nome = t.entrada["email"], t.entrada.get("papel", "qa"), t.entrada.get("nome", "")
    headers = {"apikey": cfg.supabase_service_key, "Authorization": f"Bearer {cfg.supabase_service_key}"}
    destino = f"{cfg.site_url}/app/definir-senha"
    link = None
    with httpx.Client(base_url=f"{cfg.supabase_url}/auth/v1", headers=headers, timeout=30) as client:
        resp = None
        if not cfg.convite_por_link:
            corpo = {"email": email, "data": {"nome": nome}}
            resp = client.post("/invite", json=corpo, params={"redirect_to": destino})
        if resp is not None and (resp.status_code == 422 or "already" in resp.text.lower()):
            users = client.get("/admin/users", params={"filter": email}).json().get("users", [])
            user = next((u for u in users if u.get("email", "").lower() == email), None)
            if user is None:
                raise ConnectorError(f"Não consegui convidar {email}: {resp.text[:200]}")
            convidado = False
        elif resp is not None and resp.status_code < 400:
            user, convidado = resp.json(), True
        else:
            # Sem servidor de e-mail (instalação própria sem SMTP): gera o link para o admin copiar e mandar.
            r = client.post(
                "/admin/generate_link",
                json={"type": "invite", "email": email, "data": {"nome": nome}, "redirect_to": destino},
            )
            if r.status_code == 422 or "already" in r.text.lower():
                r = client.post(
                    "/admin/generate_link", json={"type": "magiclink", "email": email, "redirect_to": destino}
                )
            if r.status_code >= 400:
                raise ConnectorError(f"Não consegui convidar {email}: {(resp or r).text[:200]}")
            dados = r.json()
            user = dados.get("user") or dados
            link, convidado = dados.get("action_link") or (dados.get("properties") or {}).get("action_link"), False
    membro = session.get(Membro, (t.organizacao_id, user["id"]))
    if membro is None:
        session.add(Membro(organizacao_id=t.organizacao_id, user_id=user["id"], papel=papel, nome=nome, email=email))
    else:
        membro.papel = papel
    return {"user_id": user["id"], "convite_enviado": convidado, "link_convite": link}


HANDLERS = {
    "testar_fonte": testar_fonte,
    "listar_streams": listar_streams,
    "testar_destino": testar_destino,
    "ia_gerar": ia_gerar,
    "ia_validar": ia_validar,
    "convidar_usuario": convidar_usuario,
    "baixar_dados": baixar_dados,
}


def run_task(session: Session, t: Tarefa) -> Tarefa:
    t.status = "executando"
    session.commit()
    try:
        t.resultado = HANDLERS[t.tipo](session, t)
        t.status = "ok"
    except ConnectorError as exc:
        session.rollback()
        t.status, t.erro = "falhou", str(exc)
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        log.exception("tarefa %s falhou", t.id)
        t.status, t.erro = "falhou", f"{type(exc).__name__}: {exc}"
    t.finalizada_em = now()
    session.commit()
    return t
