#!/usr/bin/env bash
# Testa as migrações num PostgreSQL vazio (CI ou máquina): banco novo, segunda passada
# (nada a fazer), reaplicação total (os arquivos podem rodar de novo) e os testes de permissão.
#   DATABASE_URL='postgresql://postgres:postgres@localhost:5432/postgres' scripts/testar-banco.sh
set -euo pipefail
: "${DATABASE_URL:?Defina DATABASE_URL de um banco de TESTE (vai ser alterado)}"
cd "$(dirname "$0")/.."
echo "== Imitador do Supabase"; psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -f supabase/testes/shim_supabase.sql
echo "== Banco novo";      bash scripts/migrar.sh
echo "== Segunda passada"; bash scripts/migrar.sh | tee /tmp/segunda.txt; grep -q "0 arquivo(s) aplicado(s)" /tmp/segunda.txt
echo "== Reaplicar tudo";  bash scripts/migrar.sh --tudo
echo "== Permissões (RLS)"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -qtA -f supabase/testes/teste_rls.sql | grep -E "RLS|ALERTAS|UMA CONTA|PROCESSOS|CRÉDITOS|HIERARQUIA|PLANOS|LIMITES|FRESCOR|CADASTRO"
