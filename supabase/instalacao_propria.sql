-- =====================================================================================
-- DED AI Hub · instalacao_propria.sql
-- SÓ NA INSTALAÇÃO PRÓPRIA (docker compose). Na nuvem o Supabase já traz tudo isto.
-- O "hub instalar" roda antes do ORDEM.txt, a cada subida. Pode rodar de novo.
--
--   auth    o GoTrue cria as tabelas e funções (auth.uid(), auth.jwt()); aqui só as permissões.
--   vault   cofre das credenciais: cada segredo é cifrado (pgp_sym, AES) com uma chave que só o
--           dono do banco lê. Mesmas funções e visão do Supabase Vault, que o Hub já usa.
-- =====================================================================================

grant usage on schema auth to anon, authenticated, service_role;
grant execute on all functions in schema auth to anon, authenticated, service_role;

create schema if not exists vault;
revoke all on schema vault from public;

create table if not exists vault._chave (
  id    int primary key default 1 check (id = 1),
  chave text not null
);
insert into vault._chave (chave) values (encode(extensions.gen_random_bytes(32), 'hex')) on conflict (id) do nothing;
revoke all on vault._chave from public;

create table if not exists vault.secrets (
  id          uuid primary key default extensions.gen_random_uuid(),
  name        text,
  description text not null default '',
  secret      text not null,                    -- cifrado, em base64
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
revoke all on vault.secrets from public;

create or replace function vault._cifrar(texto text) returns text
language sql volatile security definer set search_path = vault, extensions as $$
  select encode(extensions.pgp_sym_encrypt(texto, (select chave from vault._chave), 'cipher-algo=aes256'), 'base64');
$$;

create or replace view vault.decrypted_secrets as
  select s.id, s.name, s.description, s.secret,
         extensions.pgp_sym_decrypt(decode(s.secret, 'base64'), (select chave from vault._chave)) as decrypted_secret,
         s.created_at, s.updated_at
    from vault.secrets s;
revoke all on vault.decrypted_secrets from public;

create or replace function vault.create_secret(new_secret text, new_name text default null, new_description text default '')
returns uuid language sql security definer set search_path = vault, extensions as $$
  insert into vault.secrets (name, description, secret) values (new_name, coalesce(new_description, ''), vault._cifrar(new_secret))
  returning id;
$$;

create or replace function vault.update_secret(secret_id uuid, new_secret text default null, new_name text default null,
  new_description text default null) returns void
language sql security definer set search_path = vault, extensions as $$
  update vault.secrets set
    secret = coalesce(vault._cifrar(new_secret), secret), name = coalesce(new_name, name),
    description = coalesce(new_description, description), updated_at = now()
   where id = secret_id;
$$;
revoke execute on all functions in schema vault from public;
