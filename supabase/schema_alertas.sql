-- =====================================================================================
-- DED AI Hub · atualização schema_alertas.sql
-- ALERTAS NO CELULAR: o app mobile é só monitoramento e alerta (o resto é no painel web).
--
--   · Uma sincronização FALHOU depois de estar funcionando (ou na primeira vez)  → alerta "falha"
--   · Voltou a funcionar depois de uma falha                                     → alerta "recuperacao"
--   Falhas repetidas da mesma conexão não geram alerta de novo: só a mudança de situação.
--
--   Quem recebe: todos os membros da organização (admin e membro), conforme as preferências
--   de cada um; super admins podem receber de todas as organizações.
--   O worker Python manda o push (Expo Push → Firebase no Android, Apple no iPhone) para os
--   aparelhos registrados pelo app e marca o resultado em notificacoes.push.
--
-- Rode DEPOIS do schema.sql. Pode rodar de novo sem apagar dados.
-- =====================================================================================

set search_path = "HubDedAI", public, extensions;

-- 1) TABELAS -----------------------------------------------------------------------------
create table if not exists "HubDedAI".preferencias_alerta (
  user_id             uuid primary key references auth.users(id) on delete cascade,
  falhas              boolean not null default true,
  recuperacoes        boolean not null default true,
  todas_organizacoes  boolean not null default false,  -- só vale para super admin
  atualizado_em       timestamptz not null default now()
);

create table if not exists "HubDedAI".aparelhos (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references auth.users(id) on delete cascade,
  token       text not null unique,                    -- ExponentPushToken[...]
  plataforma  text not null default 'android' check (plataforma in ('android','ios')),
  nome        text not null default '',
  criado_em   timestamptz not null default now(),
  usado_em    timestamptz not null default now()
);
create index if not exists aparelhos_user on "HubDedAI".aparelhos(user_id);

create table if not exists "HubDedAI".notificacoes (
  id              bigserial primary key,
  user_id         uuid not null references auth.users(id) on delete cascade,
  organizacao_id  uuid references "HubDedAI".organizacoes(id) on delete cascade,
  conexao_id      uuid references "HubDedAI".conexoes(id) on delete set null,
  execucao_id     uuid references "HubDedAI".execucoes(id) on delete set null,
  tipo            text not null check (tipo in ('falha','recuperacao','aviso')),
  titulo          text not null,
  corpo           text not null default '',
  criada_em       timestamptz not null default now(),
  lida_em         timestamptz,
  push            text not null default 'pendente'
                  check (push in ('pendente','enviado','sem_aparelho','falhou','expirado')),
  push_em         timestamptz,
  push_erro       text not null default ''
);
create index if not exists notificacoes_user on "HubDedAI".notificacoes(user_id, criada_em desc);
create index if not exists notificacoes_push on "HubDedAI".notificacoes(criada_em) where push = 'pendente';

grant select, insert, update, delete on "HubDedAI".preferencias_alerta, "HubDedAI".aparelhos,
  "HubDedAI".notificacoes to authenticated;
grant all on "HubDedAI".preferencias_alerta, "HubDedAI".aparelhos, "HubDedAI".notificacoes to service_role;
grant usage, select on all sequences in schema "HubDedAI" to authenticated, service_role;

-- 2) RLS: cada pessoa só vê e mexe no que é dela ------------------------------------------
alter table "HubDedAI".preferencias_alerta enable row level security;
alter table "HubDedAI".aparelhos           enable row level security;
alter table "HubDedAI".notificacoes        enable row level security;

drop policy if exists preferencias_proprias on "HubDedAI".preferencias_alerta;
create policy preferencias_proprias on "HubDedAI".preferencias_alerta for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists aparelhos_ler on "HubDedAI".aparelhos;
create policy aparelhos_ler on "HubDedAI".aparelhos for select to authenticated using (user_id = auth.uid());

drop policy if exists notificacoes_ler on "HubDedAI".notificacoes;
create policy notificacoes_ler on "HubDedAI".notificacoes for select to authenticated using (user_id = auth.uid());

-- aparelhos e notificações: escrita só pelas funções abaixo e pelo worker
revoke insert, update, delete on "HubDedAI".aparelhos, "HubDedAI".notificacoes from authenticated;

-- 3) FUNÇÕES DO APP -------------------------------------------------------------------------
-- O mesmo celular pode trocar de conta: o token passa para quem entrou por último.
create or replace function "HubDedAI".registrar_aparelho(p_token text, p_plataforma text, p_nome text default '')
returns void language plpgsql security definer set search_path = "HubDedAI", public as $$
begin
  if auth.uid() is null then raise exception 'Entre na sua conta.'; end if;
  if p_token is null or p_token !~ '^Expo(nent)?PushToken\[.+\]$' then raise exception 'Token de push inválido.'; end if;
  insert into "HubDedAI".aparelhos (user_id, token, plataforma, nome)
  values (auth.uid(), p_token, coalesce(nullif(p_plataforma, ''), 'android'), left(coalesce(p_nome, ''), 80))
  on conflict (token) do update set user_id = excluded.user_id, plataforma = excluded.plataforma,
                                    nome = excluded.nome, usado_em = now();
  insert into "HubDedAI".preferencias_alerta (user_id) values (auth.uid()) on conflict do nothing;
end $$;

create or replace function "HubDedAI".remover_aparelho(p_token text) returns void
language plpgsql security definer set search_path = "HubDedAI", public as $$
begin
  delete from "HubDedAI".aparelhos where token = p_token and user_id = auth.uid();
end $$;

-- p_ids null = marca todas como lidas
create or replace function "HubDedAI".marcar_lidas(p_ids bigint[] default null) returns int
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare n int;
begin
  update "HubDedAI".notificacoes set lida_em = now()
   where user_id = auth.uid() and lida_em is null and (p_ids is null or id = any(p_ids));
  get diagnostics n = row_count;
  return n;
end $$;

revoke execute on function "HubDedAI".registrar_aparelho(text, text, text) from public, anon;
revoke execute on function "HubDedAI".remover_aparelho(text) from public, anon;
revoke execute on function "HubDedAI".marcar_lidas(bigint[]) from public, anon;
grant execute on function "HubDedAI".registrar_aparelho(text, text, text) to authenticated;
grant execute on function "HubDedAI".remover_aparelho(text) to authenticated;
grant execute on function "HubDedAI".marcar_lidas(bigint[]) to authenticated;

-- 4) GATILHO: execução terminou → alerta se a situação mudou --------------------------------
create or replace function "HubDedAI".alertar_execucao() returns trigger
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare anterior text; tipo_ text; titulo_ text; corpo_ text; c "HubDedAI".conexoes; org_nome text;
begin
  if new.status not in ('ok','falhou') or old.status is not distinct from new.status then return null; end if;
  select e.status into anterior from "HubDedAI".execucoes e
   where e.conexao_id = new.conexao_id and e.id <> new.id and e.status in ('ok','falhou')
   order by e.finalizada_em desc nulls last limit 1;
  if new.status = 'falhou' and coalesce(anterior, 'ok') = 'ok' then tipo_ := 'falha';
  elsif new.status = 'ok' and anterior = 'falhou' then tipo_ := 'recuperacao';
  else return null; end if;

  select * into c from "HubDedAI".conexoes where id = new.conexao_id;
  select nome into org_nome from "HubDedAI".organizacoes where id = new.organizacao_id;
  if tipo_ = 'falha' then
    titulo_ := 'Falhou: ' || c.nome;
    corpo_  := org_nome || ' · ' || left(coalesce(nullif(new.erro, ''), 'erro sem mensagem'), 160);
  else
    titulo_ := 'Voltou a funcionar: ' || c.nome;
    corpo_  := org_nome || ' · ' || to_char(new.linhas, 'FM999G999G999G999') || ' linhas sincronizadas';
  end if;

  insert into "HubDedAI".notificacoes (user_id, organizacao_id, conexao_id, execucao_id, tipo, titulo, corpo)
  select q.user_id, new.organizacao_id, new.conexao_id, new.id, tipo_, titulo_, corpo_
    from (select m.user_id from "HubDedAI".membros m where m.organizacao_id = new.organizacao_id
          union
          select s.user_id from "HubDedAI".super_admins s
            join "HubDedAI".preferencias_alerta p on p.user_id = s.user_id and p.todas_organizacoes) q
    left join "HubDedAI".preferencias_alerta p on p.user_id = q.user_id
   where case tipo_ when 'falha' then coalesce(p.falhas, true) else coalesce(p.recuperacoes, true) end;
  return null;
end $$;
revoke execute on function "HubDedAI".alertar_execucao() from public, anon, authenticated;

drop trigger if exists alertar on "HubDedAI".execucoes;
create trigger alertar after update of status on "HubDedAI".execucoes
  for each row execute function "HubDedAI".alertar_execucao();

notify pgrst, 'reload schema';
