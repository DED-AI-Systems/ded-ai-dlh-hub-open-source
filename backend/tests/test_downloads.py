"""Baixar os dados de uma execução: acha os arquivos dela, converte e publica o link."""

import io
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq
from openpyxl import load_workbook

from hub.engine import downloads


def _parquet(pasta, nome, n):
    pasta.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"id": list(range(n)), "nome": [f"c{i}" for i in range(n)]}), pasta / nome)


def test_locais_airflow_e_worker():
    airflow = SimpleNamespace(
        estatisticas={
            "refine": {"public.clientes": {"linhas": 3, "local": "s3://b/hub/x/dt=1"}},
            "ingest": {"public.clientes": {"linhas": 3}},
        }
    )
    worker = SimpleNamespace(estatisticas={"public.clientes": {"linhas": 3, "local": "/dados/lake/x/dt=1"}})
    banco = SimpleNamespace(estatisticas={"public.clientes": {"linhas": 3, "local": ""}})
    assert downloads.locais(airflow) == {"public.clientes": "s3://b/hub/x/dt=1"}
    assert downloads.locais(worker) == {"public.clientes": "/dados/lake/x/dt=1"}
    assert downloads.locais(banco) == {}


def test_so_os_arquivos_da_execucao(tmp_path):
    p = tmp_path / "dt=2026-12-24"
    _parquet(p, "part-aaaaaaaa-00000.parquet", 5)
    _parquet(p, "part-bbbbbbbb-00000.parquet", 7)
    t, n = downloads._ler_parquets(str(p), "bbbbbbbb")
    assert (t.num_rows, n) == (7, 1)
    t, n = downloads._ler_parquets(str(p), "cccccccc")  # execução sem arquivo próprio: a partição inteira
    assert (t.num_rows, n) == (12, 2)


def test_formatos():
    t = pa.table({"id": [1, 2], "nome": ["Ação", "Pão"]})
    csv = downloads._converter(t, "csv")
    assert csv.startswith("\ufeff".encode()) and "Ação".encode() in csv
    wb = load_workbook(io.BytesIO(downloads._converter(t, "xlsx")))
    assert [c.value for c in wb["dados"][2]] == [1, "Ação"]
    assert pq.read_table(io.BytesIO(downloads._converter(t, "parquet"))).num_rows == 2


def test_publicar_em_pasta(tmp_path, monkeypatch):
    cfg = SimpleNamespace(downloads_bucket="", downloads_dir=str(tmp_path), site_url="http://hub:8080")
    monkeypatch.setattr(downloads, "settings", lambda: cfg)
    url = downloads._publicar("org", "t1", "a.csv", b"x", "csv")
    token = url.split("/baixar/")[1].split("/")[0]
    assert url.startswith("http://hub:8080/baixar/") and (tmp_path / token / "a.csv").read_bytes() == b"x"
