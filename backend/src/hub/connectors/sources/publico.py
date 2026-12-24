"""Fontes públicas do Brasil, prontas para usar (sem credencial).

- Banco Central (SGS): séries temporais (Selic, IPCA, dólar...) por código.
- Portais CKAN de dados abertos (ANEEL, CCEE, gov.br...): recursos CSV de um dataset.
- ANEEL tarifas homologadas: atalho para o dataset da ANEEL.
- PGFN dívida ativa da União: base trimestral, com filtro de pessoa física ou jurídica.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

import httpx
import pyarrow as pa
import pyarrow.compute as pc

from hub.connectors.base import (
    Column,
    ConnectorError,
    Field,
    ReadBatch,
    SourceConnector,
    StreamInfo,
    StreamSpec,
    records_to_table,
)
from hub.connectors.sources.files import FileSource

UA = {"User-Agent": "DED-AI-Hub/0.1 (+https://hub.dedai.com.br)"}


def _client() -> httpx.Client:
    return httpx.Client(headers=UA, timeout=httpx.Timeout(120, connect=20), follow_redirects=True)


# ===================================================================== Banco Central SGS
class BcbSgsSource(SourceConnector):
    key = "bcb_sgs"
    title = "Banco Central: séries temporais (SGS)"
    category = "publico"
    description = "Séries do SGS por código: 432 Selic meta, 433 IPCA, 1 dólar (venda), 4389 CDI..."
    fields = [
        Field(
            "series",
            "Códigos das séries",
            default="432,433,1",
            help="Separados por vírgula. Consulte em www3.bcb.gov.br/sgspub",
        ),
        Field("start_date", "Data inicial (AAAA-MM-DD)", required=False, default="2015-01-01"),
    ]
    API = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"

    def codes(self) -> list[str]:
        codes = [c.strip() for c in str(self.config["series"]).split(",") if c.strip()]
        if not codes or not all(c.isdigit() for c in codes):
            raise ConnectorError("Informe códigos numéricos de séries do SGS, separados por vírgula.")
        return codes

    def _fetch(self, code: str, start: date) -> list[dict]:
        out: list[dict] = []
        # A API limita cada consulta a 10 anos.
        cursor, end = start, date.today()
        with _client() as client:
            while cursor <= end:
                chunk_end = min(end, cursor.replace(year=cursor.year + 9))
                resp = client.get(
                    self.API.format(code=code),
                    params={
                        "formato": "json",
                        "dataInicial": cursor.strftime("%d/%m/%Y"),
                        "dataFinal": chunk_end.strftime("%d/%m/%Y"),
                    },
                )
                if resp.status_code == 404:
                    break
                if resp.status_code >= 400:
                    raise ConnectorError(f"Banco Central respondeu {resp.status_code} para a série {code}")
                for row in resp.json():
                    out.append(
                        {
                            "serie": int(code),
                            "data": datetime.strptime(row["data"], "%d/%m/%Y").date(),
                            "valor": float(str(row["valor"]).replace(",", "."))
                            if row.get("valor") not in (None, "")
                            else None,
                        }
                    )
                cursor = chunk_end + timedelta(days=1)
        return out

    def check(self) -> None:
        self._fetch(self.codes()[0], date.today() - timedelta(days=60))

    def discover(self) -> list[StreamInfo]:
        self.codes()
        return [
            StreamInfo(
                name="series",
                columns=[Column("serie", "integer"), Column("data", "date"), Column("valor", "number")],
                primary_key=["serie", "data"],
                cursor_candidates=["data"],
                supports_incremental=True,
            )
        ]

    def read(self, stream: StreamSpec, state: dict) -> Iterator[ReadBatch]:
        start = date.fromisoformat(str(self.config.get("start_date") or "2015-01-01"))
        last = dict((state or {}).get("last", {})) if stream.sync_mode == "incremental" else {}
        for code in self.codes():
            since = date.fromisoformat(last[code]) + timedelta(days=1) if code in last else start
            rows = self._fetch(code, since)
            if rows:
                last[code] = max(r["data"] for r in rows).isoformat()
                yield ReadBatch(records_to_table(rows), {"last": dict(last)})


# ===================================================================== CKAN
class CkanSource(SourceConnector):
    key = "ckan"
    title = "Portal de dados abertos (CKAN)"
    category = "publico"
    description = "Recursos CSV de um dataset em portais CKAN: dadosabertos.aneel.gov.br, dados.gov.br..."
    fields = [
        Field("portal", "Endereço do portal", type="url", default="https://dadosabertos.aneel.gov.br"),
        Field("dataset", "Identificador do dataset", placeholder="tarifas-distribuidoras-energia-eletrica"),
        Field("formats", "Formatos", required=False, default="CSV", advanced=True),
        Field("latest_only", "Só o recurso mais recente", type="boolean", required=False, default=True, advanced=True),
    ]

    def resources(self) -> list[dict]:
        url = f"{str(self.config['portal']).rstrip('/')}/api/3/action/package_show"
        with _client() as client:
            resp = client.get(url, params={"id": self.config["dataset"]})
        if resp.status_code in (403, 429):
            raise ConnectorError("O portal bloqueou o acesso automático (403/429).")
        if resp.status_code == 404:
            raise ConnectorError("Dataset não encontrado no portal.")
        resp.raise_for_status()
        data = resp.json()
        if not data.get("success"):
            raise ConnectorError(f"O portal respondeu erro: {data.get('error')}")
        formats = {f.strip().upper() for f in str(self.config.get("formats") or "CSV").split(",")}
        res = [r for r in data["result"].get("resources", []) if (r.get("format") or "").upper() in formats]
        res.sort(key=lambda r: r.get("last_modified") or r.get("created") or "", reverse=True)
        if self.config.get("latest_only") in (True, "true", "1", 1):
            res = res[:1]
        if not res:
            raise ConnectorError(f"O dataset não tem recursos nos formatos {', '.join(sorted(formats))}.")
        return res

    @staticmethod
    def stream_name(resource: dict) -> str:
        name = resource.get("name") or resource.get("id")
        return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")[:80]

    def check(self) -> None:
        self.resources()

    def discover(self) -> list[StreamInfo]:
        return [
            StreamInfo(
                name=self.stream_name(r),
                supports_incremental=True,
                description=f"{r.get('format')} · atualizado em {r.get('last_modified') or '?'}",
            )
            for r in self.resources()
        ]

    def read(self, stream: StreamSpec, state: dict) -> Iterator[ReadBatch]:
        res = next((r for r in self.resources() if self.stream_name(r) == stream.name), None)
        if res is None:
            raise ConnectorError(f"Recurso {stream.name} não existe mais no dataset.")
        version = res.get("last_modified") or res.get("url")
        if stream.sync_mode == "incremental" and state.get("version") == version:
            return
        fs = FileSource({"url": res["url"], "format": "csv"})
        name = Path(res["url"]).stem
        with tempfile.TemporaryDirectory() as tmp:
            path = fs._download(Path(tmp) / "recurso.csv")
            for _, table in fs._tables(path, name + ".csv"):
                yield ReadBatch(table, None)
        yield ReadBatch(pa.table({}), {"version": version})


class AneelTarifasSource(CkanSource):
    key = "aneel_tarifas"
    title = "ANEEL: tarifas homologadas das distribuidoras"
    description = "Tarifas (TUSD e TE) de todas as distribuidoras, atualizadas diariamente pela ANEEL."
    fields = [Field("note", "Observação", required=False, advanced=True)]

    def __init__(self, config: dict):
        super().__init__(config)
        self.config.update(
            {
                "portal": "https://dadosabertos.aneel.gov.br",
                "dataset": "tarifas-distribuidoras-energia-eletrica",
                "formats": "CSV",
                "latest_only": True,
            }
        )


# ===================================================================== PGFN
class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href and not href.startswith(("?", "/", "http")):
                self.hrefs.append(href)


class PgfnDividaAtivaSource(SourceConnector):
    key = "pgfn_divida_ativa"
    title = "PGFN: dívida ativa da União"
    category = "publico"
    description = (
        "Base trimestral da Procuradoria-Geral da Fazenda Nacional: SIDA (não previdenciário), "
        "previdenciário e FGTS. Pessoas físicas e jurídicas, com CPF parcialmente mascarado."
    )
    fields = [
        Field(
            "tipo_pessoa",
            "Tipo de pessoa",
            type="select",
            options=["todas", "fisica", "juridica"],
            default="todas",
            required=False,
        ),
        Field("uf", "UF do devedor", required=False, help="Ex.: MG. Vazio = todas."),
    ]
    BASE = "https://dadosabertos.pgfn.gov.br"
    SYSTEMS = {
        "nao_previdenciario": ("nao_previdenciario", "sistema_sida", "nao_previdenciariozip"),
        "previdenciario": ("previdenciario",),
        "fgts": ("fgts",),
    }

    def _index(self, path: str = "") -> list[str]:
        with _client() as client:
            resp = client.get(f"{self.BASE}/{path}")
        resp.raise_for_status()
        parser = _Links()
        parser.feed(resp.text)
        return parser.hrefs

    def latest_quarter(self) -> str:
        folders = sorted(h.rstrip("/") for h in self._index() if re.match(r"^\d{4}_trimestre_0?[1-4]/?$", h))
        if not folders:
            raise ConnectorError("Não encontrei os trimestres no site da PGFN.")
        return folders[-1]

    def files(self, quarter: str) -> dict[str, str]:
        out = {}
        for href in self._index(quarter + "/"):
            stem = re.sub(r"[^a-z0-9]+", "_", href.lower().removesuffix(".zip")).removeprefix("dados_abertos_")
            for system, names in self.SYSTEMS.items():
                if stem in names:
                    out[system] = f"{self.BASE}/{quarter}/{href}"
        return out

    def check(self) -> None:
        if not self.files(self.latest_quarter()):
            raise ConnectorError("O trimestre mais recente da PGFN não tem arquivos.")

    def discover(self) -> list[StreamInfo]:
        quarter = self.latest_quarter()
        return [
            StreamInfo(name=s, supports_incremental=True, description=f"trimestre {quarter}")
            for s in self.files(quarter)
        ]

    def read(self, stream: StreamSpec, state: dict) -> Iterator[ReadBatch]:
        quarter = self.latest_quarter()
        url = self.files(quarter).get(stream.name)
        if not url:
            raise ConnectorError(f"{stream.name} não está no trimestre {quarter}.")
        if stream.sync_mode == "incremental" and state.get("quarter") == quarter:
            return
        tipo = {"fisica": "pessoa física", "juridica": "pessoa jurídica"}.get(self.config.get("tipo_pessoa") or "")
        uf = (self.config.get("uf") or "").strip().upper()
        fs = FileSource({"url": url, "format": "zip", "encoding": "latin1", "delimiter": ";"})
        with tempfile.TemporaryDirectory() as tmp:
            path = fs._download(Path(tmp) / "pgfn.zip")
            for _, table in fs._tables(path, "pgfn.zip"):
                mask = None
                if tipo and "TIPO_PESSOA" in table.column_names:
                    mask = pc.equal(
                        pc.utf8_lower(pc.utf8_trim_whitespace(table["TIPO_PESSOA"].cast(pa.string()))), tipo
                    )
                if uf and "UF_DEVEDOR" in table.column_names:
                    m2 = pc.equal(table["UF_DEVEDOR"].cast(pa.string()), uf)
                    mask = m2 if mask is None else pc.and_(mask, m2)
                if mask is not None:
                    table = table.filter(pc.fill_null(mask, False))
                if table.num_rows:
                    yield ReadBatch(table.append_column("trimestre", pa.array([quarter] * table.num_rows)), None)
        yield ReadBatch(pa.table({}), {"quarter": quarter})
