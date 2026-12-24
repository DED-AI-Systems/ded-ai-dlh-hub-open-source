"""Licença da instalação própria: assinatura Ed25519, vencimento e recursos por plano."""

import base64

import pytest
from cryptography.hazmat.primitives import serialization as s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hub import licenca


@pytest.fixture
def par():
    k = Ed25519PrivateKey.generate()
    pem = k.private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption())
    pub = base64.b64encode(k.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)).decode()
    return pem, pub


def test_emite_e_verifica(par):
    pem, pub = par
    chave = licenca.emitir(pem, "Padaria", "empresa", organizacoes=5, expira_em="2099-12-31")
    lic = licenca.verificar(chave, pub)
    assert lic.plano == "empresa" and lic.organizacoes == 5
    assert lic.para_banco()["recursos"]["multi_org"] is True


def test_recusa_alterada(par):
    pem, pub = par
    chave = licenca.emitir(pem, "Padaria", "essencial")
    p, dados, sig = chave.split(".")
    outra = licenca._b64e(licenca._b64d(dados).replace(b"essencial", b"empresa__"))
    with pytest.raises(licenca.LicencaInvalida, match="Assinatura|ilegível|Plano"):
        licenca.verificar(f"{p}.{outra}.{sig}", pub)


def test_recusa_vencida_e_de_outra_chave(par):
    pem, pub = par
    with pytest.raises(licenca.LicencaInvalida, match="venceu"):
        licenca.verificar(licenca.emitir(pem, "X", "profissional", expira_em="2020-01-01"), pub)
    with pytest.raises(licenca.LicencaInvalida, match="Assinatura"):
        licenca.verificar(licenca.emitir(pem, "X", "profissional"))  # chave pública da DED AI


def test_formato():
    with pytest.raises(licenca.LicencaInvalida, match="formato"):
        licenca.verificar("qualquer-coisa")
