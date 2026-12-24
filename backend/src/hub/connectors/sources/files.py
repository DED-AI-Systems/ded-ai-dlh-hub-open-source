"""Arquivos por link: CSV, Excel, JSON, Parquet e ZIP com CSVs.

O cliente informa o link (http/https, s3:// ou SFTP no roadmap) e, se o servidor pedir,
usuário e senha. Planilha do Google: use o link "Publicar na web" em CSV.
Incremental: o arquivo só é lido de novo quando o ETag/Last-Modified/tamanho mudam.
"""

from __future__ import annotations

import csv
import io
import json
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from hub.connectors.base import (
    Column,
    ConnectorError,
    Field,
    ReadBatch,
    SourceConnector,
    StreamInfo,
    StreamSpec,
    arrow_type_name,
    records_to_table,
)

FORMATS = ["auto", "csv", "excel", "json", "parquet", "zip"]


def _slug(name: str) -> str:
    import re

    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "arquivo"


class FileSource(SourceConnector):
    key = "arquivo"
    title = "Arquivo por link (CSV, Excel, JSON, Parquet, ZIP)"
    category = "arquivo"
    description = "Um link para o arquivo: site, S3, planilha do Google publicada em CSV."
    fields = [
        Field("url", "Link do arquivo", type="url", placeholder="https://.../relatorio.csv"),
        Field("format", "Formato", type="select", options=FORMATS, default="auto", required=False),
        Field("username", "Usuário (se o link pedir login)", required=False),
        Field("password", "Senha (se o link pedir login)", type="password", secret=True, required=False),
        Field(
            "delimiter",
            "Separador do CSV",
            required=False,
            default="auto",
            advanced=True,
            help="auto detecta ; , | ou tab",
        ),
        Field(
            "encoding",
            "Codificação",
            required=False,
            default="auto",
            advanced=True,
            options=["auto", "utf-8", "latin1"],
            type="select",
        ),
        Field("sheet", "Aba do Excel", required=False, advanced=True, help="Vazio = todas as abas"),
        Field("aws_access_key_id", "AWS access key (s3://)", required=False, advanced=True),
        Field(
            "aws_secret_access_key",
            "AWS secret key (s3://)",
            type="password",
            secret=True,
            required=False,
            advanced=True,
        ),
    ]

    # ------------------------------------------------------------------ download
    def _fmt(self, name: str) -> str:
        fmt = self.config.get("format") or "auto"
        if fmt != "auto":
            return fmt
        ext = Path(urlparse(name).path).suffix.lower()
        return {
            ".csv": "csv",
            ".txt": "csv",
            ".tsv": "csv",
            ".xlsx": "excel",
            ".xlsm": "excel",
            ".json": "json",
            ".jsonl": "json",
            ".parquet": "parquet",
            ".zip": "zip",
        }.get(ext, "csv")

    def _version(self) -> str:
        url = self.config["url"]
        if url.startswith("s3://"):
            u = urlparse(url)
            head = self._s3().head_object(Bucket=u.netloc, Key=u.path.lstrip("/"))
            return f"{head.get('ETag')}:{head.get('ContentLength')}"
        if url.startswith(("http://", "https://")):
            with self._http() as client:
                resp = client.head(url)
                if resp.status_code >= 400:
                    return ""
                h = resp.headers
                return f"{h.get('etag', '')}:{h.get('last-modified', '')}:{h.get('content-length', '')}"
        p = Path(url)
        return f"{p.stat().st_mtime_ns}:{p.stat().st_size}" if p.exists() else ""

    def _http(self) -> httpx.Client:
        auth = None
        if self.config.get("username"):
            auth = (self.config["username"], self.config.get("password") or "")
        return httpx.Client(
            auth=auth,
            follow_redirects=True,
            timeout=httpx.Timeout(120, connect=20),
            headers={"User-Agent": "DED-AI-Hub/0.1 (+https://hub.dedai.com.br)"},
        )

    def _s3(self):
        import boto3

        kwargs = {}
        if self.config.get("aws_access_key_id"):
            kwargs = {
                "aws_access_key_id": self.config["aws_access_key_id"],
                "aws_secret_access_key": self.config.get("aws_secret_access_key"),
            }
        return boto3.client("s3", **kwargs)

    def _download(self, target: Path) -> Path:
        url = self.config["url"]
        try:
            if url.startswith("s3://"):
                u = urlparse(url)
                self._s3().download_file(u.netloc, u.path.lstrip("/"), str(target))
            elif url.startswith(("http://", "https://")):
                with self._http() as client, client.stream("GET", url) as resp:
                    if resp.status_code in (401, 403):
                        raise ConnectorError("O link pediu login: confira usuário e senha (ou se o link é público).")
                    if resp.status_code == 404:
                        raise ConnectorError("Arquivo não encontrado (404). Confira o link.")
                    resp.raise_for_status()
                    with target.open("wb") as fh:
                        for chunk in resp.iter_bytes(1 << 20):
                            fh.write(chunk)
            else:
                return Path(url)
        except ConnectorError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ConnectorError(f"Não consegui baixar o arquivo: {exc}") from exc
        return target

    # ------------------------------------------------------------------ leitura
    def _encoding(self, sample: bytes) -> str:
        enc = self.config.get("encoding") or "auto"
        if enc != "auto":
            return enc
        try:
            sample.decode("utf-8")
            return "utf-8"
        except UnicodeDecodeError as exc:
            # Amostra cortada no meio de um caractere multibyte ainda é UTF-8.
            if exc.start >= len(sample) - 3:
                return "utf-8"
            return "latin1"

    def _delimiter(self, text: str) -> str:
        d = self.config.get("delimiter") or "auto"
        if d != "auto":
            return "\t" if d in ("tab", "\\t") else d
        try:
            return csv.Sniffer().sniff(text[:20000], delimiters=";,|\t").delimiter
        except csv.Error:
            return ","

    def _csv_batches(self, raw: io.BytesIO | Path) -> Iterator[pa.Table]:
        if isinstance(raw, Path):
            with raw.open("rb") as fh:
                sample = fh.read(1 << 16)
            source = str(raw)
        else:
            sample = raw.read(1 << 16)
            raw.seek(0)
            source = raw
        enc = self._encoding(sample)
        delim = self._delimiter(sample.decode(enc, errors="replace"))
        reader = pacsv.open_csv(
            source,
            read_options=pacsv.ReadOptions(encoding=enc, block_size=32 << 20),
            parse_options=pacsv.ParseOptions(delimiter=delim, newlines_in_values=True),
            convert_options=pacsv.ConvertOptions(strings_can_be_null=True),
        )
        for batch in reader:
            yield pa.Table.from_batches([batch])

    def _tables(self, path: Path, name: str) -> Iterator[tuple[str, pa.Table]]:
        fmt = self._fmt(name)
        stem = _slug(Path(urlparse(name).path).stem)
        if fmt == "csv":
            for t in self._csv_batches(path):
                yield stem, t
        elif fmt == "parquet":
            pf = pq.ParquetFile(path)
            for batch in pf.iter_batches(batch_size=100_000):
                yield stem, pa.Table.from_batches([batch])
        elif fmt == "json":
            text = path.read_text(encoding="utf-8")
            try:
                data = json.loads(text)
                records = (
                    data if isinstance(data, list) else next((v for v in data.values() if isinstance(v, list)), [data])
                )
            except json.JSONDecodeError:
                records = [json.loads(line) for line in text.splitlines() if line.strip()]
            yield stem, records_to_table(records)
        elif fmt == "excel":
            from openpyxl import load_workbook

            wb = load_workbook(path, read_only=True, data_only=True)
            sheets = [self.config["sheet"]] if self.config.get("sheet") else wb.sheetnames
            for sheet in sheets:
                rows = wb[sheet].iter_rows(values_only=True)
                header = next(rows, None)
                if not header:
                    continue
                cols = [str(h) if h is not None else f"coluna_{i + 1}" for i, h in enumerate(header)]
                records = [dict(zip(cols, r, strict=False)) for r in rows if any(v is not None for v in r)]
                yield (f"{stem}_{_slug(sheet)}" if len(sheets) > 1 else stem), records_to_table(records, cols)
        elif fmt == "zip":
            with zipfile.ZipFile(path) as zf:
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    # Todos os CSVs do ZIP formam um stream só (ex.: um arquivo por UF).
                    # Extrai um arquivo por vez para o disco: CSVs grandes não vão para a memória.
                    extracted = Path(zf.extract(member, path.parent / "zip"))
                    try:
                        for t in self._csv_batches(extracted):
                            yield stem, t
                    finally:
                        extracted.unlink(missing_ok=True)
        else:
            raise ConnectorError(f"Formato não suportado: {fmt}")

    def check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._download(Path(tmp) / "arquivo")
            if not path.exists() or path.stat().st_size == 0:
                raise ConnectorError("O arquivo está vazio.")

    def discover(self) -> list[StreamInfo]:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._download(Path(tmp) / "arquivo")
            seen: dict[str, StreamInfo] = {}
            for name, table in self._tables(path, self.config["url"]):
                if name not in seen:
                    seen[name] = StreamInfo(
                        name=name,
                        columns=[Column(f.name, arrow_type_name(f.type)) for f in table.schema],
                        supports_incremental=True,
                        description="incremental = só relê quando o arquivo mudar",
                    )
            return list(seen.values())

    def read(self, stream: StreamSpec, state: dict) -> Iterator[ReadBatch]:
        version = self._version()
        if stream.sync_mode == "incremental" and version and state.get("version") == version:
            return
        with tempfile.TemporaryDirectory() as tmp:
            path = self._download(Path(tmp) / "arquivo")
            emitted = False
            for name, table in self._tables(path, self.config["url"]):
                if name != stream.name:
                    continue
                emitted = True
                yield ReadBatch(table, None)
            if emitted:
                yield ReadBatch(pa.table({}), {"version": version})
