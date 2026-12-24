# syntax=docker/dockerfile:1
# DED AI Hub · imagens da instalação própria (Community ou com licença).
#   docker build --target web    -t ghcr.io/ded-ai-systems/ded-ai-hub-web .
#   docker build --target worker -t ghcr.io/ded-ai-systems/ded-ai-hub-worker .
ARG PYTHON_VERSION=3.14

# ---------------------------------------------------------------- painel (Vue)
FROM node:22-alpine AS painel
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
# "propria": sem página de vendas e sem captcha; endereço e chave vêm do /config.js na subida.
RUN VITE_EDICAO=propria npm run build

FROM nginx:1.29-alpine AS web
ARG VERSAO=dev
ENV HUB_VERSAO_IMAGEM=${VERSAO}
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --chmod=755 nginx/40-hub-config.sh /docker-entrypoint.d/40-hub-config.sh
COPY --from=painel /web/dist /usr/share/nginx/html
RUN chmod -R a+rX /usr/share/nginx/html
LABEL org.opencontainers.image.title="ded-ai-hub-web" \
      org.opencontainers.image.source="https://github.com/DED-AI-Systems/ded-ai-dlh-hub-open-source" \
      org.opencontainers.image.licenses="Elastic-2.0" \
      org.opencontainers.image.version="${VERSAO}"
EXPOSE 80

# ---------------------------------------------------------------- worker (Python)
FROM python:${PYTHON_VERSION}-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends gcc freetds-dev && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /src
COPY backend/pyproject.toml ./
COPY backend/src ./src
RUN pip install ".[bancos]"

FROM python:${PYTHON_VERSION}-slim AS worker
ARG VERSAO=dev
RUN apt-get update && apt-get install -y --no-install-recommends libsybdb5 && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/opt/venv/bin:$PATH \
    HUB_TIMEZONE=America/Sao_Paulo HUB_SQL_DIR=/opt/hub/supabase HUB_VERSAO_IMAGEM=${VERSAO}
COPY --from=build /opt/venv /opt/venv
COPY supabase /opt/hub/supabase
RUN chmod -R a+rX /opt/hub /opt/venv
LABEL org.opencontainers.image.title="ded-ai-hub-worker" \
      org.opencontainers.image.source="https://github.com/DED-AI-Systems/ded-ai-dlh-hub-open-source" \
      org.opencontainers.image.licenses="Elastic-2.0" \
      org.opencontainers.image.version="${VERSAO}"
RUN mkdir -p /dados && chown 1000 /dados
USER 1000
WORKDIR /tmp
CMD ["hub", "worker"]
