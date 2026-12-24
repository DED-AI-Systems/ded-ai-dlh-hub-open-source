"""Push dos alertas do app mobile.

O banco cria as notificações (gatilho em execucoes: falhou / voltou a funcionar). Aqui o worker
manda o push para os aparelhos de cada pessoa pelo Expo Push (Firebase no Android, Apple no
iPhone) e registra o resultado. Aviso já lido no app ou com mais de 12 horas não é mandado.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import timedelta

import httpx
from sqlalchemy import delete, select, update

from hub.config import settings
from hub.db import session_scope
from hub.models import Aparelho, Notificacao
from hub.timeutil import now

log = logging.getLogger("hub.alertas")
EXPIRA = timedelta(hours=12)
LOTE_EXPO = 100  # limite de mensagens por chamada do Expo Push


def _enviar(mensagens: list[dict]) -> list[dict]:
    """Manda para o Expo e devolve um ticket por mensagem (mesma ordem)."""
    cfg = settings()
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if cfg.expo_access_token:
        headers["Authorization"] = f"Bearer {cfg.expo_access_token}"
    tickets: list[dict] = []
    with httpx.Client(timeout=30) as client:
        for i in range(0, len(mensagens), LOTE_EXPO):
            parte = mensagens[i : i + LOTE_EXPO]
            try:
                resp = client.post(cfg.expo_push_url, json=parte, headers=headers)
                resp.raise_for_status()
                tickets += resp.json().get("data", [])
            except (httpx.HTTPError, ValueError) as exc:
                tickets += [{"status": "error", "message": f"Expo indisponível: {exc}"}] * len(parte)
    return tickets


def entregar_alertas(limite: int = 300) -> int:
    """Uma rodada: manda os pushes pendentes. Devolve quantas notificações foram tratadas."""
    with session_scope() as s:
        agora = now()
        s.execute(
            update(Notificacao)
            .where(Notificacao.push == "pendente", Notificacao.lida_em.is_not(None))
            .values(push="expirado", push_em=agora, push_erro="lida antes do envio")
        )
        s.execute(
            update(Notificacao)
            .where(Notificacao.push == "pendente", Notificacao.criada_em < agora - EXPIRA)
            .values(push="expirado", push_em=agora)
        )
        pendentes = s.scalars(
            select(Notificacao)
            .where(Notificacao.push == "pendente")
            .order_by(Notificacao.criada_em)
            .with_for_update(skip_locked=True)
            .limit(limite)
        ).all()
        if not pendentes:
            return 0

        usuarios = {n.user_id for n in pendentes}
        tokens: dict = defaultdict(list)
        for a in s.scalars(select(Aparelho).where(Aparelho.user_id.in_(usuarios))):
            tokens[a.user_id].append(a.token)

        mensagens, destino = [], []  # destino[i] = (notificação, token) da mensagem i
        for n in pendentes:
            if not tokens[n.user_id]:
                n.push, n.push_em = "sem_aparelho", agora
                continue
            for token in tokens[n.user_id]:
                mensagens.append(
                    {
                        "to": token,
                        "title": n.titulo,
                        "body": n.corpo,
                        "sound": "default",
                        "priority": "high",
                        "channelId": "alertas",
                        "data": {
                            "notificacao_id": n.id,
                            "conexao_id": str(n.conexao_id) if n.conexao_id else None,
                            "organizacao_id": str(n.organizacao_id) if n.organizacao_id else None,
                            "tipo": n.tipo,
                        },
                    }
                )
                destino.append((n, token))

        resultado: dict[int, list[str]] = defaultdict(list)  # notificação → erros
        entregues: dict[int, int] = defaultdict(int)
        invalidos: set[str] = set()
        for (n, token), ticket in zip(destino, _enviar(mensagens) if mensagens else [], strict=False):
            if ticket.get("status") == "ok":
                entregues[n.id] += 1
                continue
            if (ticket.get("details") or {}).get("error") == "DeviceNotRegistered":
                invalidos.add(token)
            resultado[n.id].append(ticket.get("message", "erro"))

        for n, _ in destino:
            if n.push != "pendente":
                continue
            n.push_em = agora
            if entregues[n.id]:
                n.push = "enviado"
            else:
                n.push, n.push_erro = "falhou", "; ".join(resultado[n.id])[:500]
        if invalidos:
            s.execute(delete(Aparelho).where(Aparelho.token.in_(invalidos)))
            log.info("%d aparelho(s) removido(s): o app foi desinstalado ou o push desativado", len(invalidos))
        log.info("alertas: %d notificação(ões), %d mensagem(ns) de push", len(pendentes), len(mensagens))
        return len(pendentes)


def limpar_antigas(dias: int = 90) -> None:
    with session_scope() as s:
        s.execute(delete(Notificacao).where(Notificacao.criada_em < now() - timedelta(days=dias)))
