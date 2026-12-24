"""Construtor de conectores com IA.

O admin descreve a API (cola a documentação, um exemplo de chamada ou o link da docs) e a
IA escreve o YAML do conector declarativo. O Hub valida o YAML, testa com as credenciais
de teste (se informadas) e devolve a amostra dos dados. A equipe revisa e salva: o
conector aparece no catálogo e no formulário dos clientes.
"""

from __future__ import annotations

import re
from importlib import resources

import yaml

from hub.config import settings
from hub.connectors.base import ConnectorError
from hub.connectors.sources.rest import DeclarativeRestSource, parse_definition
from hub.connectors.sources.rest import __doc__ as REST_DOC

SYSTEM = """Você escreve conectores de API REST para o DED AI Hub, em YAML, no formato abaixo.
Responda só com o YAML, sem explicações, dentro de um bloco ```yaml.

Regras:
- "fields" são as credenciais/parâmetros que o cliente da DED AI vai informar num formulário:
  labels curtos em português, type password e secret: true para senhas, tokens e chaves,
  "help" dizendo onde o cliente encontra o valor.
- Use {{ config.<campo> }} para referenciar os campos.
- Um stream por recurso útil (clientes, pedidos, produtos...), com records_path, primary_key e
  a paginação correta da API. Se a API filtra por data de alteração, preencha incremental.
- Nunca invente endpoints: use só o que estiver na documentação. Se faltar informação,
  escreva um comentário "# CONFERIR:" na linha.
- name dos streams em snake_case, sem acentos.

Formato (documentação do conector declarativo):
"""


def _examples() -> str:
    folder = resources.files("hub.connectors") / "templates"
    parts = []
    for name in ("hubspot.yaml", "omie.yaml"):
        parts.append(f"# exemplo: {name}\n" + (folder / name).read_text(encoding="utf-8"))
    return "\n\n".join(parts)


def extract_yaml(text: str) -> str:
    match = re.search(r"```(?:yaml|yml)?\s*\n(.*?)```", text, re.DOTALL)
    return (match.group(1) if match else text).strip()


def generate(title: str, documentation: str, notes: str = "") -> str:
    cfg = settings()
    if not cfg.anthropic_api_key:
        raise ConnectorError("Configure ANTHROPIC_API_KEY para usar o construtor com IA.")
    from anthropic import Anthropic

    client = Anthropic(api_key=cfg.anthropic_api_key)
    prompt = (
        f"Conector: {title}\n\nObservações da equipe: {notes or '-'}\n\nDocumentação da API:\n{documentation[:150_000]}"
    )
    message = client.messages.create(
        model=cfg.ai_model,
        max_tokens=8000,
        system=SYSTEM + REST_DOC + "\n\nExemplos reais:\n" + _examples(),
        messages=[{"role": "user", "content": prompt}],
    )
    text = "".join(block.text for block in message.content if getattr(block, "type", "") == "text")
    return extract_yaml(text)


def validate(definition: str, test_config: dict | None = None, key: str = "rascunho") -> dict:
    """Valida o YAML; com credenciais de teste, roda check e discover e devolve uma amostra."""
    try:
        data = parse_definition(definition)
    except (ConnectorError, yaml.YAMLError) as exc:
        return {"valid": False, "error": str(exc)}
    cls = DeclarativeRestSource.from_definition(key, data)
    result: dict = {
        "valid": True,
        "title": cls.title,
        "fields": [f.as_dict() for f in cls.get_fields()],
        "streams": [s["name"] for s in data["streams"]],
    }
    if test_config is None:
        return result
    try:
        source = cls(test_config)
        source.check()
        streams = source.discover()
        result["tested"] = True
        result["discovered"] = [s.as_dict() for s in streams]
        first = data["streams"][0]
        sample = next(iter(source.pages(first, {}, max_pages=1)), [])
        result["sample"] = sample[:5]
    except ConnectorError as exc:
        result["tested"] = False
        result["test_error"] = str(exc)
    return result
