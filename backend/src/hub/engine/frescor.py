"""Frescor dos dados de cada stream: a data do registro mais recente que veio da fonte.

Ordem para achar a coluna de data:
  1. o cursor do incremental, se for data/hora;
  2. uma coluna com nome de "atualizado em" (updated_at, data_atualizacao, modified...);
  3. uma coluna com nome de "criado em" ou de data do fato (created_at, data_emissao, data...).
Sem coluna de data, o frescor é a hora da leitura (metodo "leitura").

O resultado vai para o manifesto, para as estatísticas da execução e, pelo banco, para o painel.
"""

from __future__ import annotations

import os
import re
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pyarrow as pa
import pyarrow.compute as pc

_ATUALIZACAO = re.compile(
    r"^(updated|modified|changed|last_?modified|last_?update|alterad|atualizad|data_?(de_)?(atualizacao|alteracao|modificacao)"
    r"|dt_?(atualizacao|alteracao)|_?sdc_|_?ab_|systemmodstamp|lastmodifieddate|update_?time|mtime)",
    re.I,
)
_CRIACAO = re.compile(
    r"^(created|inserted|criad|data_?(de_)?(criacao|cadastro|inclusao|emissao|venda|pedido|movimento|referencia|competencia)?$"
    r"|dt_|date$|data$|timestamp$|ts$|event_?time|occurred)",
    re.I,
)


def _eh_data(t: pa.DataType) -> bool:
    return pa.types.is_timestamp(t) or pa.types.is_date(t)


def escolher_coluna(schema: pa.Schema, cursor: str | None) -> tuple[str | None, str]:
    nomes = {f.name: f.type for f in schema}
    if cursor and cursor in nomes and (_eh_data(nomes[cursor]) or pa.types.is_string(nomes[cursor])):
        return cursor, "cursor"
    for padrao in (_ATUALIZACAO, _CRIACAO):
        for f in schema:
            if padrao.search(f.name) and (_eh_data(f.type) or pa.types.is_string(f.type)):
                return f.name, "coluna"
    for f in schema:  # qualquer coluna de data/hora
        if pa.types.is_timestamp(f.type):
            return f.name, "coluna"
    return None, "leitura"


def _max(col: pa.ChunkedArray | pa.Array) -> datetime | None:
    t = col.type
    try:
        if pa.types.is_string(t) or pa.types.is_large_string(t):
            col = pc.cast(col, pa.timestamp("us"), safe=False)
        elif pa.types.is_timestamp(t) and t.tz:
            col = pc.cast(col, pa.timestamp("us", tz="UTC"))
        v = pc.max(col).as_py()
    except pa.ArrowInvalid, pa.ArrowNotImplementedError, ValueError:
        return None
    if v is None:
        return None
    if isinstance(v, date) and not isinstance(v, datetime):
        v = datetime(v.year, v.month, v.day)
    if v.tzinfo is None:  # data sem fuso: horário local da empresa (padrão São Paulo)
        v = v.replace(tzinfo=ZoneInfo(os.environ.get("HUB_TIMEZONE") or "America/Sao_Paulo"))
    return v.astimezone(UTC)


class Frescor:
    """Acompanha o registro mais recente enquanto os blocos de um stream são lidos."""

    def __init__(self, cursor: str | None = None):
        self.cursor = cursor
        self.coluna: str | None = None
        self.metodo = "leitura"
        self.mais_recente: datetime | None = None
        self._escolhida = False

    def observar(self, table: pa.Table) -> None:
        if table.num_rows == 0:
            return
        if not self._escolhida:
            self.coluna, self.metodo = escolher_coluna(table.schema, self.cursor)
            self._escolhida = True
        if not self.coluna or self.coluna not in table.column_names:
            return
        v = _max(table.column(self.coluna))
        agora = datetime.now(UTC)
        if v is not None and v <= agora.replace(year=agora.year + 1):  # ignora datas absurdas no futuro
            self.mais_recente = v if self.mais_recente is None else max(self.mais_recente, v)

    def resultado(self, lido_em: datetime | None = None) -> dict:
        lido = (lido_em or datetime.now(UTC)).astimezone(UTC)
        mais = self.mais_recente
        return {
            "coluna": self.coluna,
            "metodo": self.metodo if mais else "leitura",
            "dado_mais_recente": mais.isoformat() if mais else None,
            "lido_em": lido.isoformat(),
            "atraso_segundos": int((lido - mais).total_seconds()) if mais else None,
        }
