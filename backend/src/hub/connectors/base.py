"""Contrato dos conectores do Hub.

Fonte (SourceConnector)
    fields      formulário que o painel monta (e que o cliente preenche pelo link)
    check()     testa acesso (URL, usuário, senha...) e levanta ConnectorError com uma
                mensagem que o cliente entende
    discover()  lista os streams (tabelas, endpoints, arquivos) com colunas
    read()      lê um stream em blocos (pyarrow.Table) e devolve o novo estado
                incremental junto de cada bloco

Destino (DestinationConnector)
    check()
    open_stream() -> StreamWriter: write(bloco) e close() -> WriteResult

Conector novo: subclasse em connectors/sources ou connectors/destinations e registro em
connectors/registry.py. API REST: basta um YAML (connectors/templates ou gerado pela IA).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar

import pyarrow as pa


class ConnectorError(Exception):
    """Erro com mensagem para pessoas (aparece no painel e no formulário do cliente)."""


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    type: str = "text"  # text password number select textarea boolean url
    required: bool = True
    secret: bool = False  # cifrado no banco, nunca devolvido pela API
    default: Any = None
    help: str = ""
    placeholder: str = ""
    options: list[str] = field(default_factory=list)
    advanced: bool = False  # escondido no formulário do cliente

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Column:
    name: str
    type: str  # string integer number boolean date timestamp json binary


@dataclass
class StreamInfo:
    name: str
    columns: list[Column] = field(default_factory=list)
    primary_key: list[str] = field(default_factory=list)
    cursor_candidates: list[str] = field(default_factory=list)
    supports_incremental: bool = False
    description: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class StreamSpec:
    """Como a conexão quer ler o stream."""

    name: str
    sync_mode: str = "full_refresh"  # full_refresh incremental
    cursor: str | None = None
    primary_key: list[str] = field(default_factory=list)


@dataclass
class ReadBatch:
    table: pa.Table
    # Estado a gravar se este bloco (e os anteriores) chegarem ao destino.
    state: dict | None = None


@dataclass
class WriteContext:
    client_id: str
    client_slug: str
    connection_id: str
    connection_slug: str
    stream: str
    sync_mode: str
    primary_key: list[str]
    run_id: str
    dt: str  # partição (YYYY-MM-DD, America/Sao_Paulo)
    source_connector: str
    pii_columns: dict[str, str] = field(default_factory=dict)  # coluna -> tipo de dado pessoal
    pii_policy: dict[str, str] = field(default_factory=dict)  # coluna -> keep/mask/hash/drop
    frescor: dict = field(default_factory=dict)  # registro mais recente da fonte (engine/frescor.py)


@dataclass
class WriteResult:
    rows: int = 0
    bytes: int = 0
    location: str = ""
    files: list[str] = field(default_factory=list)


def field_values(fields: list[Field], config: dict) -> dict:
    """Aplica os padrões e valida os obrigatórios."""
    out = dict(config)
    missing = []
    for f in fields:
        if out.get(f.name) in (None, "") and f.default is not None:
            out[f.name] = f.default
        if f.required and out.get(f.name) in (None, ""):
            missing.append(f.label)
    if missing:
        raise ConnectorError("Preencha: " + ", ".join(missing))
    return out


class SourceConnector(ABC):
    key: ClassVar[str]
    title: ClassVar[str]
    category: ClassVar[str]  # banco arquivo api saas publico
    description: ClassVar[str] = ""
    fields: ClassVar[list[Field]] = []

    def __init__(self, config: dict):
        self.config = field_values(self.get_fields(), config)

    @classmethod
    def get_fields(cls) -> list[Field]:
        return list(cls.fields)

    @classmethod
    def describe(cls) -> dict:
        return {
            "key": cls.key,
            "title": cls.title,
            "category": cls.category,
            "description": cls.description,
            "fields": [f.as_dict() for f in cls.get_fields()],
        }

    @abstractmethod
    def check(self) -> None: ...

    @abstractmethod
    def discover(self) -> list[StreamInfo]: ...

    @abstractmethod
    def read(self, stream: StreamSpec, state: dict) -> Iterator[ReadBatch]: ...

    def close(self) -> None:  # noqa: B027 - opcional
        """Libera conexões abertas."""


class StreamWriter(ABC):
    @abstractmethod
    def write(self, table: pa.Table) -> None: ...

    @abstractmethod
    def close(self) -> WriteResult: ...

    def abort(self) -> None:  # noqa: B027 - opcional
        """Desfaz o que for possível quando a leitura falha no meio."""


class DestinationConnector(ABC):
    key: ClassVar[str]
    title: ClassVar[str]
    description: ClassVar[str] = ""
    fields: ClassVar[list[Field]] = []

    def __init__(self, config: dict):
        self.config = field_values(self.fields, config)

    @classmethod
    def describe(cls) -> dict:
        return {
            "key": cls.key,
            "title": cls.title,
            "category": "destino",
            "description": cls.description,
            "fields": [f.as_dict() for f in cls.fields],
        }

    @abstractmethod
    def check(self) -> None: ...

    @abstractmethod
    def open_stream(self, ctx: WriteContext, schema: pa.Schema) -> StreamWriter: ...


# ------------------------------------------------------------------ utilidades de tipos
def arrow_type_name(t: pa.DataType) -> str:
    if pa.types.is_boolean(t):
        return "boolean"
    if pa.types.is_integer(t):
        return "integer"
    if pa.types.is_floating(t) or pa.types.is_decimal(t):
        return "number"
    if pa.types.is_date(t):
        return "date"
    if pa.types.is_timestamp(t):
        return "timestamp"
    if pa.types.is_binary(t) or pa.types.is_large_binary(t):
        return "binary"
    return "string"


def records_to_table(records: list[dict], columns: list[str] | None = None) -> pa.Table:
    """Lista de dicionários -> Arrow. Valores aninhados viram JSON; tipos mistos viram texto."""
    import json
    from datetime import date, datetime
    from decimal import Decimal
    from uuid import UUID

    if not records:
        return pa.table({c: pa.array([], pa.string()) for c in (columns or [])})
    cols = columns or list(dict.fromkeys(k for r in records for k in r))

    def norm(v):
        if isinstance(v, (dict, list)):
            return json.dumps(v, ensure_ascii=False, default=str)
        if isinstance(v, UUID):
            return str(v)
        if isinstance(v, memoryview):
            return bytes(v)
        return v

    data = {c: [norm(r.get(c)) for r in records] for c in cols}
    arrays = {}
    for c, values in data.items():
        try:
            arr = pa.array(values)
            if pa.types.is_null(arr.type):
                arr = arr.cast(pa.string())
        except pa.ArrowInvalid, pa.ArrowTypeError, OverflowError:
            arr = pa.array(
                [
                    None
                    if v is None
                    else v.isoformat()
                    if isinstance(v, (date, datetime))
                    else str(v)
                    if isinstance(v, Decimal)
                    else str(v)
                    for v in values
                ],
                pa.string(),
            )
        arrays[c] = arr
    return pa.table(arrays)
