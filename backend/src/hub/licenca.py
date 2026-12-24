"""Licença das instalações próprias do DED AI Hub (Community, Premium, Enterprise na máquina do cliente).

Sem chave: edição Community (grátis, 1 organização, sem Construtor com IA e sem papel Tech lead).
Com chave (HUB_LICENSE_KEY): o plano comprado da DED AI, conferido com a chave pública abaixo.

Formato da chave: HUBL1.<dados em base64url>.<assinatura Ed25519 em base64url>
Só a DED AI tem a chave privada (fora deste repositório). Contornar a licença é proibido pela ELv2.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from datetime import date

PREFIXO = "HUBL1"
# Chave pública de licenças da DED AI (Ed25519, 32 bytes em base64).
CHAVE_PUBLICA = "0CCx5Unfk5G0LDoENVCEnFh7nASfscFSKNotIlkvCV4="

PLANOS = {"community", "essencial", "profissional", "empresa"}
RECURSOS_DO_PLANO = {
    "community": {"construtor_ia": False, "papeis_avancados": False, "multi_org": False},
    "essencial": {"construtor_ia": False, "papeis_avancados": False, "multi_org": False},
    "profissional": {"construtor_ia": True, "papeis_avancados": True, "multi_org": False},
    "empresa": {"construtor_ia": True, "papeis_avancados": True, "multi_org": True},
}


class LicencaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class Licenca:
    cliente: str
    plano: str
    organizacoes: int = 1
    expira_em: str | None = None  # AAAA-MM-DD; None = não vence
    emitida_em: str = ""
    recursos: dict = field(default_factory=dict)

    def para_banco(self) -> dict:
        return {
            "cliente": self.cliente,
            "plano": self.plano,
            "organizacoes": self.organizacoes,
            "expira_em": self.expira_em,
            "emitida_em": self.emitida_em,
            "recursos": {**RECURSOS_DO_PLANO[self.plano], **self.recursos},
        }

    @property
    def vencida(self) -> bool:
        return bool(self.expira_em) and date.fromisoformat(self.expira_em) < date.today()


def _b64d(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def _b64e(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def verificar(chave: str, chave_publica: str = CHAVE_PUBLICA) -> Licenca:
    """Confere a assinatura e devolve a licença. Erro claro se a chave não vale."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    partes = chave.strip().split(".")
    if len(partes) != 3 or partes[0] != PREFIXO:
        raise LicencaInvalida("Chave de licença em formato inválido (esperado HUBL1.…).")
    try:
        dados, assinatura = _b64d(partes[1]), _b64d(partes[2])
        Ed25519PublicKey.from_public_bytes(base64.b64decode(chave_publica)).verify(assinatura, dados)
        info = json.loads(dados)
    except InvalidSignature as e:
        raise LicencaInvalida("Assinatura da licença não confere: a chave foi alterada ou não é da DED AI.") from e
    except (ValueError, TypeError) as e:
        raise LicencaInvalida(f"Chave de licença ilegível: {e}") from e
    if info.get("plano") not in PLANOS:
        raise LicencaInvalida(f"Plano desconhecido na licença: {info.get('plano')}")
    lic = Licenca(
        cliente=str(info.get("cliente", "")),
        plano=info["plano"],
        organizacoes=int(info.get("organizacoes", 1)),
        expira_em=info.get("expira_em"),
        emitida_em=str(info.get("emitida_em", "")),
        recursos=dict(info.get("recursos") or {}),
    )
    if lic.vencida:
        raise LicencaInvalida(f"A licença de {lic.cliente} venceu em {lic.expira_em}. Fale com a DED AI para renovar.")
    return lic


def emitir(
    chave_privada_pem: bytes,
    cliente: str,
    plano: str,
    organizacoes: int = 1,
    expira_em: str | None = None,
    recursos: dict | None = None,
) -> str:
    """Gera uma chave (uso da DED AI: precisa da chave privada)."""
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    if plano not in PLANOS:
        raise LicencaInvalida(f"Plano inválido: {plano} (use {', '.join(sorted(PLANOS))})")
    info = {
        "cliente": cliente,
        "plano": plano,
        "organizacoes": organizacoes,
        "expira_em": expira_em,
        "emitida_em": date.today().isoformat(),
        "recursos": recursos or {},
    }
    dados = json.dumps(info, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    privada = load_pem_private_key(chave_privada_pem, password=None)
    return f"{PREFIXO}.{_b64e(dados)}.{_b64e(privada.sign(dados))}"
