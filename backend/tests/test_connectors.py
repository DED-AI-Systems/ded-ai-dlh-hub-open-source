from __future__ import annotations

import sqlite3

import pyarrow as pa
import pytest

from hub.connectors.base import ConnectorError, StreamSpec
from hub.connectors.registry import sources
from hub.connectors.sources.files import FileSource
from hub.connectors.sources.rest import DeclarativeRestSource, SimpleRestSource
from hub.connectors.sources.sql import SqliteSource
from hub.governance import pii


def make_sqlite(path):
    con = sqlite3.connect(path)
    con.executescript("""
        create table clientes (id integer primary key, nome text, cpf text, email text,
                               atualizado_em timestamp);
        insert into clientes values (1, 'Ana Souza', '123.456.789-09', 'ana@x.com', '2026-12-01 10:00:00');
        insert into clientes values (2, 'Bruno Lima', '98765432100', 'bruno@x.com', '2026-12-02 10:00:00');
    """)
    con.commit()
    con.close()


def test_catalog_has_all_categories():
    cats = {c.category for c in sources().values()}
    assert {"banco", "arquivo", "api", "saas", "publico"} <= cats
    assert {
        "postgres",
        "mysql",
        "sqlserver",
        "oracle",
        "hubspot",
        "pipedrive",
        "omie",
        "aneel_tarifas",
        "pgfn_divida_ativa",
        "bcb_sgs",
        "arquivo",
        "api_rest",
    } <= set(sources())


def test_sql_discover_and_incremental(tmp_path):
    db = tmp_path / "o.db"
    make_sqlite(db)
    src = SqliteSource({"path": str(db)})
    src.check()
    [stream] = src.discover()
    assert stream.name == "clientes" and stream.primary_key == ["id"]
    assert "atualizado_em" in stream.cursor_candidates or "id" in stream.cursor_candidates
    spec = StreamSpec("clientes", "incremental", cursor="id", primary_key=["id"])
    batches = list(src.read(spec, {}))
    assert sum(b.table.num_rows for b in batches) == 2
    state = batches[-1].state
    assert state == {"value": "2", "type": "number"}
    con = sqlite3.connect(db)
    con.execute("insert into clientes values (3, 'Carla', null, null, '2026-12-03 10:00:00')")
    con.commit()
    con.close()
    again = list(src.read(spec, state))
    assert [r["nome"] for b in again for r in b.table.to_pylist()] == ["Carla"]


def test_sql_friendly_error(tmp_path):
    src = SqliteSource({"path": str(tmp_path / "nao" / "existe.db")})
    with pytest.raises(ConnectorError, match="Não consegui conectar"):
        src.check()


def test_file_csv_latin1_semicolon(tmp_path):
    f = tmp_path / "vendas.csv"
    f.write_bytes("produto;preço;cidade\nCafé;10,5;São Paulo\nPão;2;Belém\n".encode("latin1"))
    src = FileSource({"url": str(f)})
    [stream] = src.discover()
    assert stream.name == "vendas"
    rows = [r for b in src.read(StreamSpec("vendas"), {}) for r in b.table.to_pylist()]
    assert rows[0]["produto"] == "Café" and rows[1]["cidade"] == "Belém"
    # incremental: arquivo igual não é relido
    batches = list(src.read(StreamSpec("vendas", "incremental"), {}))
    state = batches[-1].state
    assert list(src.read(StreamSpec("vendas", "incremental"), state)) == []


def test_file_excel_and_zip(tmp_path):
    import zipfile

    from openpyxl import Workbook

    wb = Workbook()
    wb.active.title = "Plan1"
    wb.active.append(["id", "valor"])
    wb.active.append([1, 9.5])
    wb.save(tmp_path / "planilha.xlsx")
    assert FileSource({"url": str(tmp_path / "planilha.xlsx")}).discover()[0].name == "planilha"
    with zipfile.ZipFile(tmp_path / "pacote.zip", "w") as zf:
        zf.writestr("a_1.csv", "x;y\n1;2\n")
        zf.writestr("a_2.csv", "x;y\n3;4\n")
    src = FileSource({"url": str(tmp_path / "pacote.zip")})
    rows = [r for b in src.read(StreamSpec("pacote"), {}) for r in b.table.to_pylist()]
    assert rows == [{"x": 1, "y": 2}, {"x": 3, "y": 4}]


def test_rest_declarative_page_and_incremental(fake_api):
    definition = {
        "title": "Teste",
        "base_url": f"{fake_api}/v1",
        "fields": [{"name": "token", "label": "Token", "type": "password", "secret": True}],
        "auth": {"type": "bearer", "token": "{{ config.token }}"},
        "streams": [
            {
                "name": "clientes",
                "path": "/clientes",
                "records_path": "data.itens",
                "primary_key": ["id"],
                "params": {"size": 3},
                "pagination": {"type": "page", "param": "page", "start": 1, "total_pages_path": "paginas"},
                "incremental": {"cursor_field": "atualizado", "param": "desde"},
            }
        ],
    }
    cls = DeclarativeRestSource.from_definition("teste", definition)
    assert [f.name for f in cls.get_fields()] == ["token"]
    with pytest.raises(ConnectorError, match="recusou"):
        cls({"token": "errado"}).check()
    src = cls({"token": "segredo"})
    src.check()
    assert src.discover()[0].supports_incremental
    batches = list(src.read(StreamSpec("clientes", "incremental"), {}))
    assert sum(b.table.num_rows for b in batches) == 7
    state = batches[-1].state
    assert state == {"cursor": "2026-12-07T10:00:00"}
    assert list(src.read(StreamSpec("clientes", "incremental"), state)) == []


def test_simple_rest(fake_api):
    src = SimpleRestSource(
        {"url": f"{fake_api}/v1/clientes?size=100", "auth": "token", "token": "segredo", "records_path": "data.itens"}
    )
    rows = [r for b in src.read(StreamSpec("registros"), {}) for r in b.table.to_pylist()]
    assert len(rows) == 7


def test_pii_detect_and_policies():
    t = pa.table(
        {
            "id": [1, 2],
            "nome_cliente": ["Ana Maria Souza", "Bruno Lima"],
            "documento": ["123.456.789-09", "987.654.321-00"],
            "contato": ["a@x.com", None],
            "valor": [10.0, 20.0],
        }
    )
    found = pii.detect(t)
    assert found == {"nome_cliente": "nome", "documento": "cpf", "contato": "email"}
    masked, applied = pii.apply(t, found, "mask", {}, b"sal", "s")
    assert masked["documento"].to_pylist() == ["***.456.789-**", "***.654.321-**"]
    assert masked["nome_cliente"].to_pylist()[0] == "Ana M. S."
    assert masked["contato"].to_pylist() == ["a***@x.com", None]
    hashed, _ = pii.apply(t, found, "hash", {"contato": "drop", "s.nome_cliente": "keep"}, b"sal", "s")
    assert "contato" not in hashed.column_names
    assert hashed["nome_cliente"].to_pylist()[0] == "Ana Maria Souza"
    assert len(hashed["documento"].to_pylist()[0]) == 64
    assert applied["documento"] == "mask"


def test_catalogo_sql_cobre_todos_os_conectores():
    from hub.connectors.registry import BUILTIN_SOURCES, DESTINATIONS, catalog_sql

    sql = catalog_sql()
    for cls in [*BUILTIN_SOURCES, *DESTINATIONS.values()]:
        assert f"('{cls.key}'," in sql
    assert "where not" in sql and "personalizado" in sql
