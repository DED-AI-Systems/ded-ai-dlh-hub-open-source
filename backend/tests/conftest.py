"""Testes do worker com Postgres de verdade, com o schema "HubDedAI" aplicado sobre um imitador
mínimo do Supabase (supabase/testes/shim_supabase.sql).

    HUB_TEST_DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:5433/hub_teste pytest
"""

from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

PG = os.environ.get("HUB_TEST_DATABASE_URL", "")
os.environ["HUB_DATABASE_URL"] = PG or "postgresql+psycopg://invalido/invalido"
SUPABASE = Path(__file__).resolve().parents[2] / "supabase"

requires_pg = pytest.mark.skipif(not PG, reason="defina HUB_TEST_DATABASE_URL")


@pytest.fixture
def db():
    """Banco limpo: recria o schema "HubDedAI" do zero."""
    from sqlalchemy import text

    from hub.db import engine

    with engine().begin() as conn:
        conn.execute(text('drop schema if exists "HubDedAI" cascade'))
        raw = conn.connection.driver_connection  # sem parâmetros: os % do SQL não são placeholders
        raw.execute((SUPABASE / "testes" / "shim_supabase.sql").read_text())
        conn.execute(text("delete from vault.secrets"))
        conn.execute(text("delete from auth.users"))
        ordem = (SUPABASE / "ORDEM.txt").read_text().splitlines()
        for arquivo in [x.strip() for x in ordem if x.strip() and not x.lstrip().startswith("#")]:
            raw.execute((SUPABASE / arquivo).read_text())
    yield engine()


class _Api(BaseHTTPRequestHandler):
    """API falsa: /v1/clientes paginada (page/size) e filtrável por data, com token obrigatório."""

    CLIENTES = [
        {
            "id": i,
            "nome": f"Cliente {i}",
            "email": f"cliente{i}@exemplo.com.br",
            "atualizado": f"2026-12-{i:02d}T10:00:00",
        }
        for i in range(1, 8)
    ]

    def log_message(self, *_):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if self.headers.get("Authorization") != "Bearer segredo":
            return self._send(401, {"erro": "token"})
        if url.path == "/v1/clientes":
            page, size = int(q.get("page", 1)), int(q.get("size", 3))
            rows = [c for c in self.CLIENTES if c["atualizado"] > q.get("desde", "")]
            chunk = rows[(page - 1) * size : page * size]
            return self._send(200, {"data": {"itens": chunk}, "paginas": -(-len(rows) // size)})
        return self._send(404, {})


@pytest.fixture(scope="session")
def fake_api():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
