"""Catálogo de conectores: os embutidos, os YAMLs de connectors/templates e os criados no
painel (tabela custom_connectors, inclusive os gerados pela IA)."""

from __future__ import annotations

from importlib import resources

import yaml

from hub.connectors.base import ConnectorError, DestinationConnector, SourceConnector
from hub.connectors.destinations.dedai import DedAiLakehouseDestination
from hub.connectors.destinations.lakehouse import LakehouseDestination
from hub.connectors.destinations.nosql import BuscaDestination, DynamoDestination, MongoDestination
from hub.connectors.destinations.postgres import PostgresDestination
from hub.connectors.destinations.sql import MySqlDestination, OracleDestination, SqliteDestination, SqlServerDestination
from hub.connectors.sources.files import FileSource
from hub.connectors.sources.publico import AneelTarifasSource, BcbSgsSource, CkanSource, PgfnDividaAtivaSource
from hub.connectors.sources.rest import DeclarativeRestSource, SimpleRestSource
from hub.connectors.sources.sql import (
    MySqlSource,
    OracleSource,
    PostgresSource,
    SqliteSource,
    SqlServerSource,
)

BUILTIN_SOURCES: list[type[SourceConnector]] = [
    PostgresSource,
    MySqlSource,
    SqlServerSource,
    OracleSource,
    SqliteSource,
    FileSource,
    SimpleRestSource,
    AneelTarifasSource,
    PgfnDividaAtivaSource,
    BcbSgsSource,
    CkanSource,
]
DESTINATIONS: dict[str, type[DestinationConnector]] = {
    c.key: c
    for c in (
        DedAiLakehouseDestination,
        LakehouseDestination,
        PostgresDestination,
        MySqlDestination,
        SqlServerDestination,
        OracleDestination,
        SqliteDestination,
        MongoDestination,
        DynamoDestination,
        BuscaDestination,
    )
}


def template_sources() -> dict[str, type[SourceConnector]]:
    out = {}
    folder = resources.files("hub.connectors") / "templates"
    for item in sorted(folder.iterdir(), key=lambda p: p.name):
        if item.name.endswith(".yaml"):
            key = item.name.removesuffix(".yaml")
            data = yaml.safe_load(item.read_text(encoding="utf-8"))
            out[key] = DeclarativeRestSource.from_definition(key, data, category="saas")
    return out


def custom_sources(session=None) -> dict[str, type[SourceConnector]]:
    """Conectores personalizados (YAML) da tabela conectores, inclusive os gerados pela IA."""
    if session is None:
        return {}
    from hub.models import Conector

    out = {}
    for row in session.query(Conector).filter(Conector.personalizado.is_(True), Conector.ativo.is_(True)):
        try:
            out[row.id] = DeclarativeRestSource.from_definition(row.id, row.definicao or "", category="api")
        except ConnectorError:
            continue
    return out


def publish_catalog(session) -> int:
    """Publica no Supabase os conectores embutidos (o painel monta os formulários a partir daqui)."""
    from sqlalchemy import text

    from hub.models import Conector
    from hub.timeutil import now

    count = 0
    items = [("fonte", c) for c in {**{c.key: c for c in BUILTIN_SOURCES}, **template_sources()}.values()]
    items += [("destino", c) for c in DESTINATIONS.values()]
    for tipo, cls in items:
        d = cls.describe()
        row = session.get(Conector, d["key"])
        if row is None:
            row = Conector(id=d["key"], tipo=tipo)
            session.add(row)
        if row.personalizado:
            continue
        row.titulo, row.categoria, row.descricao, row.campos = d["title"], d["category"], d["description"], d["fields"]
        row.tipo, row.ativo, row.atualizado_em = tipo, True, now()
        count += 1
    # Instalação própria: o Lakehouse DED AI é da nuvem DED AI (bronze por organização na conta da DED AI).
    session.flush()
    session.execute(
        text("""update "HubDedAI".conectores set ativo = false where id = 'dedai_lakehouse'
                            and to_regprocedure('"HubDedAI".edicao()') is not null
                            and "HubDedAI".edicao() <> 'cloud'""")
    )
    return count


def catalog_sql() -> str:
    """SQL que publica o catálogo embutido (supabase/schema_catalogo.sql), para o painel mostrar os
    conectores antes do worker estar no ar. Não mexe nos personalizados."""
    import json

    def q(value) -> str:
        return "'" + str(value).replace("'", "''") + "'"

    items = [("fonte", c) for c in {**{c.key: c for c in BUILTIN_SOURCES}, **template_sources()}.values()]
    items += [("destino", c) for c in DESTINATIONS.values()]
    rows = []
    for tipo, cls in items:
        d = cls.describe()
        campos = json.dumps(d["fields"], ensure_ascii=False)
        valores = [q(d["key"]), q(tipo), q(d["title"]), q(d["category"]), q(d["description"]), f"{q(campos)}::jsonb"]
        rows.append("  (" + ", ".join(valores) + ")")
    header = (
        "-- =====================================================================================\n"
        "-- DED AI Hub · schema_catalogo.sql\n"
        "-- Catálogo dos conectores embutidos (bancos, arquivos, APIs, SaaS, dados públicos e destinos),\n"
        "-- gerado do código do worker. O worker republica isto sozinho toda vez que inicia; este arquivo\n"
        "-- serve para o painel já mostrar os conectores antes do worker estar no ar.\n"
        "-- Não mexe nos conectores personalizados (criados pelo Construtor). Pode rodar de novo.\n"
        "-- Gerado por: hub catalogo --sql > ../supabase/schema_catalogo.sql  (pasta backend)\n"
        "-- =====================================================================================\n"
    )
    return (
        header
        + 'insert into "HubDedAI".conectores (id, tipo, titulo, categoria, descricao, campos) values\n'
        + ",\n".join(rows)
        + "\non conflict (id) do update set\n"
        + "  tipo = excluded.tipo, titulo = excluded.titulo, categoria = excluded.categoria,\n"
        + "  descricao = excluded.descricao, campos = excluded.campos, ativo = true, atualizado_em = now()\n"
        + 'where not "HubDedAI".conectores.personalizado;\n'
    )


def sources(session=None) -> dict[str, type[SourceConnector]]:
    return {**{c.key: c for c in BUILTIN_SOURCES}, **template_sources(), **custom_sources(session)}


def source_class(key: str, session=None) -> type[SourceConnector]:
    try:
        return sources(session)[key]
    except KeyError as exc:
        raise ConnectorError(f"Conector de origem desconhecido: {key}") from exc


def destination_class(key: str) -> type[DestinationConnector]:
    try:
        return DESTINATIONS[key]
    except KeyError as exc:
        raise ConnectorError(f"Conector de destino desconhecido: {key}") from exc


def secret_fields(cls) -> set[str]:
    return {f.name for f in (cls.get_fields() if hasattr(cls, "get_fields") else cls.fields) if f.secret}
