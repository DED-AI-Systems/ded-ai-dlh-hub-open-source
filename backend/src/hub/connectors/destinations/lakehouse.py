"""Destino lakehouse: Parquet particionado por dia, com manifesto e catálogo.

    <uri>/<cliente>/<conexão>/<stream>/dt=<AAAA-MM-DD>/part-<execução>-<n>.parquet
    <uri>/<cliente>/<conexão>/<stream>/dt=<AAAA-MM-DD>/_manifest.json

<uri> é uma pasta local ou s3://bucket/prefixo (na AWS da DED AI ou do cliente).
full_refresh substitui a partição do dia; incremental acrescenta arquivos.
Com glue_database, registra a tabela <cliente>__<conexão>__<stream> no Glue (Athena).
O manifesto leva o contrato do dado: schema, colunas pessoais (LGPD) e a política aplicada,
origem, execução, linhas, bytes e SHA-256 de cada arquivo.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from pathlib import Path
from urllib.parse import urlparse

import pyarrow as pa
import pyarrow.parquet as pq

from hub.connectors.base import (
    ConnectorError,
    DestinationConnector,
    Field,
    StreamWriter,
    WriteContext,
    WriteResult,
    arrow_type_name,
)
from hub.timeutil import now

ROWS_PER_FILE = 1_000_000


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


class _Store:
    def __init__(self, uri: str, creds: dict):
        self.uri = uri.rstrip("/")
        self.s3 = self.uri.startswith("s3://")
        if self.s3:
            import boto3

            kwargs = {}
            if creds.get("aws_access_key_id"):
                kwargs = {
                    "aws_access_key_id": creds["aws_access_key_id"],
                    "aws_secret_access_key": creds.get("aws_secret_access_key"),
                }
            if creds.get("region"):
                kwargs["region_name"] = creds["region"]
            self.client = boto3.client("s3", **kwargs)
            u = urlparse(self.uri)
            self.bucket, self.prefix = u.netloc, u.path.strip("/")

    def _key(self, rel: str) -> str:
        return f"{self.prefix}/{rel}".strip("/")

    def full(self, rel: str) -> str:
        return f"{self.uri}/{rel}"

    def put(self, rel: str, data: bytes) -> None:
        if self.s3:
            self.client.put_object(Bucket=self.bucket, Key=self._key(rel), Body=data)
        else:
            path = Path(self.uri) / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def list(self, rel_prefix: str) -> list[str]:
        if self.s3:
            out, token = [], None
            while True:
                kw = {"Bucket": self.bucket, "Prefix": self._key(rel_prefix)}
                if token:
                    kw["ContinuationToken"] = token
                resp = self.client.list_objects_v2(**kw)
                out += [o["Key"][len(self.prefix) + 1 if self.prefix else 0 :] for o in resp.get("Contents", [])]
                if not resp.get("IsTruncated"):
                    return out
                token = resp["NextContinuationToken"]
        base = Path(self.uri)
        root = base / rel_prefix
        return [str(p.relative_to(base)) for p in root.rglob("*") if p.is_file()] if root.exists() else []

    def delete(self, rels: list[str]) -> None:
        if self.s3:
            for i in range(0, len(rels), 1000):
                self.client.delete_objects(
                    Bucket=self.bucket, Delete={"Objects": [{"Key": self._key(r)} for r in rels[i : i + 1000]]}
                )
        else:
            for r in rels:
                (Path(self.uri) / r).unlink(missing_ok=True)

    def check(self) -> None:
        self.put(".hub-check", b"ok")
        self.delete([".hub-check"])


class _LakehouseWriter(StreamWriter):
    def __init__(self, dest: LakehouseDestination, ctx: WriteContext, schema: pa.Schema):
        self.dest, self.ctx = dest, ctx
        self.store = dest.store()
        self.base = f"{ctx.client_slug}/{ctx.connection_slug}/{slug(ctx.stream)}"
        self.partition = f"{self.base}/dt={ctx.dt}"
        self.files: list[dict] = []
        self.rows = 0
        self.bytes = 0
        self.schema: pa.Schema | None = None
        self.pending: list[pa.Table] = []
        self.pending_rows = 0
        self.old_files: list[str] = []
        if ctx.sync_mode == "full_refresh":
            # Os arquivos antigos do dia só saem depois que os novos estiverem gravados.
            self.old_files = [f for f in self.store.list(self.partition + "/") if f.endswith(".parquet")]

    def write(self, table: pa.Table) -> None:
        if table.num_rows == 0:
            return
        if self.schema is None:
            self.schema = table.schema
        else:
            table = _conform(table, self.schema)
            self.schema = table.schema
        self.pending.append(table)
        self.pending_rows += table.num_rows
        if self.pending_rows >= ROWS_PER_FILE:
            self._flush()

    def _flush(self) -> None:
        if not self.pending:
            return
        table = pa.concat_tables(self.pending, promote_options="permissive")
        self.pending, self.pending_rows = [], 0
        buf = io.BytesIO()
        pq.write_table(table, buf, compression="zstd")
        data = buf.getvalue()
        name = f"part-{self.ctx.run_id}-{len(self.files):05d}.parquet"
        self.store.put(f"{self.partition}/{name}", data)
        self.files.append(
            {"name": name, "rows": table.num_rows, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        )
        self.rows += table.num_rows
        self.bytes += len(data)

    def close(self) -> WriteResult:
        self._flush()
        if self.ctx.sync_mode == "full_refresh":
            new = {f"{self.partition}/{f['name']}" for f in self.files}
            self.store.delete([f for f in self.old_files if f not in new])
        manifest = {
            "manifest_version": "1.0",
            "dataset": {
                "client": self.ctx.client_slug,
                "connection": self.ctx.connection_slug,
                "stream": self.ctx.stream,
                "dt": self.ctx.dt,
                "location": self.store.full(self.partition),
            },
            "source": {"connector": self.ctx.source_connector, "sync_mode": self.ctx.sync_mode},
            "run": {"id": self.ctx.run_id, "written_at": now().isoformat()},
            "contract": {
                "primary_key": self.ctx.primary_key,
                "schema": [
                    {
                        "name": f.name,
                        "type": arrow_type_name(f.type),
                        "pii": f.name in self.ctx.pii_columns,
                        "pii_kind": self.ctx.pii_columns.get(f.name),
                        "pii_policy": self.ctx.pii_policy.get(f.name),
                    }
                    for f in (self.schema or pa.schema([]))
                ],
            },
            "totals": {"rows": self.rows, "bytes": self.bytes, "files": len(self.files)},
            "freshness": self.ctx.frescor or None,
            "files": self.files,
        }
        self.store.put(f"{self.partition}/_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode())
        if self.dest.config.get("glue_database") and self.schema is not None:
            self.dest.register_glue(self.ctx, self.store.full(self.base) + "/", self.schema)
        return WriteResult(self.rows, self.bytes, self.store.full(self.partition), [f["name"] for f in self.files])

    def abort(self) -> None:
        self.store.delete([f"{self.partition}/{f['name']}" for f in self.files])


def _conform(table: pa.Table, schema: pa.Schema) -> pa.Table:
    """Mantém o mesmo schema entre blocos: colunas novas entram, tipos divergentes viram texto."""
    out = {}
    names = list(dict.fromkeys(schema.names + table.column_names))
    for name in names:
        if name not in table.column_names:
            out[name] = pa.nulls(table.num_rows, schema.field(name).type)
            continue
        col = table[name]
        if name in schema.names and col.type != schema.field(name).type:
            target = schema.field(name).type
            try:
                col = col.cast(target)
            except pa.ArrowInvalid, pa.ArrowNotImplementedError:
                col = col.cast(pa.string())
        out[name] = col
    return pa.table(out)


GLUE_TYPES = {
    "boolean": "boolean",
    "integer": "bigint",
    "number": "double",
    "date": "date",
    "timestamp": "timestamp",
    "binary": "binary",
    "string": "string",
}


class LakehouseDestination(DestinationConnector):
    key = "lakehouse"
    title = "Lakehouse (S3 ou pasta, Parquet)"
    description = "Parquet particionado por dia, com manifesto (contrato, LGPD, linhagem) e catálogo Glue."
    fields = [
        Field(
            "uri",
            "Local",
            placeholder="s3://bucket-do-cliente/hub ou ./dados",
            help="Bucket S3 (da DED AI ou do cliente) ou uma pasta local.",
        ),
        Field("region", "Região AWS", required=False, default="us-east-1", advanced=True),
        Field(
            "glue_database",
            "Database do Glue (Athena)",
            required=False,
            advanced=True,
            help="Se informado, registra as tabelas para consulta no Athena.",
        ),
        Field(
            "aws_access_key_id",
            "AWS access key",
            required=False,
            advanced=True,
            help="Vazio = usa a role do Hub (recomendado).",
        ),
        Field("aws_secret_access_key", "AWS secret key", type="password", secret=True, required=False, advanced=True),
    ]

    def store(self) -> _Store:
        return _Store(self.config["uri"], self.config)

    def check(self) -> None:
        try:
            self.store().check()
        except Exception as exc:  # noqa: BLE001
            raise ConnectorError(f"Não consegui gravar em {self.config['uri']}: {exc}") from exc

    def open_stream(self, ctx: WriteContext, schema: pa.Schema) -> StreamWriter:
        return _LakehouseWriter(self, ctx, schema)

    def register_glue(self, ctx: WriteContext, location: str, schema: pa.Schema) -> None:
        import boto3

        glue = boto3.client("glue", region_name=self.config.get("region") or "us-east-1")
        db = self.config["glue_database"]
        name = slug(f"{ctx.client_slug}__{ctx.connection_slug}__{ctx.stream}")
        columns = [
            {
                "Name": f.name.lower(),
                "Type": GLUE_TYPES[arrow_type_name(f.type)],
                "Comment": f"PII: {ctx.pii_columns[f.name]} ({ctx.pii_policy.get(f.name)})"
                if f.name in ctx.pii_columns
                else "",
            }
            for f in schema
        ]
        table_input = {
            "Name": name,
            "TableType": "EXTERNAL_TABLE",
            "Parameters": {
                "classification": "parquet",
                "hub_connection": ctx.connection_id,
                "hub_client": ctx.client_slug,
                "pii_columns": ",".join(ctx.pii_columns),
            },
            "PartitionKeys": [{"Name": "dt", "Type": "string"}],
            "StorageDescriptor": {
                "Columns": columns,
                "Location": location,
                "InputFormat": "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat",
                "OutputFormat": "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat",
                "SerdeInfo": {"SerializationLibrary": "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"},
            },
        }
        try:
            glue.update_table(DatabaseName=db, TableInput=table_input)
        except glue.exceptions.EntityNotFoundException:
            glue.create_table(DatabaseName=db, TableInput=table_input)
        part = dict(table_input["StorageDescriptor"], Location=f"{location}dt={ctx.dt}/")
        try:
            glue.create_partition(
                DatabaseName=db, TableName=name, PartitionInput={"Values": [ctx.dt], "StorageDescriptor": part}
            )
        except glue.exceptions.AlreadyExistsException:
            glue.update_partition(
                DatabaseName=db,
                TableName=name,
                PartitionValueList=[ctx.dt],
                PartitionInput={"Values": [ctx.dt], "StorageDescriptor": part},
            )
