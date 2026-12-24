"""Destinos relacionais pelo SQLAlchemy: MySQL/MariaDB, SQL Server, Oracle e SQLite.

Uma tabela por stream (<conexão>__<stream>), criada e ampliada sozinha (colunas novas entram).
O lote vai primeiro para uma tabela temporária e, no fim, entra na final numa transação:
  full_refresh  apaga a final e copia tudo (quem consulta nunca vê pela metade)
  incremental   com chave primária, troca as linhas que já existem (upsert); sem chave, acrescenta
O PostgreSQL tem destino próprio (postgres.py), mais rápido, com COPY.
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
    arrow_type_name,
)

LOTE = 2_000  # linhas por insert (executemany)


def nome(valor: str, limite: int = 60) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", valor.lower()).strip("_")[:limite] or "dados"


def tipo_sql(t: pa.DataType, dialeto: str) -> sa.types.TypeEngine:
    n = arrow_type_name(t)
    if n == "boolean":
        return sa.Integer() if dialeto == "oracle" else sa.Boolean()
    if n == "integer":
        return sa.BigInteger()
    if n == "number":
        if dialeto == "oracle":  # no Oracle a precisão do FLOAT é binária: BINARY_DOUBLE é o double de 64 bits
            from sqlalchemy.dialects import oracle

            return oracle.BINARY_DOUBLE()
        return sa.Float(precision=53)
    if n == "date":
        return sa.Date()
    if n == "timestamp":
        return sa.DateTime()
    if n == "binary":
        return sa.LargeBinary()
    return sa.UnicodeText()


class _SqlWriter(StreamWriter):
    def __init__(self, dest: SqlDestination, ctx: WriteContext, schema: pa.Schema):
        self.dest, self.ctx = dest, ctx
        self.engine = dest.engine()
        self.dialeto = self.engine.dialect.name
        self.schema_name = dest.schema_name()
        lim = 30 if self.dialeto == "oracle" else 60
        self.nome_final = nome(f"{ctx.connection_slug}__{ctx.stream}", lim)
        self.nome_tmp = nome(f"hubtmp_{ctx.run_id}_{ctx.stream}", lim)
        self.meta = sa.MetaData(schema=self.schema_name)
        self.final: sa.Table | None = None
        self.tmp: sa.Table | None = None
        self.colunas: list[str] = []
        self.rows = 0

    def _colunas(self, schema: pa.Schema) -> list[sa.Column]:
        return [sa.Column(nome(f.name), tipo_sql(f.type, self.dialeto)) for f in schema]

    def _preparar(self, table: pa.Table) -> None:
        if self.final is not None:
            return
        cols = self._colunas(table.schema)
        self.colunas = [c.name for c in cols]
        insp = sa.inspect(self.engine)
        with self.engine.begin() as conn:
            if insp.has_table(self.nome_final, schema=self.schema_name):
                existentes = {c["name"].lower() for c in insp.get_columns(self.nome_final, schema=self.schema_name)}
                alvo = self.dest.qualificado(self.engine, self.nome_final)
                for c in cols:
                    if c.name not in existentes:
                        q = self.engine.dialect.identifier_preparer.quote
                        ddl = f"{q(c.name)} {c.type.compile(self.engine.dialect)}"
                        conn.execute(sa.text(f"alter table {alvo} add {ddl}"))
            else:
                nova = sa.Table(self.nome_final, sa.MetaData(schema=self.schema_name), *self._colunas(table.schema))
                nova.create(conn)
            if insp.has_table(self.nome_tmp, schema=self.schema_name):
                sa.Table(self.nome_tmp, sa.MetaData(schema=self.schema_name)).drop(conn)
            self.tmp = sa.Table(self.nome_tmp, self.meta, *self._colunas(table.schema))
            self.tmp.create(conn)
        self.final = sa.Table(self.nome_final, sa.MetaData(schema=self.schema_name), autoload_with=self.engine)

    def write(self, table: pa.Table) -> None:
        if table.num_rows == 0:
            return
        self._preparar(table)
        renome = {f.name: nome(f.name) for f in table.schema}
        linhas = [
            {renome[k]: self._valor(v) for k, v in r.items() if renome.get(k) in self.colunas}
            for r in table.to_pylist()
        ]
        with self.engine.begin() as conn:
            for i in range(0, len(linhas), LOTE):
                conn.execute(self.tmp.insert(), linhas[i : i + LOTE])
        self.rows += table.num_rows

    def _valor(self, v):
        if self.dialeto == "oracle" and isinstance(v, bool):
            return int(v)
        return v

    def close(self) -> WriteResult:
        alvo = f"{self.schema_name}.{self.nome_final}" if self.schema_name else self.nome_final
        if self.final is None:
            return WriteResult(0, 0, alvo)
        cols = [self.final.c[c] for c in self.colunas if c in self.final.c]
        tmp_cols = [self.tmp.c[c.name] for c in cols]
        pk = [nome(c) for c in self.ctx.primary_key if nome(c) in self.colunas]
        with self.engine.begin() as conn:
            if self.ctx.sync_mode == "full_refresh":
                conn.execute(sa.delete(self.final))
            elif pk:
                existe = sa.exists().where(sa.and_(*[self.tmp.c[c] == self.final.c[c] for c in pk]))
                conn.execute(sa.delete(self.final).where(existe))
            conn.execute(sa.insert(self.final).from_select([c.name for c in cols], sa.select(*tmp_cols)))
            self.tmp.drop(conn)
        return WriteResult(self.rows, 0, alvo)

    def abort(self) -> None:
        if self.tmp is not None:
            with self.engine.begin() as conn:
                self.tmp.drop(conn, checkfirst=True)


class SqlDestination(DestinationConnector):
    """Base dos destinos relacionais. Cada banco define o driver e os campos."""

    driver = ""
    porta = 0
    nome_banco = "banco"

    def url(self) -> str:
        c = self.config
        return (
            f"{self.driver}://{quote_plus(str(c['username']))}:{quote_plus(str(c['password']))}"
            f"@{c['host']}:{int(c.get('port') or self.porta)}/{quote_plus(str(c.get('database') or ''))}"
        )

    def engine(self) -> sa.Engine:
        if not hasattr(self, "_engine"):
            self._engine = sa.create_engine(self.url(), pool_pre_ping=True)
        return self._engine

    def schema_name(self) -> str | None:
        return (self.config.get("schema") or "").strip() or None

    def qualificado(self, engine: sa.Engine, tabela: str) -> str:
        q = engine.dialect.identifier_preparer.quote
        s = self.schema_name()
        return f"{q(s)}.{q(tabela)}" if s else q(tabela)

    def check(self) -> None:
        try:
            with self.engine().begin() as conn:
                conn.execute(sa.text("select 1 from dual" if self.engine().dialect.name == "oracle" else "select 1"))
        except Exception as exc:  # noqa: BLE001
            raise ConnectorError(f"Não consegui conectar ao {self.nome_banco} de destino: {exc}") from exc

    def open_stream(self, ctx: WriteContext, schema: pa.Schema) -> StreamWriter:
        return _SqlWriter(self, ctx, schema)


_CAMPOS = [
    Field("host", "Endereço do servidor", placeholder="db.empresa.com.br"),
    Field("username", "Usuário"),
    Field("password", "Senha", type="password", secret=True),
]


class MySqlDestination(SqlDestination):
    key = "mysql_destino"
    title = "MySQL / MariaDB"
    description = "Grava em tabelas de um MySQL ou MariaDB (também Amazon RDS, Aurora MySQL e PlanetScale)."
    driver, porta, nome_banco = "mysql+pymysql", 3306, "MySQL"
    fields = [
        _CAMPOS[0],
        Field("port", "Porta", type="number", default=3306),
        Field("database", "Banco de dados"),
        *_CAMPOS[1:],
    ]

    def schema_name(self) -> str | None:
        return None  # no MySQL o "schema" é o próprio banco da conexão

    def url(self) -> str:
        return super().url() + "?charset=utf8mb4"


class SqlServerDestination(SqlDestination):
    key = "sqlserver_destino"
    title = "SQL Server"
    description = "Grava em tabelas de um Microsoft SQL Server ou Azure SQL."
    driver, porta, nome_banco = "mssql+pymssql", 1433, "SQL Server"
    fields = [
        _CAMPOS[0],
        Field("port", "Porta", type="number", default=1433),
        Field("database", "Banco de dados"),
        *_CAMPOS[1:],
        Field("schema", "Schema", required=False, default="dbo", advanced=True),
    ]


class OracleDestination(SqlDestination):
    key = "oracle_destino"
    title = "Oracle"
    description = "Grava em tabelas de um Oracle Database (também Autonomous Database e RDS Oracle)."
    driver, porta, nome_banco = "oracle+oracledb", 1521, "Oracle"
    fields = [
        _CAMPOS[0],
        Field("port", "Porta", type="number", default=1521),
        Field("service_name", "Service name", placeholder="ORCLPDB1"),
        *_CAMPOS[1:],
        Field("schema", "Schema (dono das tabelas)", required=False, advanced=True),
    ]

    def url(self) -> str:
        c = self.config
        return (
            f"{self.driver}://{quote_plus(str(c['username']))}:{quote_plus(str(c['password']))}"
            f"@{c['host']}:{int(c.get('port') or 1521)}/?service_name={quote_plus(str(c['service_name']))}"
        )


class SqliteDestination(SqlDestination):
    key = "sqlite_destino"
    title = "SQLite (arquivo)"
    description = "Grava num arquivo SQLite: bom para testes e para levar os dados num arquivo só."
    nome_banco = "SQLite"
    fields = [Field("path", "Caminho do arquivo", placeholder="/dados/hub.sqlite")]

    def url(self) -> str:
        return f"sqlite:///{self.config['path']}"

    def schema_name(self) -> str | None:
        return None
