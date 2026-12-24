#!/usr/bin/env bash
# Gera o .env da instalação própria do DED AI Hub: senhas, chave JWT e as chaves anon e service_role.
#   ./configurar.sh                                   pergunta e-mail do admin e endereço
#   ./configurar.sh --email voce@empresa.com --url https://hub.empresa.com.br [--licenca HUBL1....]
# Banco: por padrão o Hub usa o PostgreSQL que vem junto. Para usar um PostgreSQL seu (RDS, Aurora, Azure,
# Cloud SQL, servidor próprio...):
#   ./configurar.sh --banco-externo --db-host meubanco.xxxx.rds.amazonaws.com [--db-porta 5432] [--db-nome hub] [--db-ssl require]
# e o script gera o banco-externo.sql para você rodar uma vez no seu banco (com um usuário admin).
#   ./configurar.sh --script-banco     gera de novo o banco-externo.sql a partir do .env (se perdeu o arquivo)
# Não sobrescreve um .env que já existe (as senhas do banco não podem mudar depois da 1ª subida).
set -euo pipefail
cd "$(dirname "$0")"
command -v openssl >/dev/null || { echo "Instale o openssl (apt install openssl)."; exit 1; }

# banco-externo.sql com as senhas desta instalação (o usuário roda no PostgreSQL dele)
gerar_script_banco() {  # usa as variáveis DB_NAME, POSTGRES_PASSWORD, AUTH_DB_PASSWORD, AUTHENTICATOR_PASSWORD
  sed -e "s#{{DB_NAME}}#${DB_NAME}#g" \
      -e "s#{{HUB_ADMIN_SENHA}}#${POSTGRES_PASSWORD}#g" \
      -e "s#{{AUTH_SENHA}}#${AUTH_DB_PASSWORD}#g" \
      -e "s#{{AUTHENTICATOR_SENHA}}#${AUTHENTICATOR_PASSWORD}#g" \
      banco-externo.sql.modelo > banco-externo.sql
  chmod 600 banco-externo.sql
}
instrucoes_banco() {
  cat <<FIM

Banco externo: $DB_HOST:$DB_PORT/$DB_NAME (ssl: $DB_SSLMODE)
  1. Crie o banco "$DB_NAME" no seu PostgreSQL, se ainda não existir (PostgreSQL 14+).
  2. Rode uma vez, com um usuário administrador do seu PostgreSQL (no RDS, o usuário master):
       psql "host=$DB_HOST port=$DB_PORT dbname=$DB_NAME user=<seu admin> sslmode=$DB_SSLMODE" -f banco-externo.sql
     O arquivo tem as senhas desta instalação: guarde como o .env e não publique.
  3. Libere a porta $DB_PORT do banco para esta máquina (security group/firewall).
FIM
}

if [ "${1:-}" = "--script-banco" ]; then
  [ -f .env ] || { echo "Não achei o .env. Rode ./configurar.sh primeiro."; exit 1; }
  set -a; . ./.env; set +a
  [ -n "${DB_HOST:-}" ] || { echo "Esta instalação usa o banco que vem junto (DB_HOST vazio no .env): não precisa de script."; exit 1; }
  gerar_script_banco; instrucoes_banco; exit 0
fi
if [ -f .env ] && [ "${1:-}" != "--forcar" ]; then
  echo ".env já existe. Para gerar de novo (banco ainda vazio): ./configurar.sh --forcar"; exit 1
fi
[ "${1:-}" = "--forcar" ] && shift

email="" url="" licenca="" externo="" DB_HOST="" DB_PORT="5432" DB_NAME="hub" DB_SSLMODE="require"
while [ $# -gt 0 ]; do
  case "$1" in
    --email) email="$2"; shift 2 ;;
    --url) url="$2"; shift 2 ;;
    --licenca) licenca="$2"; shift 2 ;;
    --banco-externo) externo=1; shift ;;
    --banco-local) externo=0; shift ;;
    --db-host) externo=1; DB_HOST="$2"; shift 2 ;;
    --db-porta|--db-port) DB_PORT="$2"; shift 2 ;;
    --db-nome|--db-name) DB_NAME="$2"; shift 2 ;;
    --db-ssl) DB_SSLMODE="$2"; shift 2 ;;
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

# Banco do Hub: o que vem junto (padrão) ou um PostgreSQL seu
if [ -z "$externo" ] && [ -t 0 ]; then
  echo "Banco do Hub (configurações, histórico e credenciais cifradas):"
  echo "  1) O PostgreSQL que vem junto, nesta máquina (recomendado para começar)"
  echo "  2) Um PostgreSQL meu (Amazon RDS, Aurora, Azure, Cloud SQL, servidor próprio...)"
  read -r -p "Escolha [1]: " op
  [ "${op:-1}" = "2" ] && externo=1 || externo=0
fi
if [ "${externo:-0}" = "1" ]; then
  if [ -z "$DB_HOST" ] && [ -t 0 ]; then read -r -p "Endereço do servidor PostgreSQL: " DB_HOST; fi
  [ -n "$DB_HOST" ] || { echo "Informe o endereço do banco (--db-host)."; exit 1; }
  if [ -t 0 ]; then
    read -r -p "Porta [$DB_PORT]: " v; DB_PORT="${v:-$DB_PORT}"
    read -r -p "Nome do banco [$DB_NAME]: " v; DB_NAME="${v:-$DB_NAME}"
    read -r -p "SSL (require, verify-full, disable) [$DB_SSLMODE]: " v; DB_SSLMODE="${v:-$DB_SSLMODE}"
  fi
  case "$DB_NAME" in *[!A-Za-z0-9_]*|"") echo "Nome do banco: use só letras, números e _."; exit 1 ;; esac
fi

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
POSTGRES_PASSWORD=$(aleatorio 32)
AUTH_DB_PASSWORD=$(aleatorio 32)
AUTHENTICATOR_PASSWORD=$(aleatorio 32)
porta=$(printf '%s' "$url" | sed -nE 's#^https?://[^/:]+:([0-9]+).*#\1#p')

sed -e "s#^HUB_URL=.*#HUB_URL=$url#" \
    -e "s#^HUB_PORTA=.*#HUB_PORTA=${porta:-8080}#" \
    -e "s#^HUB_ADMIN_EMAIL=.*#HUB_ADMIN_EMAIL=$email#" \
    -e "s#^HUB_ADMIN_PASSWORD=.*#HUB_ADMIN_PASSWORD=$SENHA_ADMIN#" \
    -e "s#^HUB_LICENSE_KEY=.*#HUB_LICENSE_KEY=$licenca#" \
    -e "s#^POSTGRES_PASSWORD=.*#POSTGRES_PASSWORD=$POSTGRES_PASSWORD#" \
    -e "s#^AUTH_DB_PASSWORD=.*#AUTH_DB_PASSWORD=$AUTH_DB_PASSWORD#" \
    -e "s#^AUTHENTICATOR_PASSWORD=.*#AUTHENTICATOR_PASSWORD=$AUTHENTICATOR_PASSWORD#" \
    -e "s#^JWT_SECRET=.*#JWT_SECRET=$JWT_SECRET#" \
    -e "s#^ANON_KEY=.*#ANON_KEY=$(jwt anon)#" \
    -e "s#^SERVICE_ROLE_KEY=.*#SERVICE_ROLE_KEY=$(jwt service_role)#" \
    -e "s#^HUB_PII_SALT=.*#HUB_PII_SALT=$(aleatorio 32)#" \
    .env.example > .env
chmod 600 .env
if [ "${externo:-0}" = "1" ]; then
  sed -i -e "s#^DB_HOST=.*#DB_HOST=$DB_HOST#" -e "s#^DB_PORT=.*#DB_PORT=$DB_PORT#" -e "s#^DB_NAME=.*#DB_NAME=$DB_NAME#" \
         -e "s#^DB_SSLMODE=.*#DB_SSLMODE=$DB_SSLMODE#" -e "s#^DB_ADMIN_USER=.*#DB_ADMIN_USER=hub_admin#" .env
  printf '\n# Banco externo: sobe o compose sem o PostgreSQL local\nCOMPOSE_FILE=docker-compose.yml:docker-compose.banco-externo.yml\n' >> .env
  gerar_script_banco
fi

cat <<FIM
Pronto: .env criado.

  Painel:  $url
  Admin:   $email
  Senha:   $SENHA_ADMIN     (troque depois do primeiro acesso)

FIM
if [ "${externo:-0}" = "1" ]; then
  instrucoes_banco
  echo "  4. Depois: docker compose up -d"
else
  echo "Agora: docker compose up -d"
fi
