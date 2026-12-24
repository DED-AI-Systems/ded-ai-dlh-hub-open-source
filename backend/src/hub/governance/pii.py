"""LGPD: detecta colunas com dados pessoais e aplica a política da conexão.

Detecção (pelo nome da coluna e por amostra dos valores):
    cpf, email, telefone, nome, endereco, cep, nascimento, rg, documento

Políticas:
    keep  mantém o valor (base legal registrada pela DED AI com o cliente)
    mask  mascara mantendo parte reconhecível: ***.456.789-**, jo***@empresa.com.br
    hash  SHA-256 com sal da conexão: permite cruzar tabelas sem expor o dado (padrão)
    drop  remove a coluna

O resultado vai para o manifesto (contrato), para o Glue e para as estatísticas da execução.
"""

from __future__ import annotations

import hashlib
import hmac
import re

import pyarrow as pa
import pyarrow.compute as pc

POLICIES = ("keep", "mask", "hash", "drop")

NAME_RULES: list[tuple[str, re.Pattern]] = [
    ("cpf", re.compile(r"(^|_)(cpf|nr_cpf|num_cpf|cpf_cnpj)($|_)")),
    ("email", re.compile(r"(e_?mail|correio_eletronico)")),
    ("telefone", re.compile(r"(telefone|celular|fone|phone|whats|mobile|^ddd_|_ddd$|fax)")),
    ("nascimento", re.compile(r"(nascimento|birth|dt_nasc|data_nasc)")),
    ("rg", re.compile(r"(^|_)(rg|identidade|cnh|passaporte|pis|nis|titulo_eleitor)($|_)")),
    ("endereco", re.compile(r"(endereco|logradouro|address|rua|complemento|bairro)")),
    ("cep", re.compile(r"(^|_)(cep|zip|postal)($|_)")),
    (
        "nome",
        re.compile(
            r"(^|_)(nome|name|first_?name|last_?name|nome_completo|devedor|socio|cliente_nome|"
            r"responsavel|contato|cliente|titular|pessoa|paciente|aluno|funcionario|colaborador)($|_)"
        ),
    ),
]

VALUE_RULES: list[tuple[str, re.Pattern]] = [
    ("cpf", re.compile(r"^(\d{3}\.?\d{3}\.?\d{3}-?\d{2}|X{3}\d{3}\.?\d{3}X{2}|\*{3}\d{6}\*{2})$")),
    ("email", re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)),
    ("telefone", re.compile(r"^(\+?55)?\s?\(?\d{2}\)?\s?9?\d{4}-?\d{4}$")),
]


def _norm(name: str) -> str:
    import unicodedata

    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def detect(table: pa.Table, sample_rows: int = 500) -> dict[str, str]:
    """{coluna: tipo de dado pessoal}"""
    found: dict[str, str] = {}
    sample = table.slice(0, sample_rows)
    for name in table.column_names:
        kind = None
        col_type = sample[name].type
        # Os valores mandam (uma coluna "contato" com e-mails é e-mail); o nome é o plano B.
        if pa.types.is_string(col_type) or pa.types.is_large_string(col_type):
            values = [v for v in sample[name].to_pylist() if v]
            if values:
                for k, rx in VALUE_RULES:
                    hits = sum(1 for v in values if rx.match(str(v).strip()))
                    if hits / len(values) >= 0.6:
                        kind = k
                        break
        if kind is None:
            norm = _norm(name)
            kind = next((k for k, rx in NAME_RULES if rx.search(norm)), None)
            # "cliente" numérico é código, não nome.
            if kind == "nome" and not (pa.types.is_string(col_type) or pa.types.is_large_string(col_type)):
                kind = None
        if kind:
            found[name] = kind
    return found


def _mask_value(value: str | None, kind: str) -> str | None:
    if value is None:
        return None
    v = str(value)
    if kind == "email" and "@" in v:
        user, _, domain = v.partition("@")
        return f"{user[:2]}***@{domain}"
    if kind == "cpf":
        digits = re.sub(r"\D", "", v)
        if len(digits) == 11:
            return f"***.{digits[3:6]}.{digits[6:9]}-**"
        return v  # já mascarado pela fonte
    if kind == "telefone":
        digits = re.sub(r"\D", "", v)
        return f"(**) *****-{digits[-4:]}" if len(digits) >= 4 else "****"
    if kind == "nome":
        parts = v.split()
        return " ".join([parts[0]] + [p[0] + "." for p in parts[1:]]) if parts else v
    if len(v) <= 4:
        return "****"
    return v[:2] + "*" * (len(v) - 4) + v[-2:]


def apply(
    table: pa.Table, detected: dict[str, str], policy: str, overrides: dict[str, str], salt: bytes, stream: str
) -> tuple[pa.Table, dict[str, str]]:
    """Aplica a política e devolve (tabela, {coluna: política aplicada})."""
    applied: dict[str, str] = {}
    for name, kind in detected.items():
        if name not in table.column_names:
            continue
        rule = overrides.get(f"{stream}.{name}") or overrides.get(name) or policy
        if rule not in POLICIES:
            rule = "hash"
        applied[name] = rule
        if rule == "keep":
            continue
        idx = table.column_names.index(name)
        if rule == "drop":
            table = table.remove_column(idx)
            continue
        values = pc.cast(table[name], pa.string()).to_pylist()
        if rule == "mask":
            new = [_mask_value(v, kind) for v in values]
        else:
            new = [
                None if v is None else hmac.new(salt, str(v).strip().lower().encode(), hashlib.sha256).hexdigest()
                for v in values
            ]
        table = table.set_column(idx, name, pa.array(new, pa.string()))
    return table, applied
