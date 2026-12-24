#!/usr/bin/env bash
# Aplica as migrações do banco na ordem de supabase/ORDEM.txt (mesmo esquema do Obras).
#
#   DATABASE_URL='postgresql://…' scripts/migrar.sh            aplica o que falta
#   DATABASE_URL='…' scripts/migrar.sh --simular               só mostra o que faria
#   DATABASE_URL='…' scripts/migrar.sh --marcar-aplicados      banco já atualizado à mão: só registra (1ª vez)
#   DATABASE_URL='…' scripts/migrar.sh --tudo                  reaplica todos (os arquivos podem rodar de novo)
#
# Regra: um arquivo novo ou alterado é aplicado, e TODOS os que vêm depois dele também.
# O registro fica em "HubDedAI"._migracoes (arquivo, sha256, aplicado_em).
# DATABASE_URL: Supabase → Project Settings → Database → Connection string (URI, "Session pooler").
set -euo pipefail
: "${DATABASE_URL:?Defina DATABASE_URL (connection string do banco)}"
cd "$(dirname "$0")/.."
modo="${1:-aplicar}"
export PGOPTIONS="${PGOPTIONS:-} -c client_min_messages=warning"
psql_q() { psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q "$@"; }

psql_q -c 'create schema if not exists "HubDedAI";
           create table if not exists "HubDedAI"._migracoes (arquivo text primary key, sha256 text not null,
                                                            aplicado_em timestamptz not null default now());
           alter table "HubDedAI"._migracoes enable row level security;' >/dev/null
psql_q -c 'revoke all on "HubDedAI"._migracoes from public' >/dev/null 2>&1 || true

mapfile -t ARQUIVOS < <(grep -v '^[[:space:]]*#' supabase/ORDEM.txt | tr -d '\r' | sed '/^[[:space:]]*$/d')
refazer=0; [ "$modo" = "--tudo" ] && refazer=1
aplicados=0
for f in "${ARQUIVOS[@]}"; do
  [ -f "supabase/$f" ] || { echo "::error::supabase/$f está no ORDEM.txt mas não existe"; exit 1; }
  # sha sem \r: o mesmo arquivo com CRLF (Windows) ou LF (GitHub) conta como igual
  sha=$(tr -d '\r' < "supabase/$f" | sha256sum | cut -d' ' -f1)
  atual=$(psql "$DATABASE_URL" -tAc "select sha256 from \"HubDedAI\"._migracoes where arquivo = '$f'")
  if [ "$refazer" = 1 ] || [ "$atual" != "$sha" ]; then
    refazer=1
    case "$modo" in
      --simular) echo "→ aplicaria $f" ;;
      --marcar-aplicados) echo "✓ registrando $f"
        psql_q -c "insert into \"HubDedAI\"._migracoes (arquivo, sha256) values ('$f', '$sha')
                   on conflict (arquivo) do update set sha256 = excluded.sha256, aplicado_em = now()" ;;
      *) echo "→ aplicando $f"
        psql_q --single-transaction -f "supabase/$f" >/dev/null
        psql_q -c "insert into \"HubDedAI\"._migracoes (arquivo, sha256) values ('$f', '$sha')
                   on conflict (arquivo) do update set sha256 = excluded.sha256, aplicado_em = now()"
        aplicados=$((aplicados + 1)) ;;
    esac
  else
    echo "· $f já aplicado"
  fi
done
echo "Pronto: $aplicados arquivo(s) aplicado(s)."
