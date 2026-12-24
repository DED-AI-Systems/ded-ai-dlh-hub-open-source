-- =====================================================================================
-- DED AI Hub · atualização schema_acesso.sql
-- UMA CONTA, UM SISTEMA: o Hub e o Obras dividem o mesmo projeto Supabase (o mesmo Auth),
-- mas uma pessoa só pode ser de um dos dois. A equipe DED AI (super admin de qualquer um
-- dos dois) é a exceção.
--
--   · Virar membro de uma organização do Hub é recusado se a conta já é do Obras
--     (gatilho em membros: vale para o convite, o worker e qualquer outro caminho).
--   · convidar() recusa, logo de cara, um e-mail que já tem conta em outro sistema.
--   · tem_acesso_hub(): o painel e o app chamam depois do login; false = encerra a sessão.
--   O lado do Obras tem a regra espelhada (no repositório do Obras).
--
-- Rode DEPOIS do schema_alertas.sql. Pode rodar de novo sem apagar dados.
-- =====================================================================================

set search_path = "HubDedAI", public, extensions;

-- A conta é do Obras? (dinâmico: num banco sem o Obras, como o de testes, nunca é)
create or replace function "HubDedAI"._conta_do_obras(uid uuid) returns boolean
language plpgsql stable security definer set search_path = "HubDedAI", public as $$
declare achou boolean := false;
begin
  if uid is null then return false; end if;
  if to_regclass('public.membros') is not null then
    execute 'select exists (select 1 from public.membros where user_id = $1)' into achou using uid;
    if achou then return true; end if;
  end if;
  return false;
end $$;

-- Equipe DED AI: super admin do Hub ou do Obras
create or replace function "HubDedAI"._equipe_ded_ai(uid uuid) returns boolean
language plpgsql stable security definer set search_path = "HubDedAI", public as $$
declare achou boolean := false;
begin
  if exists (select 1 from "HubDedAI".super_admins where user_id = uid) then return true; end if;
  if to_regclass('public.super_admins') is not null then
    execute 'select exists (select 1 from public.super_admins where user_id = $1)' into achou using uid;
  end if;
  return achou;
end $$;

-- Para o painel e o app: esta conta pode usar o Hub?
create or replace function "HubDedAI".tem_acesso_hub() returns boolean
language sql stable security definer set search_path = "HubDedAI", public as $$
  select auth.uid() is not null and (
    exists (select 1 from "HubDedAI".super_admins where user_id = auth.uid())
    or (exists (select 1 from "HubDedAI".membros where user_id = auth.uid())
        and not "HubDedAI"._conta_do_obras(auth.uid())));
$$;

-- Gatilho: ninguém vira membro do Hub sendo do Obras (fora a equipe DED AI)
create or replace function "HubDedAI".uma_conta_um_sistema() returns trigger
language plpgsql security definer set search_path = "HubDedAI", public as $$
begin
  if "HubDedAI"._conta_do_obras(new.user_id) and not "HubDedAI"._equipe_ded_ai(new.user_id) then
    raise exception 'Este e-mail já tem conta no Obras. Para o Hub, use outro e-mail.' using errcode = '23514';
  end if;
  return new;
end $$;
drop trigger if exists uma_conta_um_sistema on "HubDedAI".membros;
create trigger uma_conta_um_sistema before insert or update of user_id on "HubDedAI".membros
  for each row execute function "HubDedAI".uma_conta_um_sistema();

-- Convite: recusa logo um e-mail que já tem conta em outro sistema da DED AI
create or replace function "HubDedAI".convidar(p_organizacao uuid, p_email text, p_papel text, p_nome text default '')
returns uuid language plpgsql security definer set search_path = "HubDedAI", public as $$
declare uid uuid;
begin
  if p_papel not in ('admin','tech_lead','desenvolvedor','qa') then raise exception 'Papel inválido.'; end if;
  if not "HubDedAI".pode_gerir_papel(p_organizacao, p_papel) then raise exception 'Sem permissão.'; end if;
  select id into uid from auth.users where lower(email) = lower(trim(p_email));
  if uid is not null and "HubDedAI"._conta_do_obras(uid) and not "HubDedAI"._equipe_ded_ai(uid) then
    raise exception 'Este e-mail já tem conta no Obras. Para o Hub, use outro e-mail.';
  end if;
  return "HubDedAI".pedir_tarefa_interna(p_organizacao, 'convidar_usuario',
    jsonb_build_object('email', lower(trim(p_email)), 'papel', p_papel, 'nome', p_nome));
end $$;

revoke execute on function "HubDedAI"._conta_do_obras(uuid) from public, anon, authenticated;
revoke execute on function "HubDedAI"._equipe_ded_ai(uuid) from public, anon, authenticated;
revoke execute on function "HubDedAI".uma_conta_um_sistema() from public, anon, authenticated;
revoke execute on function "HubDedAI".tem_acesso_hub() from public, anon;
grant execute on function "HubDedAI".tem_acesso_hub() to authenticated;
revoke execute on function "HubDedAI".convidar(uuid, text, text, text) from public, anon;
grant execute on function "HubDedAI".convidar(uuid, text, text, text) to authenticated;

notify pgrst, 'reload schema';
