"""APIs REST descritas em YAML (conector declarativo).

Um YAML descreve autenticação, endpoints (streams), onde estão os registros na resposta,
paginação e incremental. Os conectores SaaS (HubSpot, Pipedrive, Omie...) são YAMLs em
connectors/templates/, e o construtor com IA gera YAMLs no mesmo formato.

    title: HubSpot
    base_url: https://api.hubapi.com
    fields:                                   # o que o cliente informa
      - {name: token, label: Token do app privado, type: password, secret: true}
    auth: {type: bearer, token: "{{ config.token }}"}
    # auth: {type: basic, username: "{{ config.usuario }}", password: "{{ config.senha }}"}
    # auth: {type: api_key, in: header, name: X-API-Key, value: "{{ config.chave }}"}
    # auth: {type: none}
    headers: {Accept: application/json}
    check_stream: contacts
    streams:
      - name: contacts
        path: /crm/v3/objects/contacts
        method: GET                           # ou POST com body
        params: {limit: 100}
        body: {}
        records_path: results                 # caminho com pontos; vazio = a resposta é a lista
        primary_key: [id]
        pagination:
          type: cursor                        # none page offset cursor next_url
          cursor_path: paging.next.after      # cursor: valor na resposta
          param: after                        # cursor/page/offset: parâmetro enviado
          in: query                           # query ou body
          page_size_param: limit
          page_size: 100
          start: 1                            # page: primeira página
          total_pages_path: total_de_paginas  # page: para quando chegar ao total
          next_url_path: links.next           # next_url
        incremental:
          cursor_field: updatedAt             # campo do registro
          param: updatedAfter                 # filtro enviado à API
          in: query
          start: "2020-01-01T00:00:00Z"
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

import httpx
import yaml

from hub.connectors.base import (
    Column,
    ConnectorError,
    Field,
    ReadBatch,
    SourceConnector,
    StreamInfo,
    StreamSpec,
    arrow_type_name,
    field_values,
    records_to_table,
)

TEMPLATE = re.compile(r"\{\{\s*([a-zA-Z_]+)\.([a-zA-Z0-9_]+)\s*\}\}")
MAX_PAGES = 100_000
BATCH_RECORDS = 5_000


def dig(data: Any, path: str | None) -> Any:
    if not path:
        return data
    for part in path.split("."):
        if isinstance(data, dict):
            data = data.get(part)
        elif isinstance(data, list) and part.isdigit():
            data = data[int(part)] if int(part) < len(data) else None
        else:
            return None
    return data


def set_path(data: Any, path: str, value: Any) -> None:
    """Grava num caminho com pontos, ex.: "param.0.pagina" (corpo do POST do Omie)."""
    parts = path.split(".")
    for part in parts[:-1]:
        data = data[int(part)] if isinstance(data, list) else data.setdefault(part, {})
    last = parts[-1]
    if isinstance(data, list):
        data[int(last)] = value
    else:
        data[last] = value


def render(value: Any, ctx: dict) -> Any:
    if isinstance(value, str):
        whole = TEMPLATE.fullmatch(value.strip())
        if whole:  # "{{ config.page_size }}" mantém o tipo original
            return ctx.get(whole.group(1), {}).get(whole.group(2))
        return TEMPLATE.sub(lambda m: str(ctx.get(m.group(1), {}).get(m.group(2), "")), value)
    if isinstance(value, dict):
        return {k: render(v, ctx) for k, v in value.items()}
    if isinstance(value, list):
        return [render(v, ctx) for v in value]
    return value


def parse_definition(text: str | dict) -> dict:
    data = yaml.safe_load(text) if isinstance(text, str) else text
    if not isinstance(data, dict):
        raise ConnectorError("Definição inválida: o YAML precisa ser um objeto")
    for key in ("base_url", "streams"):
        if key not in data:
            raise ConnectorError(f"Definição inválida: falta '{key}'")
    if not isinstance(data["streams"], list) or not data["streams"]:
        raise ConnectorError("Definição inválida: 'streams' precisa ter ao menos um endpoint")
    names = [s.get("name") for s in data["streams"]]
    if any(not n for n in names) or len(set(names)) != len(names):
        raise ConnectorError("Definição inválida: cada stream precisa de um 'name' único")
    return data


def definition_fields(data: dict) -> list[Field]:
    out = []
    for f in data.get("fields", []):
        out.append(
            Field(
                name=f["name"],
                label=f.get("label", f["name"]),
                type=f.get("type", "text"),
                required=f.get("required", True),
                secret=f.get("secret", f.get("type") == "password"),
                default=f.get("default"),
                help=f.get("help", ""),
                placeholder=f.get("placeholder", ""),
                options=f.get("options", []),
                advanced=f.get("advanced", False),
            )
        )
    return out


class DeclarativeRestSource(SourceConnector):
    """Base dos conectores REST. Cada YAML vira uma subclasse (ver registry)."""

    key = "rest"
    title = "API REST"
    category = "api"
    definition: dict = {}

    @classmethod
    def from_definition(cls, key: str, data: dict, category: str = "api") -> type[DeclarativeRestSource]:
        data = parse_definition(data)
        return type(
            f"Rest_{re.sub(r'[^A-Za-z0-9]', '_', key)}",
            (cls,),
            {
                "key": key,
                "title": data.get("title", key),
                "category": data.get("category", category),
                "description": data.get("description", ""),
                "definition": data,
                "fields": definition_fields(data),
            },
        )

    def __init__(self, config: dict):
        self.config = field_values(self.get_fields(), config)
        self.ctx = {"config": self.config}

    # ------------------------------------------------------------------ HTTP
    def client(self) -> httpx.Client:
        d = self.definition
        auth = render(d.get("auth") or {"type": "none"}, self.ctx)
        headers = {"User-Agent": "DED-AI-Hub/0.1 (+https://hub.dedai.com.br)", "Accept": "application/json"}
        headers.update({k: str(v) for k, v in render(d.get("headers") or {}, self.ctx).items()})
        params: dict = {}
        basic = None
        kind = auth.get("type", "none")
        if kind == "bearer":
            headers["Authorization"] = f"Bearer {auth.get('token', '')}"
        elif kind == "basic":
            basic = (str(auth.get("username", "")), str(auth.get("password", "")))
        elif kind == "api_key":
            if auth.get("in", "header") == "query":
                params[auth["name"]] = auth.get("value", "")
            else:
                headers[auth["name"]] = str(auth.get("value", ""))
        return httpx.Client(
            base_url=str(render(d["base_url"], self.ctx)).rstrip("/"),
            headers=headers,
            params=params,
            auth=basic,
            timeout=httpx.Timeout(60, connect=15),
            follow_redirects=True,
        )

    def _request(self, client: httpx.Client, stream: dict, params: dict, body: Any) -> Any:
        method = stream.get("method", "GET").upper()
        path = render(stream.get("path", ""), self.ctx)
        for attempt in range(5):
            try:
                if method == "GET":
                    resp = client.get(path, params=params)
                else:
                    resp = client.request(method, path, params=params, json=body)
            except httpx.TransportError as exc:
                if attempt == 4:
                    raise ConnectorError(f"A API não respondeu: {exc}") from exc
                time.sleep(2**attempt)
                continue
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == 4:
                    break
                wait = float(resp.headers.get("retry-after", 2**attempt))
                time.sleep(min(wait, 60))
                continue
            if resp.status_code in (401, 403):
                raise ConnectorError("A API recusou o acesso (401/403): confira as credenciais e as permissões.")
            if resp.status_code >= 400:
                raise ConnectorError(f"A API respondeu {resp.status_code}: {resp.text[:300]}")
            try:
                return resp.json()
            except ValueError as exc:
                raise ConnectorError("A API não respondeu JSON.") from exc
        raise ConnectorError(f"A API continuou falhando ({resp.status_code}) depois de 5 tentativas.")

    def _stream_def(self, name: str) -> dict:
        for s in self.definition["streams"]:
            if s["name"] == name:
                return s
        raise ConnectorError(f"Stream desconhecido: {name}")

    def pages(self, stream: dict, state: dict, max_pages: int = MAX_PAGES) -> Iterator[list[dict]]:
        ctx = {**self.ctx, "state": state or {}}
        params = render(stream.get("params") or {}, ctx)
        body = render(stream.get("body"), ctx) if stream.get("body") is not None else None
        pag = stream.get("pagination") or {"type": "none"}
        kind = pag.get("type", "none")
        target_in = pag.get("in", "query")

        def put(key: str, value: Any) -> None:
            if target_in == "body" and isinstance(body, (dict, list)):
                set_path(body, key, value)
            else:
                params[key] = value

        inc = stream.get("incremental")
        if inc and inc.get("param"):
            since = (state or {}).get("cursor") or render(inc.get("start"), ctx)
            if since:
                if inc.get("in", "query") == "body" and isinstance(body, (dict, list)):
                    set_path(body, inc["param"], since)
                else:
                    params[inc["param"]] = since
        if pag.get("page_size_param"):
            put(pag["page_size_param"], pag.get("page_size", 100))

        page = int(pag.get("start", 1))
        offset = 0
        next_url = None
        with self.client() as client:
            for _ in range(max_pages):
                if kind == "page":
                    put(pag.get("param", "page"), page)
                elif kind == "offset":
                    put(pag.get("param", "offset"), offset)
                if next_url:
                    data = self._request(client, {**stream, "path": next_url}, {}, body)
                else:
                    data = self._request(client, stream, params, body)
                records = dig(data, stream.get("records_path"))
                if records is None:
                    records = []
                if isinstance(records, dict):
                    records = [records]
                yield records
                if kind == "none" or not records:
                    return
                if kind == "page":
                    total = dig(data, pag.get("total_pages_path")) if pag.get("total_pages_path") else None
                    if total is not None and page >= int(total):
                        return
                    if total is None and pag.get("page_size") and len(records) < int(pag["page_size"]):
                        return
                    page += 1
                elif kind == "offset":
                    offset += len(records)
                    if pag.get("page_size") and len(records) < int(pag["page_size"]):
                        return
                elif kind == "cursor":
                    cursor = dig(data, pag.get("cursor_path"))
                    if not cursor:
                        return
                    put(pag.get("param", "cursor"), cursor)
                elif kind == "next_url":
                    next_url = dig(data, pag.get("next_url_path"))
                    if not next_url:
                        return

    # ------------------------------------------------------------------ contrato
    def check(self) -> None:
        name = self.definition.get("check_stream") or self.definition["streams"][0]["name"]
        next(iter(self.pages(self._stream_def(name), {}, max_pages=1)), None)

    def discover(self) -> list[StreamInfo]:
        streams = []
        for s in self.definition["streams"]:
            columns: list[Column] = []
            try:
                sample = next(iter(self.pages(s, {}, max_pages=1)), [])
                table = records_to_table(sample[:200]) if sample else None
                if table is not None:
                    columns = [Column(f.name, arrow_type_name(f.type)) for f in table.schema]
            except ConnectorError:
                if s is self.definition["streams"][0]:
                    raise
            inc = s.get("incremental") or {}
            streams.append(
                StreamInfo(
                    name=s["name"],
                    columns=columns,
                    primary_key=list(s.get("primary_key", [])),
                    cursor_candidates=[inc["cursor_field"]] if inc.get("cursor_field") else [],
                    supports_incremental=bool(inc.get("cursor_field")),
                    description=s.get("description", ""),
                )
            )
        return streams

    def read(self, stream: StreamSpec, state: dict) -> Iterator[ReadBatch]:
        s = self._stream_def(stream.name)
        inc = s.get("incremental") or {}
        incremental = stream.sync_mode == "incremental" and inc.get("cursor_field")
        cursor_field = stream.cursor or inc.get("cursor_field")
        last = (state or {}).get("cursor") if incremental else None
        buffer: list[dict] = []
        for records in self.pages(s, state if incremental else {}):
            for r in records:
                if incremental:
                    value = dig(r, cursor_field)
                    if last is not None and value is not None and str(value) <= str(last):
                        continue  # a API pode não filtrar: o Hub garante
                buffer.append(r)
            if len(buffer) >= BATCH_RECORDS:
                yield self._batch(buffer, cursor_field if incremental else None, last)
                if incremental:
                    last = self._max_cursor(buffer, cursor_field, last)
                buffer = []
        if buffer:
            yield self._batch(buffer, cursor_field if incremental else None, last)

    @staticmethod
    def _max_cursor(records: list[dict], field: str, last: Any) -> Any:
        values = [dig(r, field) for r in records if dig(r, field) is not None]
        values = [v.isoformat() if isinstance(v, (date, datetime)) else v for v in values]
        candidates = [str(v) for v in values] + ([str(last)] if last is not None else [])
        return max(candidates) if candidates else None

    def _batch(self, records: list[dict], cursor_field: str | None, last: Any) -> ReadBatch:
        state = None
        if cursor_field:
            newest = self._max_cursor(records, cursor_field, last)
            state = {"cursor": newest} if newest is not None else None
        return ReadBatch(records_to_table(records), state)


class SimpleRestSource(SourceConnector):
    """Um endpoint só, configurado pelo formulário (sem YAML): link + login."""

    key = "api_rest"
    title = "API REST (um endpoint)"
    category = "api"
    description = "Link de uma API que devolve JSON, com usuário e senha, token ou chave."
    fields = [
        Field("url", "Link da API", type="url", placeholder="https://api.empresa.com/v1/pedidos"),
        Field(
            "auth",
            "Autenticação",
            type="select",
            options=["nenhuma", "usuario_senha", "token", "chave"],
            default="nenhuma",
            required=False,
        ),
        Field("username", "Usuário", required=False),
        Field("password", "Senha", type="password", secret=True, required=False),
        Field("token", "Token ou chave", type="password", secret=True, required=False),
        Field("key_header", "Cabeçalho da chave", required=False, default="X-API-Key", advanced=True),
        Field(
            "records_path",
            "Onde estão os registros na resposta",
            required=False,
            advanced=True,
            help="Ex.: data.items. Vazio = a resposta já é a lista.",
        ),
        Field(
            "page_param", "Parâmetro de página", required=False, advanced=True, help="Ex.: page. Vazio = sem paginação."
        ),
        Field("stream_name", "Nome do stream", required=False, default="registros", advanced=True),
    ]

    def _delegate(self) -> DeclarativeRestSource:
        from urllib.parse import urlsplit

        c = self.config
        u = urlsplit(c["url"])
        auth = {
            "nenhuma": {"type": "none"},
            "usuario_senha": {
                "type": "basic",
                "username": c.get("username") or "",
                "password": c.get("password") or "",
            },
            "token": {"type": "bearer", "token": c.get("token") or ""},
            "chave": {
                "type": "api_key",
                "in": "header",
                "name": c.get("key_header") or "X-API-Key",
                "value": c.get("token") or "",
            },
        }[c.get("auth") or "nenhuma"]
        query = dict(httpx.QueryParams(u.query))
        stream = {
            "name": c.get("stream_name") or "registros",
            "path": u.path or "/",
            "params": query,
            "records_path": c.get("records_path") or "",
        }
        if c.get("page_param"):
            stream["pagination"] = {"type": "page", "param": c["page_param"], "start": 1}
        definition = {"title": "API", "base_url": f"{u.scheme}://{u.netloc}", "auth": auth, "streams": [stream]}
        cls = DeclarativeRestSource.from_definition("api_rest_runtime", definition)
        return cls({})

    def check(self) -> None:
        self._delegate().check()

    def discover(self) -> list[StreamInfo]:
        return self._delegate().discover()

    def read(self, stream: StreamSpec, state: dict) -> Iterator[ReadBatch]:
        return self._delegate().read(stream, state)
