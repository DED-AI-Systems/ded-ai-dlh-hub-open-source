"""Worker: publica o catálogo, agenda as conexões (cron), executa as sincronizações e as
tarefas do painel.

As filas são as tabelas execucoes e tarefas no Supabase (SELECT ... FOR UPDATE SKIP LOCKED):
vários workers podem rodar juntos sem pegar o mesmo item. Na nuvem da DED AI o worker roda
na AWS; na instalação do cliente, na AWS do cliente (os dados não saem de lá).
"""

from __future__ import annotations

import logging
import signal
import time
from datetime import datetime, timedelta

from croniter import croniter
from sqlalchemy import select

from hub.config import settings
from hub.connectors.registry import publish_catalog
from hub.db import session_scope
from hub.engine.alertas import entregar_alertas, limpar_antigas
from hub.engine.runner import run_execution
from hub.engine.tasks import run_task
from hub.models import Conexao, Execucao, Organizacao, Processo, Tarefa
from hub.timeutil import now, tz

log = logging.getLogger("hub.worker")
STALE_AFTER = timedelta(hours=6)


def next_run(agenda: str, after: datetime) -> datetime | None:
    if not agenda or not croniter.is_valid(agenda):
        return None
    return croniter(agenda, after.astimezone(tz())).get_next(datetime)


def schedule_due() -> int:
    created = 0
    with session_scope() as s:
        current = now()
        q = (
            select(Conexao)
            .join(Organizacao)
            .join(Processo, Processo.conexao_id == Conexao.id)
            # Conexões orquestradas pelo Airflow seguem a agenda lá (DAG gerada do banco).
            .where(
                Conexao.ativa.is_(True),
                Conexao.agenda != "",
                Organizacao.status.in_(("teste", "ativa")),
                Processo.orquestrador == "worker",
            )
        )
        for conn in s.scalars(q):
            if conn.proxima_execucao is None:
                conn.proxima_execucao = next_run(conn.agenda, current)
                continue
            if conn.proxima_execucao <= current:
                busy = s.scalar(
                    select(Execucao.id)
                    .where(Execucao.conexao_id == conn.id, Execucao.status.in_(("pendente", "executando")))
                    .limit(1)
                )
                if not busy:
                    s.add(Execucao(conexao_id=conn.id, organizacao_id=conn.organizacao_id, gatilho="agenda"))
                    created += 1
                conn.proxima_execucao = next_run(conn.agenda, current)
    return created


def _claim(model, status_field: str = "status"):
    with session_scope() as s:
        order = model.criada_em
        cond = [getattr(model, status_field) == "pendente"]
        if model is Execucao:
            cond.append(Execucao.orquestrador == "worker")  # as do Airflow são disparadas por ele
        item = s.scalars(select(model).where(*cond).order_by(order).with_for_update(skip_locked=True).limit(1)).first()
        if item is None:
            return None
        item.status = "executando"
        return item.id


def recover_stale() -> None:
    with session_scope() as s:
        limit = now() - STALE_AFTER
        q = select(Execucao).where(
            Execucao.status == "executando", Execucao.iniciada_em < limit, Execucao.orquestrador == "worker"
        )
        for e in s.scalars(q):
            e.status, e.erro, e.finalizada_em = "falhou", "worker interrompido (tempo esgotado)", now()


def process_once() -> bool:
    """Uma rodada: tarefas primeiro (o painel espera por elas), depois uma sincronização."""
    worked = False
    while (task_id := _claim(Tarefa)) is not None:
        with session_scope() as s:
            t = run_task(s, s.get(Tarefa, task_id))
            log.info("tarefa %s %s: %s", t.tipo, t.id, t.status)
        worked = True
    exec_id = _claim(Execucao)
    if exec_id is not None:
        with session_scope() as s:
            e = run_execution(s, s.get(Execucao, exec_id))
            log.info("execução %s: %s (%d linhas)", e.id, e.status, e.linhas)
        worked = True
    return worked


def loop(once: bool = False) -> None:
    stop = {"flag": False}

    def _stop(*_):
        stop["flag"] = True
        log.info("encerrando depois do item atual")

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    with session_scope() as s:
        log.info("catálogo publicado: %d conectores", publish_catalog(s))
    log.info("worker %s iniciado", settings().worker_id)
    last_recover = 0.0
    while not stop["flag"]:
        if time.monotonic() - last_recover > 600:
            recover_stale()
            limpar_antigas()
            last_recover = time.monotonic()
        created = schedule_due()
        if created:
            log.info("%d execuções agendadas", created)
        worked = process_once()
        try:
            entregar_alertas()
        except Exception:  # noqa: BLE001 - push nunca derruba o worker
            log.exception("falha ao mandar alertas")
        if once and not worked:
            break
        if not worked:
            time.sleep(settings().worker_poll_seconds)
