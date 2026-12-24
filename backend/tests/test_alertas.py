"""Alertas do app mobile: o gatilho cria a notificação e o worker manda o push pelo Expo."""

from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from conftest import requires_pg
from sqlalchemy import text

ORG, ADMIN, MEMBRO = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


class _Expo(BaseHTTPRequestHandler):
    recebidas: list = []

    def do_POST(self):  # noqa: N802
        msgs = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Expo.recebidas += msgs
        data = []
        for m in msgs:
            if m["to"] == "ExponentPushToken[desinstalado]":
                data.append(
                    {"status": "error", "message": "não registrado", "details": {"error": "DeviceNotRegistered"}}
                )
            else:
                data.append({"status": "ok", "id": str(uuid.uuid4())})
        body = json.dumps({"data": data}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


@pytest.fixture
def expo(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Expo)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("HUB_EXPO_PUSH_URL", f"http://127.0.0.1:{srv.server_port}/push")
    from hub.config import settings

    settings.cache_clear()
    _Expo.recebidas = []
    yield _Expo
    srv.shutdown()
    settings.cache_clear()


@requires_pg
def test_falha_vira_push(db, expo):
    from hub.engine.alertas import entregar_alertas

    with db.begin() as conn:
        for uid, email in ((ADMIN, "admin@padaria.com"), (MEMBRO, "membro@padaria.com")):
            conn.execute(text("insert into auth.users (id, email) values (:u, :e)"), {"u": uid, "e": email})
        conn.execute(
            text("""insert into "HubDedAI".organizacoes (id, nome, status) values (:o, 'Padaria', 'ativa')"""),
            {"o": ORG},
        )
        conn.execute(
            text(
                """insert into "HubDedAI".membros (organizacao_id, user_id, papel) values (:o, :a, 'admin'), (:o, :m, 'qa')"""
            ),
            {"o": ORG, "a": ADMIN, "m": MEMBRO},
        )
        conn.execute(
            text("""insert into "HubDedAI".conectores (id, tipo, titulo, categoria) values
                             ('postgres', 'fonte', 'PostgreSQL', 'banco'), ('lakehouse', 'destino', 'Lakehouse', 'destino')
                             on conflict do nothing""")
        )
        f = conn.execute(
            text(
                """insert into "HubDedAI".fontes (organizacao_id, nome, conector) values (:o, 'ERP', 'postgres') returning id"""
            ),
            {"o": ORG},
        ).scalar()
        d = conn.execute(
            text(
                """insert into "HubDedAI".destinos (organizacao_id, nome, conector) values (:o, 'Lake', 'lakehouse') returning id"""
            ),
            {"o": ORG},
        ).scalar()
        c = conn.execute(
            text(
                """insert into "HubDedAI".conexoes (organizacao_id, nome, fonte_id, destino_id) values (:o, 'ERP → Lake', :f, :d) returning id"""
            ),
            {"o": ORG, "f": f, "d": d},
        ).scalar()
        # admin tem dois celulares (um já desinstalou o app); o membro não tem nenhum
        conn.execute(
            text("""insert into "HubDedAI".aparelhos (user_id, token) values
                    (:a, 'ExponentPushToken[celular]'), (:a, 'ExponentPushToken[desinstalado]')"""),
            {"a": ADMIN},
        )
        e = conn.execute(
            text(
                """insert into "HubDedAI".execucoes (conexao_id, organizacao_id, status) values (:c, :o, 'executando') returning id"""
            ),
            {"c": c, "o": ORG},
        ).scalar()
        conn.execute(
            text(
                """update "HubDedAI".execucoes set status = 'falhou', erro = 'timeout', finalizada_em = now() where id = :e"""
            ),
            {"e": e},
        )

    assert entregar_alertas() == 2
    assert len(expo.recebidas) == 2
    msg = next(m for m in expo.recebidas if m["to"] == "ExponentPushToken[celular]")
    assert msg["title"] == "Falhou: ERP → Lake" and msg["body"] == "Padaria · timeout"
    assert msg["data"]["conexao_id"] == str(c) and msg["channelId"] == "alertas"

    with db.connect() as conn:
        situacao = dict(conn.execute(text("""select user_id, push from "HubDedAI".notificacoes""")).all())
        assert situacao == {ADMIN: "enviado", MEMBRO: "sem_aparelho"}
        tokens = conn.execute(text("""select token from "HubDedAI".aparelhos""")).scalars().all()
        assert tokens == ["ExponentPushToken[celular]"]  # o recusado pelo Expo saiu
    assert entregar_alertas() == 0  # nada pendente: não manda de novo
