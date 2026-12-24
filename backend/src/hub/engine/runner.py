"""Execução de uma sincronização: fonte → LGPD → destino, stream por stream.

O estado incremental de um stream só é gravado depois que o destino confirmou a escrita
(close). Se algo falhar no meio, a próxima execução relê a partir do último estado gravado.
"""

from __future__ import annotations

import hashlib
import logging
import re
import traceback

from sqlalchemy.orm import Session

from hub.config import settings
from hub.connectors.base import ConnectorError, StreamSpec, WriteContext
from hub.connectors.registry import destination_class, source_class
from hub.crypto import read_secret
from hub.engine.frescor import Frescor
from hub.governance import pii
from hub.models import Conexao, Destino, EstadoStream, Execucao, Fonte
from hub.timeutil import now

log = logging.getLogger("hub.engine")


def slug(value: str) -> str:
    import unicodedata

    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:60] or "x"


def build_source(session: Session, fonte: Fonte):
    cls = source_class(fonte.conector, session)
    return cls({**(fonte.config or {}), **read_secret(session, fonte.segredo_id)})


def build_destination(session: Session, destino: Destino):
    cls = destination_class(destino.conector)
    return cls({**(destino.config or {}), **read_secret(session, destino.segredo_id)})


class JobLog(logging.Handler):
    """Guarda o log da execução na própria execução (aparece no painel)."""

    def __init__(self):
        super().__init__()
        self.lines: list[str] = []
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


def org_salt(conexao: Conexao) -> bytes:
    """Sal do hash de LGPD por organização: cruza conexões do mesmo cliente, nunca entre clientes."""
    return hashlib.sha256(f"{settings().pii_salt}|{conexao.organizacao_id}".encode()).digest()


def check_organization(conexao: Conexao) -> None:
    org = conexao.organizacao
    if org.status in ("suspensa", "cancelada"):
        raise ConnectorError(f"Organização {org.status}: fale com a DED AI.")
    if org.status == "teste" and org.teste_ate and org.teste_ate < now().date():
        raise ConnectorError("O período de teste da organização terminou.")


def run_execution(session: Session, execucao: Execucao) -> Execucao:
    handler = JobLog()
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    conn: Conexao = execucao.conexao
    execucao.status, execucao.iniciada_em, execucao.worker = "executando", now(), settings().worker_id
    session.commit()

    stats: dict = {}
    source = None
    try:
        check_organization(conn)
        source = build_source(session, conn.fonte)
        destination = build_destination(session, conn.destino)
        selected = [s for s in (conn.streams or []) if s.get("selected", True)]
        if not selected:
            raise ConnectorError("A conexão não tem streams selecionados.")
        dt = now().date().isoformat()
        salt = org_salt(conn)
        log.info(
            "conexão %s: %s → %s, %d streams", conn.nome, conn.fonte.conector, conn.destino.conector, len(selected)
        )

        for s in selected:
            spec = StreamSpec(
                name=s["name"],
                sync_mode=s.get("sync_mode", "full_refresh"),
                cursor=s.get("cursor"),
                primary_key=list(s.get("primary_key") or []),
            )
            row = session.get(EstadoStream, (conn.id, spec.name))
            state = dict(row.estado) if row and spec.sync_mode == "incremental" else {}
            log.info("[%s] lendo (%s)%s", spec.name, spec.sync_mode, f", a partir de {state}" if state else "")

            writer = None
            detected: dict[str, str] = {}
            applied: dict[str, str] = {}
            new_state = None
            rows_read = 0
            frescor = Frescor(spec.cursor)
            try:
                for batch in source.read(spec, state):
                    if batch.state is not None:
                        new_state = batch.state
                    table = batch.table
                    if table.num_columns == 0 or table.num_rows == 0:
                        continue
                    rows_read += table.num_rows
                    frescor.observar(table)  # antes da LGPD: a coluna de data pode sair na política
                    if not detected:
                        detected = pii.detect(table)
                        if detected:
                            log.info(
                                "[%s] dados pessoais: %s",
                                spec.name,
                                ", ".join(f"{k} ({v})" for k, v in detected.items()),
                            )
                    table, applied_now = pii.apply(
                        table, detected, conn.politica_pii, conn.excecoes_pii or {}, salt, spec.name
                    )
                    applied.update(applied_now)
                    if writer is None:
                        ctx = WriteContext(
                            client_id=str(conn.organizacao_id),
                            client_slug=slug(conn.organizacao.nome),
                            connection_id=str(conn.id),
                            connection_slug=slug(conn.nome),
                            stream=spec.name,
                            sync_mode=spec.sync_mode,
                            primary_key=spec.primary_key,
                            run_id=str(execucao.id)[:8],
                            dt=dt,
                            source_connector=conn.fonte.conector,
                            pii_columns={k: v for k, v in detected.items() if applied.get(k) != "drop"},
                            pii_policy=applied,
                        )
                        writer = destination.open_stream(ctx, table.schema)
                    writer.ctx.pii_policy = applied
                    writer.write(table)
                if writer is not None:
                    writer.ctx.frescor = frescor.resultado()
                result = writer.close() if writer else None
            except Exception:
                if writer is not None:
                    try:
                        writer.abort()
                    except Exception:  # noqa: BLE001
                        log.warning("[%s] não consegui desfazer a escrita parcial", spec.name)
                raise

            if new_state is not None and spec.sync_mode == "incremental":
                if row is None:
                    session.add(EstadoStream(conexao_id=conn.id, stream=spec.name, estado=new_state))
                else:
                    row.estado = new_state
            stats[spec.name] = {
                "linhas": result.rows if result else 0,
                "bytes": result.bytes if result else 0,
                "local": result.location if result else "",
                "pii": {k: {"tipo": detected[k], "politica": v} for k, v in applied.items()},
                "estado": new_state,
                "linhas_lidas": rows_read,
                "frescor": frescor.resultado(),
            }
            execucao.estatisticas = dict(stats)
            execucao.linhas = sum(v["linhas"] for v in stats.values())
            execucao.bytes = sum(v["bytes"] for v in stats.values())
            session.commit()
            log.info(
                "[%s] %d linhas gravadas%s",
                spec.name,
                stats[spec.name]["linhas"],
                f" em {result.location}" if result and result.location else "",
            )

        execucao.status = "ok"
    except Exception as exc:  # noqa: BLE001 - a execução registra qualquer falha
        session.rollback()
        execucao.status = "falhou"
        execucao.erro = str(exc) if isinstance(exc, ConnectorError) else f"{type(exc).__name__}: {exc}"
        log.error("falhou: %s", execucao.erro)
        if not isinstance(exc, ConnectorError):
            log.error(traceback.format_exc(limit=5))
    finally:
        if source is not None:
            source.close()
        execucao.finalizada_em = now()
        execucao.estatisticas = stats
        execucao.log = "\n".join(handler.lines)[-200_000:]
        log.removeHandler(handler)
        session.commit()
    return execucao
