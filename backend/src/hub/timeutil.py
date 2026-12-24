"""Horários em America/Sao_Paulo (UTC-3), como no resto da DED AI."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from hub.config import settings


def tz() -> ZoneInfo:
    return ZoneInfo(settings().timezone)


def now() -> datetime:
    return datetime.now(tz())
