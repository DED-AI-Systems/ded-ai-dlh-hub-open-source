"""Destino PostgreSQL: uma tabela por stream no schema escolhido.

full_refresh  grava numa tabela temporária e troca no fim (quem consulta nunca vê pela metade)
incremental   acrescenta; com chave primária, atualiza o que já existe (upsert)
"""

from __future__ import annotations

import re
from urllib.parse import quote_plus

import pyarrow as pa
import sqlalchemy as sa

from hub.connectors.base import (
    ConnectorError,
    DestinationConnector,
    Field,
    StreamWriter,
    WriteContext,
    WriteResult,
)

PG_TYPES = {
    "boolean": "boolean",
    "integer": "bigint",
    "number": "double precision",
    "date": "date",
    "timestamp": "timestamp",
    "binary": "bytea",
    "string": "text",
}


def ident(name: str) -> str:
    return '"' + re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_")[:63] + '"'


class _PgWriter(StreamWriter):
    def __init__(self, dest: PostgresDestination, ctx: WriteContext, schema: pa.Schema):
        from hub.connectors.base import arrow_type_name

        self.dest, self.ctx = dest, ctx
        self.engine = dest.engine()
        self.schema_name = ident(dest.config.get("schema") or "public")
        self.table = ident(f"{ctx.connection_slug}__{ctx.stream}")
        self.target = f"{self.schema_name}.{self.table}"
        self.staging = f"{self.schema_name}.{ident(f'_hub_tmp_{ctx.run_id}_{ctx.stream}')}"
        self.columns: list[tuple[str, str]] = []
        self.arrow_type_name = arrow_type_name
        self.rows = 0
        self.created = False

    def _ensure(self, table: pa.Table) -> None:
        if self.created:
            return
        self.columns = [(f.name, PG_TYPES[self.arrow_type_name(f.type)]) for f in table.schema]
        cols = ", ".join(f"{ident(n)} {t}" for n, t in self.columns)
        with self.engine.begin() as conn:
            conn.execute(sa.text(f"create schema if not exists {self.schema_name}"))
            conn.execute(sa.text(f"create table if not exists {self.target} ({cols})"))
            # Colunas novas na origem entram na tabela de destino.
            existing = {
                r[0]
                for r in conn.execute(
                    sa.text(
                        "select column_name from information_schema.columns where table_schema = :s and table_name = :t"
                    ),
                    {"s": self.schema_name.strip('"'), "t": self.table.strip('"')},
                )
            }
            for n, t in self.columns:
                if n.lower() not in existing and ident(n).strip('"') not in existing:
                    conn.execute(sa.text(f"alter table {self.target} add column {ident(n)} {t}"))
            conn.execute(sa.text(f"drop table if exists {self.staging}"))
            conn.execute(sa.text(f"create table {self.staging} (like {self.target} including defaults)"))
        self.created = True

    def write(self, table: pa.Table) -> None:
        if table.num_rows == 0:
            return
        self._ensure(table)
        names = [n for n, _ in self.columns if n in table.column_names]
        raw = self.engine.raw_connection()
        try:
            cur = raw.cursor()
            cols = ", ".join(ident(n) for n in names)
            with cur.copy(f"copy {self.staging} ({cols}) from stdin") as copy:
                for row in table.select(names).to_pylist():
                    copy.write_row([row[n] for n in names])
            raw.commit()
        finally:
            raw.close()
        self.rows += table.num_rows

    def close(self) -> WriteResult:
        if not self.created:
            return WriteResult(0, 0, self.target)
        cols = ", ".join(ident(n) for n, _ in self.columns)
        pk = [ident(c) for c in self.ctx.primary_key if c in dict(self.columns)]
        with self.engine.begin() as conn:
            if self.ctx.sync_mode == "full_refresh":
                conn.execute(sa.text(f"truncate {self.target}"))
                conn.execute(sa.text(f"insert into {self.target} ({cols}) select {cols} from {self.staging}"))
            elif pk:
                conn.execute(
                    sa.text(
                        f"delete from {self.target} t using {self.staging} s where "
                        + " and ".join(f"t.{c} = s.{c}" for c in pk)
                    )
                )
                conn.execute(sa.text(f"insert into {self.target} ({cols}) select {cols} from {self.staging}"))
            else:
                conn.execute(sa.text(f"insert into {self.target} ({cols}) select {cols} from {self.staging}"))
            conn.execute(sa.text(f"drop table if exists {self.staging}"))
        return WriteResult(self.rows, 0, self.target)

    def abort(self) -> None:
        with self.engine.begin() as conn:
            conn.execute(sa.text(f"drop table if exists {self.staging}"))


class PostgresDestination(DestinationConnector):
    key = "postgres_destino"
    title = "PostgreSQL"
    description = "Grava em tabelas de um PostgreSQL (também Supabase, Neon, Amazon RDS e Aurora PostgreSQL)."
    fields = [
        Field("host", "Endereço do servidor"),
        Field("port", "Porta", type="number", default=5432),
        Field("database", "Banco de dados"),
        Field("username", "Usuário"),
        Field("password", "Senha", type="password", secret=True),
        Field("schema", "Schema", required=False, default="hub"),
    ]

    def engine(self) -> sa.Engine:
        c = self.config
        url = (
            f"postgresql+psycopg://{quote_plus(str(c['username']))}:{quote_plus(str(c['password']))}"
            f"@{c['host']}:{int(c['port'])}/{quote_plus(str(c['database']))}"
        )
        return sa.create_engine(url, pool_pre_ping=True)

    def check(self) -> None:
        try:
            with self.engine().begin() as conn:
                conn.execute(sa.text("select 1"))
        except Exception as exc:  # noqa: BLE001
            raise ConnectorError(f"Não consegui conectar ao PostgreSQL de destino: {exc}") from exc

    def open_stream(self, ctx: WriteContext, schema: pa.Schema) -> StreamWriter:
        return _PgWriter(self, ctx, schema)
