"""Destino "Lakehouse DED AI": os dados ficam no bronze da organização no lakehouse da DED AI.

Quem grava é o job de refine (ded-ai-dlh-refine, comando "dlh-refine hub"), orquestrado pelo
Airflow: landing → bronze em <bronze>/hub/<organização>/<conexão>/<stream>/dt=AAAA-MM-DD/ e a
tabela <conexão>__<stream> no database do Glue da organização (hub_<organização>). Não há
entrega extra, por isso o formulário não tem campos.
"""

from __future__ import annotations

import pyarrow as pa

from hub.connectors.base import ConnectorError, DestinationConnector, StreamWriter, WriteContext


class DedAiLakehouseDestination(DestinationConnector):
    key = "dedai_lakehouse"
    title = "Lakehouse DED AI"
    description = (
        "Os dados ficam no lakehouse da DED AI, separados por organização (Parquet, catálogo para "
        "consultas SQL). Nada para configurar."
    )
    fields = []

    def check(self) -> None:
        """Nada a testar: o acesso é da própria plataforma."""

    def open_stream(self, ctx: WriteContext, schema: pa.Schema) -> StreamWriter:
        raise ConnectorError("O Lakehouse DED AI é gravado pelo pipeline (Airflow: ingest → refine), não pelo worker.")
