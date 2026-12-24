#!/bin/bash
# Primeira subida do banco: os papéis que o login (GoTrue) e a API (PostgREST) usam, como no Supabase.
# Roda só quando o volume do banco está vazio.
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v auth_pw="$AUTH_DB_PASSWORD" -v rest_pw="$AUTHENTICATOR_PASSWORD" <<'SQL'
create role anon nologin noinherit;
create role authenticated nologin noinherit;
create role service_role nologin noinherit bypassrls;
create role authenticator login noinherit password :'rest_pw';
grant anon, authenticated, service_role to authenticator;

create role supabase_auth_admin login createrole noinherit password :'auth_pw';
create schema auth authorization supabase_auth_admin;
grant create, connect on database postgres to supabase_auth_admin;
alter role supabase_auth_admin set search_path = auth;

create schema extensions;
create extension pgcrypto with schema extensions;
create extension "uuid-ossp" with schema extensions;
grant usage on schema extensions to public;
alter database postgres set search_path = "$user", public, extensions;
SQL
