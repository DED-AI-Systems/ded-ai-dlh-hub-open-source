#!/usr/bin/env bash
# Gera o .env da instalação própria do DED AI Hub: senhas, chave JWT e as chaves anon e service_role.
#   ./configurar.sh                                   pergunta e-mail do admin e endereço
#   ./configurar.sh --email voce@empresa.com --url https://hub.empresa.com.br [--licenca HUBL1....]
# Não sobrescreve um .env que já existe (as senhas do banco não podem mudar depois da 1ª subida).
set -euo pipefail
cd "$(dirname "$0")"
command -v openssl >/dev/null || { echo "Instale o openssl (apt install openssl)."; exit 1; }
if [ -f .env ] && [ "${1:-}" != "--forcar" ]; then
  echo ".env já existe. Para gerar de novo (banco ainda vazio): ./configurar.sh --forcar"; exit 1
fi
[ "${1:-}" = "--forcar" ] && shift

email="" url="" licenca=""
while [ $# -gt 0 ]; do
  case "$1" in
    --email) email="$2"; shift 2 ;;
    --url) url="$2"; shift 2 ;;
    --licenca) licenca="$2"; shift 2 ;;
    *) echo "Opção desconhecida: $1"; exit 1 ;;
  esac
done

if [ -z "$url" ]; then
  ip=$(curl -fsS --max-time 2 http://169.254.169.254/latest/meta-data/public-ipv4 2>/dev/null || true)
  padrao="http://${ip:-localhost}:8080"
  if [ -t 0 ]; then read -r -p "Endereço do painel [$padrao]: " url; fi
  url="${url:-$padrao}"
fi
url="${url%/}"
if [ -z "$email" ] && [ -t 0 ]; then read -r -p "E-mail do primeiro admin: " email; fi
[ -n "$email" ] || { echo "Informe o e-mail do admin (--email)."; exit 1; }

aleatorio() { openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c "${1:-32}"; }
b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
jwt() {  # jwt <papel>
  local cab corpo agora
  agora=$(date +%s)
  cab=$(printf '{"alg":"HS256","typ":"JWT"}' | b64url)
  corpo=$(printf '{"role":"%s","iss":"ded-ai-hub","iat":%s,"exp":%s}' "$1" "$agora" $((agora + 10 * 365 * 24 * 3600)) | b64url)
  printf '%s.%s.%s' "$cab" "$corpo" "$(printf '%s.%s' "$cab" "$corpo" | openssl dgst -sha256 -hmac "$JWT_SECRET" -binary | b64url)"
}

JWT_SECRET=$(aleatorio 48)
SENHA_ADMIN=$(aleatorio 16)
porta=$(printf '%s' "$url" | sed -nE 's#^https?://[^/:]+:([0-9]+).*#\1#p')

sed -e "s#^HUB_URL=.*#HUB_URL=$url#" \
    -e "s#^HUB_PORTA=.*#HUB_PORTA=${porta:-8080}#" \
    -e "s#^HUB_ADMIN_EMAIL=.*#HUB_ADMIN_EMAIL=$email#" \
    -e "s#^HUB_ADMIN_PASSWORD=.*#HUB_ADMIN_PASSWORD=$SENHA_ADMIN#" \
    -e "s#^HUB_LICENSE_KEY=.*#HUB_LICENSE_KEY=$licenca#" \
    -e "s#^POSTGRES_PASSWORD=.*#POSTGRES_PASSWORD=$(aleatorio 32)#" \
    -e "s#^AUTH_DB_PASSWORD=.*#AUTH_DB_PASSWORD=$(aleatorio 32)#" \
    -e "s#^AUTHENTICATOR_PASSWORD=.*#AUTHENTICATOR_PASSWORD=$(aleatorio 32)#" \
    -e "s#^JWT_SECRET=.*#JWT_SECRET=$JWT_SECRET#" \
    -e "s#^ANON_KEY=.*#ANON_KEY=$(jwt anon)#" \
    -e "s#^SERVICE_ROLE_KEY=.*#SERVICE_ROLE_KEY=$(jwt service_role)#" \
    -e "s#^HUB_PII_SALT=.*#HUB_PII_SALT=$(aleatorio 32)#" \
    .env.example > .env
chmod 600 .env

cat <<FIM
Pronto: .env criado.

  Painel:  $url
  Admin:   $email
  Senha:   $SENHA_ADMIN     (troque depois do primeiro acesso)

Agora: docker compose up -d
FIM
