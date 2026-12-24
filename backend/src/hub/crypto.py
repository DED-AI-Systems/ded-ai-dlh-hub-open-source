"""Credenciais: ficam no Supabase Vault (cifradas). O painel grava pela RPC salvar_fonte /
salvar_destino / enviar_credenciais e nunca lê de volta; só o worker decifra, na hora de usar."""

from __future__ import annotations

import json

from sqlalchemy import text
from sqlalchemy.orm import Session

MASK = "********"


def read_secret(session: Session, secret_id) -> dict:
    if not secret_id:
        return {}
    # A função abre o Vault para o worker e para a role hub_pipeline (jobs de ingest/refine),
    # sem dar a eles acesso direto às tabelas do Vault.
    value = session.execute(text('select "HubDedAI".ler_segredo(:id)'), {"id": str(secret_id)}).scalar()
    return json.loads(value) if value else {}
