"""Configuração do worker por variáveis de ambiente (na AWS vêm do SSM)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    # Postgres do Supabase (Project Settings → Database → Connection string, pooler).
    database_url: str = "postgresql+psycopg://postgres@localhost:5432/postgres"
    # API do Supabase, para convidar usuários (Auth admin). A service role key fica só no worker.
    supabase_url: str = ""
    supabase_service_key: str = ""
    # Endereço do painel (links de convite e de credenciais).
    site_url: str = "https://hub.dedai.com.br"
    # Sal do hash de dados pessoais (LGPD). Trocar muda todos os hashes: defina uma vez.
    pii_salt: str = "ded-ai-hub"
    anthropic_api_key: str = ""
    ai_model: str = "claude-sonnet-5-5"
    worker_poll_seconds: int = 5
    worker_id: str = "worker-local"
    timezone: str = "America/Sao_Paulo"
    # Push dos alertas do app mobile (Expo Push). O token de acesso é opcional (Expo → Access tokens).
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"
    expo_access_token: str = ""
    # Instalação própria sem servidor de e-mail: o convite vira um link para o admin copiar.
    convite_por_link: bool = False
    # Downloads dos dados pelo painel: bucket S3 (link assinado) ou pasta servida em /baixar/ (instalação própria).
    downloads_bucket: str = ""
    downloads_dir: str = ""
    aws_region: str = "us-east-1"

    @classmethod
    def from_env(cls) -> Settings:
        e = os.environ.get
        return cls(
            database_url=e("HUB_DATABASE_URL", cls.database_url),
            supabase_url=e("SUPABASE_URL", "").rstrip("/"),
            supabase_service_key=e("SUPABASE_SERVICE_ROLE_KEY", ""),
            site_url=e("HUB_SITE_URL", cls.site_url).rstrip("/"),
            pii_salt=e("HUB_PII_SALT", cls.pii_salt),
            anthropic_api_key=e("ANTHROPIC_API_KEY", ""),
            ai_model=e("HUB_AI_MODEL", cls.ai_model),
            worker_poll_seconds=int(e("HUB_WORKER_POLL_SECONDS", "5")),
            worker_id=e("HUB_WORKER_ID", e("HOSTNAME", "worker-local")),
            timezone=e("HUB_TIMEZONE", cls.timezone),
            expo_push_url=e("HUB_EXPO_PUSH_URL", cls.expo_push_url),
            expo_access_token=e("EXPO_ACCESS_TOKEN", ""),
            convite_por_link=e("HUB_CONVITE_POR_LINK", "").lower() in ("1", "true", "sim"),
            downloads_bucket=e("HUB_DOWNLOADS_BUCKET", ""),
            downloads_dir=e("HUB_DOWNLOADS_DIR", ""),
            aws_region=e("AWS_REGION", e("AWS_DEFAULT_REGION", "us-east-1")),
        )


@lru_cache
def settings() -> Settings:
    return Settings.from_env()
