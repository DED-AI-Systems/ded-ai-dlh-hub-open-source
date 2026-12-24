"""Frescor: acha a coluna de data, guarda o registro mais recente e trata fuso e texto."""

from __future__ import annotations

from datetime import date, datetime

import pyarrow as pa

from hub.engine.frescor import Frescor, escolher_coluna


def test_prefere_cursor_e_depois_atualizacao():
    schema = pa.schema([("id", pa.int64()), ("created_at", pa.timestamp("us")), ("updated_at", pa.timestamp("us"))])
    assert escolher_coluna(schema, "updated_at") == ("updated_at", "cursor")
    assert escolher_coluna(schema, "id") == ("updated_at", "coluna")  # cursor numérico não é data
    assert escolher_coluna(pa.schema([("data_emissao", pa.date32())]), None) == ("data_emissao", "coluna")
    assert escolher_coluna(pa.schema([("id", pa.int64()), ("nome", pa.string())]), None) == (None, "leitura")


def test_mais_recente_entre_blocos_e_fuso(monkeypatch):
    monkeypatch.setenv("HUB_TIMEZONE", "America/Sao_Paulo")
    f = Frescor()
    f.observar(pa.table({"alterado_em": pa.array([datetime(2026, 12, 20, 9)])}))
    f.observar(pa.table({"alterado_em": pa.array([datetime(2026, 12, 23, 9), None])}))
    f.observar(pa.table({"alterado_em": pa.array([datetime(2026, 12, 21, 9)])}))
    r = f.resultado(datetime.fromisoformat("2026-12-24T12:00:00+00:00"))
    assert r["coluna"] == "alterado_em" and r["metodo"] == "coluna"
    assert r["dado_mais_recente"] == "2026-12-23T12:00:00+00:00"  # 09:00 em São Paulo
    assert r["atraso_segundos"] == 86400


def test_texto_e_data():
    f = Frescor()
    f.observar(pa.table({"data": pa.array([date(2026, 12, 1), date(2026, 12, 5)])}))
    assert f.resultado()["dado_mais_recente"].startswith("2026-12-05")
    g = Frescor()
    g.observar(pa.table({"updated_at": ["2026-12-24T08:00:00", "lixo"]}))
    assert g.resultado()["metodo"] in ("coluna", "leitura")  # texto inválido não quebra a leitura


def test_sem_data_fica_leitura():
    f = Frescor()
    f.observar(pa.table({"id": [1, 2]}))
    r = f.resultado()
    assert r["metodo"] == "leitura" and r["dado_mais_recente"] is None and r["lido_em"]
