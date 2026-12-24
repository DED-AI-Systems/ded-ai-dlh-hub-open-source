"""Bancos relacionais: PostgreSQL, MySQL/MariaDB, SQL Server, Oracle (e SQLite para testes).

Leitura em blocos com cursor do servidor (não carrega a tabela na memória).
Incremental por coluna cursor (ex.: updated_at ou id): lê só o que for maior que o último
valor gravado no estado. A captura de mudanças pelo log (CDC) está no roadmap.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from typing import ClassVar
from urllib.parse import quote_plus

import sqlalchemy as sa
from sqlalchemy.engine import Engine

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

BATCH_ROWS = 50_000

COMMON_FIELDS = [
    Field("host", "Endereço do servidor", placeholder="db.empresa.com.br"),
    Field("port", "Porta", type="number"),
    Field("database", "Banco de dados"),
    Field("username", "Usuário"),
    Field("password", "Senha", type="password", secret=True),
    Field(
        "schemas",
        "Schemas",
        required=False,
        help="Separados por vírgula. Vazio = todos os que o usuário enxerga.",
        advanced=True,
    ),
    Field("ssl", "Exigir SSL", type="boolean", required=False, default=False, advanced=True),
]

SYSTEM_SCHEMAS = {
    "information_schema",
    "pg_catalog",
    "pg_toast",
    "mysql",
    "performance_schema",
    "sys",
    "INFORMATION_SCHEMA",
    "guest",
    "db_owner",
    "db_accessadmin",
    "db_securityadmin",
    "db_ddladmin",
    "db_backupoperator",
    "db_datareader",
    "db_datawriter",
    "db_denydatareader",
    "db_denydatawriter",
}


def column_type(sa_type: sa.types.TypeEngine) -> str:
    try:
        py = sa_type.python_type
    except NotImplementedError:
        return "string"
    if py is bool:
        return "boolean"
    if py is int:
        return "integer"
    if py in (float, Decimal):
        return "number"
    if py is datetime:
        return "timestamp"
    if py is date:
        return "date"
    if py in (dict, list):
        return "json"
    if py is bytes:
        return "binary"
    return "string"


def encode_cursor(value) -> dict:
    if isinstance(value, datetime):
        return {"value": value.isoformat(), "type": "timestamp"}
    if isinstance(value, date):
        return {"value": value.isoformat(), "type": "date"}
    if isinstance(value, (int, Decimal)) and not isinstance(value, bool):
        return {"value": str(value), "type": "number"}
    return {"value": str(value), "type": "string"}


def decode_cursor(state: dict):
    value, kind = state.get("value"), state.get("type")
    if value is None:
        return None
    if kind == "timestamp":
        return datetime.fromisoformat(value)
    if kind == "date":
        return date.fromisoformat(value)
    if kind == "number":
        return Decimal(value) if "." in value else int(value)
    return value


class SqlSource(SourceConnector):
    category = "banco"
    driver: ClassVar[str]
    default_port: ClassVar[int]

    @classmethod
    def get_fields(cls) -> list[Field]:
        fields = []
        for f in COMMON_FIELDS:
            if f.name == "port":
                f = Field("port", "Porta", type="number", default=cls.default_port)
            fields.append(f)
        return fields

    def url(self) -> str:
        c = self.config
        user, pwd = quote_plus(str(c["username"])), quote_plus(str(c["password"]))
        return f"{self.driver}://{user}:{pwd}@{c['host']}:{int(c['port'])}/{quote_plus(str(c['database']))}"

    def connect_args(self) -> dict:
        return {}

    _engine: Engine | None = None

    def engine(self) -> Engine:
        if self._engine is None:
            self._engine = sa.create_engine(
                self.url(), connect_args=self.connect_args(), pool_pre_ping=True, pool_size=1, max_overflow=0
            )
        return self._engine

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def check(self) -> None:
        try:
            with self.engine().connect() as conn:
                conn.execute(sa.text(self.ping_sql()))
        except Exception as exc:  # noqa: BLE001 - mensagem para o usuário
            raise ConnectorError(f"Não consegui conectar ao banco: {friendly(exc)}") from exc

    def ping_sql(self) -> str:
        return "select 1"

    def schemas(self, inspector) -> list[str | None]:
        wanted = [s.strip() for s in str(self.config.get("schemas") or "").split(",") if s.strip()]
        if wanted:
            return wanted
        return [s for s in inspector.get_schema_names() if s not in SYSTEM_SCHEMAS and not s.startswith("pg_")]

    def discover(self) -> list[StreamInfo]:
        try:
            inspector = sa.inspect(self.engine())
            streams = []
            for schema in self.schemas(inspector):
                names = inspector.get_table_names(schema=schema) + inspector.get_view_names(schema=schema)
                for table in sorted(set(names)):
                    cols = inspector.get_columns(table, schema=schema)
                    try:
                        pk = inspector.get_pk_constraint(table, schema=schema).get("constrained_columns") or []
                    except Exception:  # noqa: BLE001 - views não têm PK
                        pk = []
                    columns = [Column(c["name"], column_type(c["type"])) for c in cols]
                    cursors = [c.name for c in columns if c.type in ("timestamp", "date")]
                    cursors += [c for c in pk if any(x.name == c and x.type == "integer" for x in columns)]
                    streams.append(
                        StreamInfo(
                            name=f"{schema}.{table}" if schema else table,
                            columns=columns,
                            primary_key=list(pk),
                            cursor_candidates=cursors,
                            supports_incremental=bool(cursors),
                        )
                    )
            return streams
        except ConnectorError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ConnectorError(f"Não consegui listar as tabelas: {friendly(exc)}") from exc

    def table_ref(self, name: str) -> sa.Table:
        schema, _, table = name.rpartition(".")
        return sa.Table(table, sa.MetaData(), schema=schema or None, autoload_with=self.engine())

    def read(self, stream: StreamSpec, state: dict) -> Iterator[ReadBatch]:
        table = self.table_ref(stream.name)
        query = sa.select(table)
        cursor_col = None
        if stream.sync_mode == "incremental":
            if not stream.cursor or stream.cursor not in table.c:
                raise ConnectorError(f"{stream.name}: escolha a coluna de cursor para o modo incremental")
            cursor_col = table.c[stream.cursor]
            last = decode_cursor(state) if state else None
            if last is not None:
                query = query.where(cursor_col > last)
            query = query.order_by(cursor_col)
        columns = [c.name for c in table.columns]
        last_value = None
        with self.engine().connect().execution_options(stream_results=True, yield_per=BATCH_ROWS) as conn:
            result = conn.execute(query)
            while True:
                rows = result.fetchmany(BATCH_ROWS)
                if not rows:
                    break
                records = [dict(zip(columns, row, strict=True)) for row in rows]
                if cursor_col is not None:
                    values = [r[stream.cursor] for r in records if r[stream.cursor] is not None]
                    if values:
                        last_value = max(values)
                yield ReadBatch(
                    records_to_table(records, columns),
                    encode_cursor(last_value) if last_value is not None else None,
                )


def friendly(exc: Exception) -> str:
    text = str(getattr(exc, "orig", None) or exc).strip().splitlines()[0]
    lowered = text.lower()
    if "password" in lowered or "login failed" in lowered or "access denied" in lowered:
        return "usuário ou senha incorretos."
    if (
        "timeout" in lowered
        or "timed out" in lowered
        or "could not connect" in lowered
        or "connection refused" in lowered
    ):
        return "o servidor não respondeu. Confira o endereço, a porta e se o IP do Hub está liberado no firewall."
    if "does not exist" in lowered or "unknown database" in lowered:
        return "o banco informado não existe."
    return text[:300]


class PostgresSource(SqlSource):
    key = "postgres"
    title = "PostgreSQL"
    description = "PostgreSQL 10+ (inclui Amazon RDS/Aurora, Supabase, Azure e Google Cloud SQL)."
    driver = "postgresql+psycopg"
    default_port = 5432

    def connect_args(self) -> dict:
        return {"sslmode": "require"} if self.config.get("ssl") else {}


class MySqlSource(SqlSource):
    key = "mysql"
    title = "MySQL / MariaDB"
    description = "MySQL 5.7+ e MariaDB 10+ (inclui Amazon RDS e Aurora MySQL)."
    driver = "mysql+pymysql"
    default_port = 3306

    def connect_args(self) -> dict:
        return {"ssl": {"ssl": True}} if self.config.get("ssl") else {}


class SqlServerSource(SqlSource):
    key = "sqlserver"
    title = "SQL Server"
    description = "Microsoft SQL Server 2016+ e Azure SQL."
    driver = "mssql+pymssql"
    default_port = 1433


class OracleSource(SqlSource):
    key = "oracle"
    title = "Oracle"
    description = "Oracle Database 12c+ (o campo Banco de dados é o service name)."
    driver = "oracle+oracledb"
    default_port = 1521

    def url(self) -> str:
        c = self.config
        user, pwd = quote_plus(str(c["username"])), quote_plus(str(c["password"]))
        return (
            f"{self.driver}://{user}:{pwd}@{c['host']}:{int(c['port'])}/?service_name={quote_plus(str(c['database']))}"
        )

    def ping_sql(self) -> str:
        return "select 1 from dual"

    def schemas(self, inspector) -> list[str | None]:
        wanted = [s.strip() for s in str(self.config.get("schemas") or "").split(",") if s.strip()]
        return wanted or [str(self.config["username"]).upper()]


class SqliteSource(SqlSource):
    """Arquivo SQLite (útil em testes e para planilhas convertidas)."""

    key = "sqlite"
    title = "SQLite"
    description = "Arquivo SQLite."
    driver = "sqlite"
    default_port = 0
    fields = [Field("path", "Caminho do arquivo")]

    @classmethod
    def get_fields(cls) -> list[Field]:
        return list(cls.fields)

    def url(self) -> str:
        return f"sqlite:///{self.config['path']}"

    def schemas(self, inspector) -> list[str | None]:
        return [None]
