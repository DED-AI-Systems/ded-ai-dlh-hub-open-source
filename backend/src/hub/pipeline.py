"""Peças do Hub usadas pelos jobs do pipeline (ded-ai-dlh-ingest e ded-ai-dlh-refine).

Cada conexão do Hub vira uma DAG no Airflow (ded-ai-dlh-airflow, dags/hub_processos.py):

    abrir → ingest (AWS Batch: dlh-ingest hub) → refine (dlh-refine hub, com a entrega) → fechar

Os jobs leem a conexão, a fonte, o destino e as credenciais deste banco (role hub_pipeline) e
contam o que fizeram em execucao_etapas pela função pipeline_etapa. O status final da etapa
também vem do Airflow (callbacks), inclusive quando o job morre sem avisar.

Layout dos dados (estável: usa os slugs gravados na criação da organização e da conexão):

    landing  hub/<org>/<conexao>/<stream>/dt=<AAAA-MM-DD>/run=<execucao>/part-00000.parquet
                                                                       /_manifest.json
                                                                       /_refinado.json  (refine)
                                                                       /_entregue.json  (entrega)
    bronze   hub/<org>/<conexao>/<stream>/dt=<AAAA-MM-DD>/part-*.parquet + _manifest.json
    Glue     database hub_<org>, tabela <org>__<conexao>__<stream>
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.orm import Session

from hub.engine.runner import JobLog
from hub.models import Conexao, Execucao

log = logging.getLogger("hub.pipeline")

LANDING_ROOT = "hub"


def stream_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:80] or "stream"


def conexao_prefix(conn: Conexao) -> str:
    """hub/<org>/<conexao>/ (slugs fixos, gravados pelo banco na criação)."""
    org = conn.organizacao.slug or str(conn.organizacao_id)[:8]
    con = conn.slug or str(conn.id)[:8]
    return f"{LANDING_ROOT}/{org}/{con}/"


def glue_database(conn: Conexao, prefix: str = "hub_") -> str:
    return re.sub(r"[^a-z0-9_]+", "_", f"{prefix}{conn.organizacao.slug or conn.organizacao_id}".lower())


def run_folder(execucao_id: uuid.UUID | str) -> str:
    return f"run={str(execucao_id).replace('-', '')[:12]}"


def selected_streams(conn: Conexao) -> list[dict]:
    return [s for s in (conn.streams or []) if s.get("selected", True)]


def carregar(session: Session, execucao_id: str) -> Execucao:
    e = session.get(Execucao, uuid.UUID(str(execucao_id)))
    if e is None:
        raise LookupError(f"Execução {execucao_id} não existe no Hub.")
    if e.conexao is None:
        raise LookupError(f"Execução {execucao_id} não é de uma conexão do Hub.")
    return e


def reportar(session: Session, execucao_id, etapa: str, status: str | None, **dados) -> None:
    """Atualiza a etapa (pipeline_etapa). Campos ausentes ficam como estão."""
    session.execute(
        text('select "HubDedAI".pipeline_etapa(cast(:e as uuid), :etapa, :status, cast(:d as jsonb))'),
        {"e": str(execucao_id), "etapa": etapa, "status": status, "d": json.dumps(dados, default=str)},
    )
    session.commit()


@dataclass
class Etapa:
    execucao_id: str
    nome: str
    linhas: int = 0
    bytes: int = 0
    detalhe: dict = field(default_factory=dict)
    pulada: bool = False


@contextmanager
def etapa(session: Session, execucao_id, nome: str, tentativa: int = 1) -> Iterator[Etapa]:
    """Marca a etapa como executando, guarda o log e termina com ok, pulada ou falhou (com o erro).

    O erro sobe de novo: o job sai com código 1 e o Airflow também marca a falha.
    """
    handler = JobLog()
    handler.setLevel(logging.INFO)
    root = logging.getLogger()
    nivel = root.level
    if root.level > logging.INFO or root.level == logging.NOTSET:
        root.setLevel(logging.INFO)
    root.addHandler(handler)
    et = Etapa(str(execucao_id), nome)
    reportar(session, execucao_id, nome, "executando", tentativa=tentativa)
    try:
        yield et
    except Exception as exc:
        session.rollback()
        log.error("%s falhou: %s: %s", nome, type(exc).__name__, exc)
        reportar(
            session,
            execucao_id,
            nome,
            "falhou",
            erro=f"{type(exc).__name__}: {exc}" if not _amigavel(exc) else str(exc),
            log="\n".join(handler.lines),
            linhas=et.linhas,
            bytes=et.bytes,
            detalhe=et.detalhe,
        )
        raise
    finally:
        root.removeHandler(handler)
        root.setLevel(nivel)
    reportar(
        session,
        execucao_id,
        nome,
        "pulada" if et.pulada else "ok",
        log="\n".join(handler.lines),
        linhas=et.linhas,
        bytes=et.bytes,
        detalhe=et.detalhe,
    )


def _amigavel(exc: Exception) -> bool:
    from hub.connectors.base import ConnectorError

    return isinstance(exc, ConnectorError)
