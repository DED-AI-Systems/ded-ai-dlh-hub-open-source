"""Tabelas do schema "HubDedAI" no Supabase (definidas em supabase/schema.sql).

O worker usa só estas; o painel (Vue) fala direto com o Supabase, com RLS por organização.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from hub.db import Base
from hub.timeutil import now

SCHEMA = "HubDedAI"
JSONType = JSON().with_variant(JSONB(), "postgresql")


def _fk(table: str) -> str:
    return f"{SCHEMA}.{table}.id"


class Plano(Base):
    __tablename__ = "planos"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[str] = mapped_column(String, primary_key=True)
    nome: Mapped[str] = mapped_column(String)
    preco_mensal: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    limite_conexoes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    limite_linhas_mes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    recursos: Mapped[dict] = mapped_column(JSONType, default=dict)


class Organizacao(Base):
    __tablename__ = "organizacoes"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(String)
    plano_id: Mapped[str] = mapped_column(ForeignKey(_fk("planos")), default="teste")
    status: Mapped[str] = mapped_column(String, default="teste")
    teste_ate: Mapped[date | None] = mapped_column(Date, nullable=True)
    recursos: Mapped[dict] = mapped_column(JSONType, default=dict)
    slug: Mapped[str | None] = mapped_column(String, nullable=True)
    plano: Mapped[Plano] = relationship()


class Membro(Base):
    __tablename__ = "membros"
    __table_args__ = {"schema": SCHEMA}
    organizacao_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(_fk("organizacoes")), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    papel: Mapped[str] = mapped_column(String, default="qa")
    nome: Mapped[str] = mapped_column(String, default="")
    email: Mapped[str] = mapped_column(String, default="")


class Conector(Base):
    __tablename__ = "conectores"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[str] = mapped_column(String, primary_key=True)
    tipo: Mapped[str] = mapped_column(String)
    titulo: Mapped[str] = mapped_column(String)
    categoria: Mapped[str] = mapped_column(String)
    descricao: Mapped[str] = mapped_column(Text, default="")
    campos: Mapped[list] = mapped_column(JSONType, default=list)
    personalizado: Mapped[bool] = mapped_column(Boolean, default=False)
    definicao: Mapped[str | None] = mapped_column(Text, nullable=True)
    criado_por_ia: Mapped[bool] = mapped_column(Boolean, default=False)
    versao: Mapped[int] = mapped_column(Integer, default=1)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class _ComSegredo:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(String)
    conector: Mapped[str] = mapped_column(String)
    config: Mapped[dict] = mapped_column(JSONType, default=dict)
    segredo_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    segredos_campos: Mapped[list] = mapped_column(ARRAY(Text).with_variant(JSON(), "sqlite"), default=list)
    ultimo_teste_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    ultimo_teste_msg: Mapped[str] = mapped_column(Text, default="")
    ultimo_teste_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Fonte(_ComSegredo, Base):
    __tablename__ = "fontes"
    __table_args__ = {"schema": SCHEMA}
    organizacao_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(_fk("organizacoes")))
    catalogo: Mapped[dict] = mapped_column(JSONType, default=dict)
    organizacao: Mapped[Organizacao] = relationship()


class Destino(_ComSegredo, Base):
    __tablename__ = "destinos"
    __table_args__ = {"schema": SCHEMA}
    organizacao_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(_fk("organizacoes")))
    organizacao: Mapped[Organizacao] = relationship()


class Conexao(Base):
    __tablename__ = "conexoes"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organizacao_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(_fk("organizacoes")))
    nome: Mapped[str] = mapped_column(String)
    fonte_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(_fk("fontes")))
    destino_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(_fk("destinos")))
    streams: Mapped[list] = mapped_column(JSONType, default=list)
    agenda: Mapped[str] = mapped_column(String, default="")
    proxima_execucao: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    politica_pii: Mapped[str] = mapped_column(String, default="hash")
    excecoes_pii: Mapped[dict] = mapped_column(JSONType, default=dict)
    ativa: Mapped[bool] = mapped_column(Boolean, default=True)
    slug: Mapped[str | None] = mapped_column(String, nullable=True)
    organizacao: Mapped[Organizacao] = relationship()
    fonte: Mapped[Fonte] = relationship()
    destino: Mapped[Destino] = relationship()


class Execucao(Base):
    __tablename__ = "execucoes"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conexao_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(_fk("conexoes")), nullable=True)
    organizacao_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(_fk("organizacoes")), nullable=True)
    processo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(_fk("processos")), nullable=True)
    orquestrador: Mapped[str] = mapped_column(String, default="worker")
    dag_run_id: Mapped[str | None] = mapped_column(String, nullable=True)
    custo_creditos: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    status: Mapped[str] = mapped_column(String, default="pendente")
    gatilho: Mapped[str] = mapped_column(String, default="manual")
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    iniciada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finalizada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    worker: Mapped[str] = mapped_column(String, default="")
    linhas: Mapped[int] = mapped_column(BigInteger, default=0)
    bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    estatisticas: Mapped[dict] = mapped_column(JSONType, default=dict)
    log: Mapped[str] = mapped_column(Text, default="")
    erro: Mapped[str] = mapped_column(Text, default="")
    conexao: Mapped[Conexao] = relationship()


class Processo(Base):
    """Uma DAG do Airflow (conexão do Hub ou fonte pública da DED AI). Ver schema_processos.sql."""

    __tablename__ = "processos"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dag_id: Mapped[str] = mapped_column(String, unique=True)
    tipo: Mapped[str] = mapped_column(String)
    organizacao_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(_fk("organizacoes")), nullable=True)
    conexao_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(_fk("conexoes")), nullable=True)
    nome: Mapped[str] = mapped_column(String)
    agenda: Mapped[str] = mapped_column(String, default="")
    pausado: Mapped[bool] = mapped_column(Boolean, default=False)
    etapas: Mapped[list] = mapped_column(ARRAY(Text).with_variant(JSON(), "sqlite"), default=list)
    orquestrador: Mapped[str] = mapped_column(String, default="airflow")


class EtapaExecucao(Base):
    __tablename__ = "execucao_etapas"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    execucao_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(_fk("execucoes")))
    etapa: Mapped[str] = mapped_column(String)
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String, default="pendente")
    linhas: Mapped[int] = mapped_column(BigInteger, default=0)
    bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    detalhe: Mapped[dict] = mapped_column(JSONType, default=dict)
    log: Mapped[str] = mapped_column(Text, default="")
    erro: Mapped[str] = mapped_column(Text, default="")


class EstadoStream(Base):
    __tablename__ = "estados_stream"
    __table_args__ = {"schema": SCHEMA}
    conexao_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(_fk("conexoes")), primary_key=True)
    stream: Mapped[str] = mapped_column(String, primary_key=True)
    estado: Mapped[dict] = mapped_column(JSONType, default=dict)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Tarefa(Base):
    __tablename__ = "tarefas"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organizacao_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(_fk("organizacoes")), nullable=True)
    tipo: Mapped[str] = mapped_column(String)
    alvo_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    entrada: Mapped[dict] = mapped_column(JSONType, default=dict)
    status: Mapped[str] = mapped_column(String, default="pendente")
    resultado: Mapped[dict] = mapped_column(JSONType, default=dict)
    erro: Mapped[str] = mapped_column(Text, default="")
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finalizada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Auditoria(Base):
    __tablename__ = "auditoria"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    organizacao_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    ator_email: Mapped[str] = mapped_column(String, default="")
    acao: Mapped[str] = mapped_column(String)
    alvo: Mapped[str] = mapped_column(String, default="")
    detalhe: Mapped[dict] = mapped_column(JSONType, default=dict)


class Aparelho(Base):
    __tablename__ = "aparelhos"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    token: Mapped[str] = mapped_column(String, unique=True)
    plataforma: Mapped[str] = mapped_column(String, default="android")


class Notificacao(Base):
    __tablename__ = "notificacoes"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    organizacao_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    conexao_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    tipo: Mapped[str] = mapped_column(String)
    titulo: Mapped[str] = mapped_column(String)
    corpo: Mapped[str] = mapped_column(Text, default="")
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    lida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    push: Mapped[str] = mapped_column(String, default="pendente")
    push_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    push_erro: Mapped[str] = mapped_column(Text, default="")
