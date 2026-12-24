-- =====================================================================================
-- DED AI Hub (hub.dedai.com.br) · © DED AI Systems
-- Banco no Supabase, schema "HubDedAI" (com aspas: o nome tem maiúsculas).
--
-- Pode rodar de novo sempre que o arquivo mudar: não apaga dados.
-- Depois rode as atualizações seguintes de supabase/ORDEM.txt (scripts/migrar.sh faz isso).
--
-- Organização (cliente da DED AI)
--   ├── membros (admin, membro)            super admins = equipe DED AI, veem tudo
--   ├── fontes ──┐                          credenciais no Supabase Vault (cifradas)
--   ├── destinos ┼── conexões ── execuções ── estados por stream
--   ├── pedidos de credenciais (link público para o cliente informar acesso)
--   └── faturas, plano, status, recursos liberados, dados para NFS-e
-- tarefas: fila do worker Python (testar, listar tabelas, IA, convites)
-- =====================================================================================

create extension if not exists pgcrypto with schema extensions;
create schema if not exists "HubDedAI";

grant usage on schema "HubDedAI" to anon, authenticated, service_role;
alter default privileges in schema "HubDedAI" grant select, insert, update, delete on tables to authenticated;
alter default privileges in schema "HubDedAI" grant all on tables to service_role;
alter default privileges in schema "HubDedAI" grant usage, select on sequences to authenticated, service_role;

set search_path = "HubDedAI", public, extensions;

-- ------------------------------------------------------------------ planos e organizações
create table if not exists "HubDedAI".planos (
  id                 text primary key,
  nome               text not null,
  preco_mensal       numeric(12,2) not null default 0,
  limite_conexoes    int,                         -- null = sem limite
  limite_linhas_mes  bigint,                      -- null = sem limite
  recursos           jsonb not null default '{}', -- {"construtor_ia": true, "agenda_minima_min": 60}
  ativo              boolean not null default true,
  ordem              int not null default 0
);

insert into "HubDedAI".planos (id, nome, preco_mensal, limite_conexoes, limite_linhas_mes, recursos, ordem) values
  ('teste',      'Teste grátis', 0,    2,    1000000,   '{"construtor_ia": false, "agenda_minima_min": 1440}', 0),
  ('essencial',  'Essencial',    0,    5,    10000000,  '{"construtor_ia": false, "agenda_minima_min": 360}',  1),
  ('profissional','Profissional',0,    20,   100000000, '{"construtor_ia": true,  "agenda_minima_min": 60}',   2),
  ('empresa',    'Empresa',      0,    null, null,      '{"construtor_ia": true,  "agenda_minima_min": 15}',   3)
on conflict (id) do nothing;

create table if not exists "HubDedAI".organizacoes (
  id                  uuid primary key default gen_random_uuid(),
  nome                text not null,
  plano_id            text not null default 'teste' references "HubDedAI".planos(id),
  status              text not null default 'teste' check (status in ('teste','ativa','suspensa','cancelada')),
  teste_ate           date default (current_date + 14),
  recursos            jsonb not null default '{}',   -- liberações por organização (sobrepõem o plano)
  -- dados para nota fiscal de serviço (NFS-e)
  documento           text not null default '',       -- CNPJ/CPF
  razao_social        text not null default '',
  inscricao_municipal text not null default '',
  email_financeiro    text not null default '',
  telefone            text not null default '',
  endereco            jsonb not null default '{}',    -- {logradouro, numero, bairro, cidade, uf, cep, codigo_ibge}
  observacoes         text not null default '',
  criada_em           timestamptz not null default now(),
  atualizada_em       timestamptz not null default now()
);

create table if not exists "HubDedAI".super_admins (
  user_id   uuid primary key references auth.users(id) on delete cascade,
  criado_em timestamptz not null default now()
);

create table if not exists "HubDedAI".membros (
  organizacao_id uuid not null references "HubDedAI".organizacoes(id) on delete cascade,
  user_id        uuid not null references auth.users(id) on delete cascade,
  -- hierarquia: admin > tech_lead > desenvolvedor > qa (super admin = equipe DED AI, tabela super_admins)
  papel          text not null default 'qa' check (papel in ('admin','tech_lead','desenvolvedor','qa')),
  nome           text not null default '',
  email          text not null default '',
  criado_em      timestamptz not null default now(),
  primary key (organizacao_id, user_id)
);
create index if not exists membros_user on "HubDedAI".membros(user_id);
-- Bancos criados antes da hierarquia: "membro" (só leitura) vira "qa".
do $$ begin
  alter table "HubDedAI".membros drop constraint if exists membros_papel_check;
  update "HubDedAI".membros set papel = 'qa' where papel not in ('admin','tech_lead','desenvolvedor','qa');
  alter table "HubDedAI".membros add constraint membros_papel_check check (papel in ('admin','tech_lead','desenvolvedor','qa'));
  alter table "HubDedAI".membros alter column papel set default 'qa';
end $$;

-- ------------------------------------------------------------------ catálogo de conectores
-- Os embutidos são publicados pelo worker (hub sync-catalog); os personalizados (YAML,
-- inclusive os gerados pela IA) são criados pelo super admin no Construtor.
create table if not exists "HubDedAI".conectores (
  id            text primary key,                -- postgres, hubspot, personalizado_omie_pedidos...
  tipo          text not null check (tipo in ('fonte','destino')),
  titulo        text not null,
  categoria     text not null,                    -- banco arquivo api saas publico destino
  descricao     text not null default '',
  campos        jsonb not null default '[]',      -- formulário: [{name,label,type,secret,required,...}]
  personalizado boolean not null default false,
  definicao     text,                             -- YAML dos personalizados
  criado_por_ia boolean not null default false,
  versao        int not null default 1,
  ativo         boolean not null default true,
  atualizado_em timestamptz not null default now()
);

-- ------------------------------------------------------------------ fontes, destinos, conexões
create table if not exists "HubDedAI".fontes (
  id                uuid primary key default gen_random_uuid(),
  organizacao_id    uuid not null references "HubDedAI".organizacoes(id) on delete cascade,
  nome              text not null,
  conector          text not null references "HubDedAI".conectores(id),
  config            jsonb not null default '{}',  -- campos não secretos
  segredo_id        uuid,                         -- vault.secrets (JSON com os campos secretos)
  segredos_campos   text[] not null default '{}', -- quais campos secretos estão preenchidos
  catalogo          jsonb not null default '{}',  -- último "listar tabelas" (streams e colunas)
  ultimo_teste_ok   boolean,
  ultimo_teste_msg  text not null default '',
  ultimo_teste_em   timestamptz,
  criada_em         timestamptz not null default now(),
  atualizada_em     timestamptz not null default now()
);
create index if not exists fontes_org on "HubDedAI".fontes(organizacao_id);

create table if not exists "HubDedAI".destinos (
  id                uuid primary key default gen_random_uuid(),
  organizacao_id    uuid not null references "HubDedAI".organizacoes(id) on delete cascade,
  nome              text not null,
  conector          text not null references "HubDedAI".conectores(id),
  config            jsonb not null default '{}',
  segredo_id        uuid,
  segredos_campos   text[] not null default '{}',
  ultimo_teste_ok   boolean,
  ultimo_teste_msg  text not null default '',
  ultimo_teste_em   timestamptz,
  criada_em         timestamptz not null default now(),
  atualizada_em     timestamptz not null default now()
);
create index if not exists destinos_org on "HubDedAI".destinos(organizacao_id);

create table if not exists "HubDedAI".conexoes (
  id                uuid primary key default gen_random_uuid(),
  organizacao_id    uuid not null references "HubDedAI".organizacoes(id) on delete cascade,
  nome              text not null,
  fonte_id          uuid not null references "HubDedAI".fontes(id) on delete cascade,
  destino_id        uuid not null references "HubDedAI".destinos(id) on delete cascade,
  -- [{"name":"vendas.pedidos","selected":true,"sync_mode":"incremental","cursor":"updated_at","primary_key":["id"]}]
  streams           jsonb not null default '[]',
  agenda            text not null default '',     -- cron em America/Sao_Paulo; vazio = manual
  proxima_execucao  timestamptz,
  politica_pii      text not null default 'hash' check (politica_pii in ('keep','mask','hash','drop')),
  excecoes_pii      jsonb not null default '{}',   -- {"vendas.pedidos.email": "keep"}
  ativa             boolean not null default true,
  criada_em         timestamptz not null default now(),
  atualizada_em     timestamptz not null default now()
);
create index if not exists conexoes_org on "HubDedAI".conexoes(organizacao_id);

create table if not exists "HubDedAI".execucoes (
  id              uuid primary key default gen_random_uuid(),
  conexao_id      uuid not null references "HubDedAI".conexoes(id) on delete cascade,
  organizacao_id  uuid not null references "HubDedAI".organizacoes(id) on delete cascade,
  status          text not null default 'pendente' check (status in ('pendente','executando','ok','falhou','cancelada')),
  gatilho         text not null default 'manual' check (gatilho in ('manual','agenda','api')),
  criada_por      uuid,
  criada_em       timestamptz not null default now(),
  iniciada_em     timestamptz,
  finalizada_em   timestamptz,
  worker          text not null default '',
  linhas          bigint not null default 0,
  bytes           bigint not null default 0,
  estatisticas    jsonb not null default '{}',     -- por stream: linhas, bytes, local, pii, estado
  log             text not null default '',
  erro            text not null default ''
);
create index if not exists execucoes_conexao on "HubDedAI".execucoes(conexao_id, criada_em desc);
create index if not exists execucoes_fila on "HubDedAI".execucoes(status, criada_em) where status = 'pendente';

create table if not exists "HubDedAI".estados_stream (
  conexao_id    uuid not null references "HubDedAI".conexoes(id) on delete cascade,
  stream        text not null,
  estado        jsonb not null default '{}',
  atualizado_em timestamptz not null default now(),
  primary key (conexao_id, stream)
);

create table if not exists "HubDedAI".pedidos_credenciais (
  id              uuid primary key default gen_random_uuid(),
  organizacao_id  uuid not null references "HubDedAI".organizacoes(id) on delete cascade,
  conector        text not null references "HubDedAI".conectores(id),
  nome_fonte      text not null,
  mensagem        text not null default '',
  token_hash      text not null unique,
  expira_em       timestamptz not null,
  status          text not null default 'pendente' check (status in ('pendente','enviado','revogado')),
  enviado_em      timestamptz,
  fonte_id        uuid references "HubDedAI".fontes(id) on delete set null,
  criado_por      uuid,
  criado_em       timestamptz not null default now()
);

-- Fila do worker para o que o navegador não pode fazer.
create table if not exists "HubDedAI".tarefas (
  id              uuid primary key default gen_random_uuid(),
  organizacao_id  uuid references "HubDedAI".organizacoes(id) on delete cascade,
  tipo            text not null check (tipo in ('testar_fonte','listar_streams','testar_destino',
                                                'ia_gerar','ia_validar','convidar_usuario')),
  alvo_id         uuid,
  entrada         jsonb not null default '{}',
  status          text not null default 'pendente' check (status in ('pendente','executando','ok','falhou')),
  resultado       jsonb not null default '{}',
  erro            text not null default '',
  criada_por      uuid default auth.uid(),
  criada_em       timestamptz not null default now(),
  finalizada_em   timestamptz
);
create index if not exists tarefas_fila on "HubDedAI".tarefas(status, criada_em) where status = 'pendente';

create table if not exists "HubDedAI".faturas (
  id              uuid primary key default gen_random_uuid(),
  organizacao_id  uuid not null references "HubDedAI".organizacoes(id) on delete cascade,
  competencia     date not null,
  descricao       text not null default '',
  valor           numeric(12,2) not null,
  vencimento      date not null,
  status          text not null default 'aberta' check (status in ('aberta','paga','vencida','cancelada')),
  nfse_numero     text not null default '',
  criada_em       timestamptz not null default now()
);

create table if not exists "HubDedAI".auditoria (
  id              bigserial primary key,
  em              timestamptz not null default now(),
  organizacao_id  uuid,
  ator            uuid,
  ator_email      text not null default '',
  acao            text not null,
  alvo            text not null default '',
  detalhe         jsonb not null default '{}'
);
create index if not exists auditoria_org on "HubDedAI".auditoria(organizacao_id, em desc);

grant select, insert, update, delete on all tables in schema "HubDedAI" to authenticated;
grant all on all tables in schema "HubDedAI" to service_role;
grant usage, select on all sequences in schema "HubDedAI" to authenticated, service_role;

-- ------------------------------------------------------------------ funções de permissão
create or replace function "HubDedAI".eh_super_admin() returns boolean
language sql stable security definer set search_path = "HubDedAI", public as $$
  select exists (select 1 from "HubDedAI".super_admins where user_id = auth.uid());
$$;

create or replace function "HubDedAI".papel_na_org(org uuid) returns text
language sql stable security definer set search_path = "HubDedAI", public as $$
  select case when "HubDedAI".eh_super_admin() then 'super'
              else (select papel from "HubDedAI".membros where organizacao_id = org and user_id = auth.uid()) end;
$$;

create or replace function "HubDedAI".pode_ver(org uuid) returns boolean
language sql stable as $$ select coalesce("HubDedAI".papel_na_org(org) is not null, false); $$;

-- Hierarquia (coalesce: sem papel, a resposta é false, e não NULL, que passaria pelo "if not ...").
--   super (DED AI)  tudo, em todas as organizações
--   admin           tudo na organização: pessoas, dados da empresa, créditos, apagar
--   tech_lead       cria, edita, apaga, pausa e roda integrações; convida desenvolvedor e QA
--   desenvolvedor   cria e edita fontes, destinos e conexões; roda execuções
--   qa              vê tudo (logs e erros inclusive) e roda execuções para testar; não edita
create or replace function "HubDedAI".pode_gerir(org uuid) returns boolean      -- administrar a organização
language sql stable as $$ select coalesce("HubDedAI".papel_na_org(org) in ('super','admin'), false); $$;

create or replace function "HubDedAI".pode_operar(org uuid) returns boolean     -- apagar, pausar, zerar estado
language sql stable as $$ select coalesce("HubDedAI".papel_na_org(org) in ('super','admin','tech_lead'), false); $$;

create or replace function "HubDedAI".pode_editar(org uuid) returns boolean     -- criar e editar integrações
language sql stable as $$
  select coalesce("HubDedAI".papel_na_org(org) in ('super','admin','tech_lead','desenvolvedor'), false);
$$;

create or replace function "HubDedAI".pode_executar(org uuid) returns boolean   -- rodar e cancelar execuções
language sql stable as $$
  select coalesce("HubDedAI".papel_na_org(org) in ('super','admin','tech_lead','desenvolvedor','qa'), false);
$$;

-- Quem pode dar (ou tirar) um papel: admin dá qualquer um; tech lead, só desenvolvedor e QA.
create or replace function "HubDedAI".pode_gerir_papel(org uuid, papel text) returns boolean
language sql stable as $$
  select coalesce(case "HubDedAI".papel_na_org(org)
    when 'super' then true
    when 'admin' then true
    when 'tech_lead' then papel in ('desenvolvedor','qa')
    else false end, false);
$$;

create or replace function "HubDedAI".recurso(org uuid, chave text) returns jsonb
language sql stable security definer set search_path = "HubDedAI", public as $$
  select coalesce(o.recursos -> chave, p.recursos -> chave)
  from "HubDedAI".organizacoes o join "HubDedAI".planos p on p.id = o.plano_id where o.id = org;
$$;

-- ------------------------------------------------------------------ RLS
alter table "HubDedAI".planos              enable row level security;
alter table "HubDedAI".organizacoes        enable row level security;
alter table "HubDedAI".super_admins        enable row level security;
alter table "HubDedAI".membros             enable row level security;
alter table "HubDedAI".conectores          enable row level security;
alter table "HubDedAI".fontes              enable row level security;
alter table "HubDedAI".destinos            enable row level security;
alter table "HubDedAI".conexoes            enable row level security;
alter table "HubDedAI".execucoes           enable row level security;
alter table "HubDedAI".estados_stream      enable row level security;
alter table "HubDedAI".pedidos_credenciais enable row level security;
alter table "HubDedAI".tarefas             enable row level security;
alter table "HubDedAI".faturas             enable row level security;
alter table "HubDedAI".auditoria           enable row level security;

do $$
declare p record;
begin
  -- recria as políticas (o arquivo pode rodar de novo)
  -- Só as políticas das tabelas deste arquivo, e nunca as pipeline_* (são do schema_processos.sql):
  -- rodar este arquivo sozinho não pode apagar as permissões que os arquivos seguintes criaram.
  for p in select policyname, tablename from pg_policies where schemaname = 'HubDedAI'
      and tablename = any (array['planos','organizacoes','super_admins','membros','conectores','fontes','destinos',
        'conexoes','execucoes','estados_stream','pedidos_credenciais','tarefas','faturas','auditoria'])
      and policyname not like 'pipeline%' loop
    execute format('drop policy %I on "HubDedAI".%I', p.policyname, p.tablename);
  end loop;
end $$;

create policy planos_ler on "HubDedAI".planos for select to authenticated using (true);
create policy planos_super on "HubDedAI".planos for all to authenticated
  using ("HubDedAI".eh_super_admin()) with check ("HubDedAI".eh_super_admin());

create policy org_ler on "HubDedAI".organizacoes for select to authenticated using ("HubDedAI".pode_ver(id));
create policy org_criar on "HubDedAI".organizacoes for insert to authenticated with check ("HubDedAI".eh_super_admin());
create policy org_apagar on "HubDedAI".organizacoes for delete to authenticated using ("HubDedAI".eh_super_admin());
-- Admin da organização edita os próprios dados (o gatilho impede mexer em plano, status e recursos).
create policy org_editar on "HubDedAI".organizacoes for update to authenticated
  using ("HubDedAI".pode_gerir(id)) with check ("HubDedAI".pode_gerir(id));

create policy super_ler on "HubDedAI".super_admins for select to authenticated
  using (user_id = auth.uid() or "HubDedAI".eh_super_admin());

create policy membros_ler on "HubDedAI".membros for select to authenticated using ("HubDedAI".pode_ver(organizacao_id));
-- Tech lead cuida de desenvolvedores e QAs; admin, de todos (inclusive outros admins).
create policy membros_gerir on "HubDedAI".membros for all to authenticated
  using ("HubDedAI".pode_gerir_papel(organizacao_id, papel)) with check ("HubDedAI".pode_gerir_papel(organizacao_id, papel));

create policy conectores_ler on "HubDedAI".conectores for select to authenticated using (ativo or "HubDedAI".eh_super_admin());
create policy conectores_super on "HubDedAI".conectores for all to authenticated
  using ("HubDedAI".eh_super_admin()) with check ("HubDedAI".eh_super_admin());

-- fontes, destinos e conexões: todos da organização veem; desenvolvedor para cima cria e edita;
-- tech lead para cima apaga (credenciais só pela RPC)
create policy fontes_ler on "HubDedAI".fontes for select to authenticated using ("HubDedAI".pode_ver(organizacao_id));
create policy fontes_criar on "HubDedAI".fontes for insert to authenticated with check ("HubDedAI".pode_editar(organizacao_id));
create policy fontes_editar on "HubDedAI".fontes for update to authenticated
  using ("HubDedAI".pode_editar(organizacao_id)) with check ("HubDedAI".pode_editar(organizacao_id));
create policy fontes_apagar on "HubDedAI".fontes for delete to authenticated using ("HubDedAI".pode_operar(organizacao_id));
create policy destinos_ler on "HubDedAI".destinos for select to authenticated using ("HubDedAI".pode_ver(organizacao_id));
create policy destinos_criar on "HubDedAI".destinos for insert to authenticated with check ("HubDedAI".pode_editar(organizacao_id));
create policy destinos_editar on "HubDedAI".destinos for update to authenticated
  using ("HubDedAI".pode_editar(organizacao_id)) with check ("HubDedAI".pode_editar(organizacao_id));
create policy destinos_apagar on "HubDedAI".destinos for delete to authenticated using ("HubDedAI".pode_operar(organizacao_id));

create policy conexoes_ler on "HubDedAI".conexoes for select to authenticated using ("HubDedAI".pode_ver(organizacao_id));
create policy conexoes_criar on "HubDedAI".conexoes for insert to authenticated with check ("HubDedAI".pode_editar(organizacao_id));
create policy conexoes_editar on "HubDedAI".conexoes for update to authenticated
  using ("HubDedAI".pode_editar(organizacao_id)) with check ("HubDedAI".pode_editar(organizacao_id));
create policy conexoes_apagar on "HubDedAI".conexoes for delete to authenticated using ("HubDedAI".pode_operar(organizacao_id));

create policy execucoes_ler on "HubDedAI".execucoes for select to authenticated using ("HubDedAI".pode_ver(organizacao_id));
create policy estados_ler on "HubDedAI".estados_stream for select to authenticated using (
  exists (select 1 from "HubDedAI".conexoes c where c.id = conexao_id and "HubDedAI".pode_ver(c.organizacao_id)));

create policy pedidos_ler on "HubDedAI".pedidos_credenciais for select to authenticated
  using ("HubDedAI".pode_editar(organizacao_id));

create policy tarefas_ler on "HubDedAI".tarefas for select to authenticated
  using (criada_por = auth.uid() or "HubDedAI".eh_super_admin()
         or (organizacao_id is not null and "HubDedAI".pode_editar(organizacao_id)));

create policy faturas_ler on "HubDedAI".faturas for select to authenticated using ("HubDedAI".pode_gerir(organizacao_id));
create policy faturas_super on "HubDedAI".faturas for all to authenticated
  using ("HubDedAI".eh_super_admin()) with check ("HubDedAI".eh_super_admin());

create policy auditoria_ler on "HubDedAI".auditoria for select to authenticated
  using ("HubDedAI".eh_super_admin() or (organizacao_id is not null and "HubDedAI".pode_operar(organizacao_id)));

-- execuções, estados, pedidos, tarefas e auditoria: escrita só pelas funções abaixo e pelo worker
revoke insert, update, delete on "HubDedAI".execucoes, "HubDedAI".estados_stream, "HubDedAI".pedidos_credenciais,
  "HubDedAI".tarefas, "HubDedAI".auditoria, "HubDedAI".super_admins from authenticated;

-- ------------------------------------------------------------------ gatilhos
create or replace function "HubDedAI".tocar_atualizacao() returns trigger language plpgsql as $$
begin new.atualizada_em := now(); return new; end $$;

do $$
declare t text;
begin
  foreach t in array array['organizacoes','fontes','destinos','conexoes'] loop
    execute format('drop trigger if exists atualizada on "HubDedAI".%I', t);
    execute format('create trigger atualizada before update on "HubDedAI".%I for each row execute function "HubDedAI".tocar_atualizacao()', t);
  end loop;
end $$;

-- Plano, status, recursos e teste só o super admin muda.
create or replace function "HubDedAI".proteger_org() returns trigger language plpgsql as $$
begin
  -- auth.uid() nulo = SQL Editor, worker ou service role (fora do painel): liberado.
  if auth.uid() is not null and not "HubDedAI".eh_super_admin() and (
       new.plano_id is distinct from old.plano_id or new.status is distinct from old.status
       or new.recursos is distinct from old.recursos or new.teste_ate is distinct from old.teste_ate) then
    raise exception 'Só a DED AI altera plano, status e recursos da organização.';
  end if;
  return new;
end $$;
drop trigger if exists proteger on "HubDedAI".organizacoes;
create trigger proteger before update on "HubDedAI".organizacoes for each row execute function "HubDedAI".proteger_org();

-- Limite de conexões do plano e agenda mínima.
create or replace function "HubDedAI".validar_conexao() returns trigger language plpgsql security definer
set search_path = "HubDedAI", public as $$
declare limite int; total int; f_org uuid; d_org uuid;
begin
  select organizacao_id into f_org from "HubDedAI".fontes where id = new.fonte_id;
  select organizacao_id into d_org from "HubDedAI".destinos where id = new.destino_id;
  if f_org is distinct from new.organizacao_id or d_org is distinct from new.organizacao_id then
    raise exception 'Fonte e destino precisam ser da mesma organização da conexão.';
  end if;
  if tg_op = 'INSERT' then
    select p.limite_conexoes into limite from "HubDedAI".organizacoes o join "HubDedAI".planos p on p.id = o.plano_id
      where o.id = new.organizacao_id;
    select count(*) into total from "HubDedAI".conexoes where organizacao_id = new.organizacao_id;
    if limite is not null and total >= limite and not "HubDedAI".eh_super_admin() then
      raise exception 'O plano permite % conexões. Para mais, veja os planos em hub.dedai.com.br/#precos.', limite
        using errcode = '23514';
    end if;
  end if;
  if new.agenda is distinct from old.agenda or tg_op = 'INSERT' then
    new.proxima_execucao := null;   -- o worker recalcula pela nova agenda
  end if;
  return new;
end $$;
drop trigger if exists validar on "HubDedAI".conexoes;
create trigger validar before insert or update on "HubDedAI".conexoes for each row execute function "HubDedAI".validar_conexao();

-- Auditoria automática das alterações feitas pelo painel.
create or replace function "HubDedAI".auditar() returns trigger language plpgsql security definer
set search_path = "HubDedAI", public as $$
declare reg jsonb; org uuid;
begin
  -- Só ações de pessoas (painel). O worker grava resultados de testes e listagens: não audita.
  if auth.uid() is null then return coalesce(new, old); end if;
  reg := to_jsonb(coalesce(new, old));
  org := case when tg_table_name = 'organizacoes' then (reg->>'id')::uuid else (reg->>'organizacao_id')::uuid end;
  insert into "HubDedAI".auditoria (organizacao_id, ator, ator_email, acao, alvo, detalhe)
  values (org, auth.uid(), coalesce(auth.jwt()->>'email', ''), tg_table_name || '.' || lower(tg_op), coalesce(reg->>'id', reg->>'user_id', ''),
          jsonb_strip_nulls(jsonb_build_object('nome', reg->>'nome', 'email', reg->>'email', 'papel', reg->>'papel')));
  return coalesce(new, old);
end $$;

do $$
declare t text;
begin
  foreach t in array array['organizacoes','membros','fontes','destinos','conexoes'] loop
    execute format('drop trigger if exists auditar on "HubDedAI".%I', t);
    execute format('create trigger auditar after insert or update or delete on "HubDedAI".%I for each row execute function "HubDedAI".auditar()', t);
  end loop;
end $$;

-- ------------------------------------------------------------------ credenciais (Vault)
-- O navegador manda os campos secretos uma vez; eles vão para o Vault e nunca voltam.
-- "********" num campo = manter o valor atual.
create or replace function "HubDedAI"._gravar_segredos(atual uuid, novos jsonb, nome text)
returns table (segredo uuid, campos text[]) language plpgsql security definer
set search_path = "HubDedAI", public, vault as $$
declare valores jsonb := '{}'; k text; v jsonb;
begin
  if atual is not null then
    select coalesce(decrypted_secret, '{}')::jsonb into valores from vault.decrypted_secrets where id = atual;
  end if;
  for k, v in select * from jsonb_each(coalesce(novos, '{}')) loop
    if v = '"********"'::jsonb then continue; end if;
    if v is null or v = 'null'::jsonb or v = '""'::jsonb then valores := valores - k;
    else valores := valores || jsonb_build_object(k, v); end if;
  end loop;
  if atual is null then
    segredo := vault.create_secret(valores::text, nome || '-' || gen_random_uuid()::text, 'DED AI Hub');
  else
    perform vault.update_secret(atual, valores::text);
    segredo := atual;
  end if;
  campos := array(select jsonb_object_keys(valores));
  return next;
end $$;

create or replace function "HubDedAI".salvar_fonte(
  p_id uuid, p_organizacao uuid, p_nome text, p_conector text, p_config jsonb, p_segredos jsonb)
returns uuid language plpgsql security definer set search_path = "HubDedAI", public as $$
declare f "HubDedAI".fontes; s record;
begin
  if not "HubDedAI".pode_editar(p_organizacao) then raise exception 'Sem permissão.'; end if;
  if p_id is null then
    insert into "HubDedAI".fontes (organizacao_id, nome, conector, config)
    values (p_organizacao, p_nome, p_conector, coalesce(p_config, '{}')) returning * into f;
  else
    update "HubDedAI".fontes set nome = p_nome, config = coalesce(p_config, '{}')
    where id = p_id and organizacao_id = p_organizacao returning * into f;
    if f.id is null then raise exception 'Fonte não encontrada.'; end if;
  end if;
  select * into s from "HubDedAI"._gravar_segredos(f.segredo_id, p_segredos, 'fonte-' || f.id);
  update "HubDedAI".fontes set segredo_id = s.segredo, segredos_campos = s.campos where id = f.id;
  insert into "HubDedAI".tarefas (organizacao_id, tipo, alvo_id) values (p_organizacao, 'testar_fonte', f.id);
  return f.id;
end $$;

create or replace function "HubDedAI".salvar_destino(
  p_id uuid, p_organizacao uuid, p_nome text, p_conector text, p_config jsonb, p_segredos jsonb)
returns uuid language plpgsql security definer set search_path = "HubDedAI", public as $$
declare d "HubDedAI".destinos; s record;
begin
  if not "HubDedAI".pode_editar(p_organizacao) then raise exception 'Sem permissão.'; end if;
  if p_id is null then
    insert into "HubDedAI".destinos (organizacao_id, nome, conector, config)
    values (p_organizacao, p_nome, p_conector, coalesce(p_config, '{}')) returning * into d;
  else
    update "HubDedAI".destinos set nome = p_nome, config = coalesce(p_config, '{}')
    where id = p_id and organizacao_id = p_organizacao returning * into d;
    if d.id is null then raise exception 'Destino não encontrado.'; end if;
  end if;
  select * into s from "HubDedAI"._gravar_segredos(d.segredo_id, p_segredos, 'destino-' || d.id);
  update "HubDedAI".destinos set segredo_id = s.segredo, segredos_campos = s.campos where id = d.id;
  insert into "HubDedAI".tarefas (organizacao_id, tipo, alvo_id) values (p_organizacao, 'testar_destino', d.id);
  return d.id;
end $$;

-- Apagar fonte/destino apaga também o segredo no Vault.
create or replace function "HubDedAI".apagar_segredo() returns trigger language plpgsql security definer
set search_path = "HubDedAI", public, vault as $$
begin
  if old.segredo_id is not null then delete from vault.secrets where id = old.segredo_id; end if;
  return old;
end $$;
drop trigger if exists apagar_segredo on "HubDedAI".fontes;
create trigger apagar_segredo after delete on "HubDedAI".fontes for each row execute function "HubDedAI".apagar_segredo();
drop trigger if exists apagar_segredo on "HubDedAI".destinos;
create trigger apagar_segredo after delete on "HubDedAI".destinos for each row execute function "HubDedAI".apagar_segredo();

-- ------------------------------------------------------------------ ações do painel
create or replace function "HubDedAI".pedir_tarefa(p_tipo text, p_alvo uuid, p_entrada jsonb default '{}')
returns uuid language plpgsql security definer set search_path = "HubDedAI", public as $$
declare org uuid; id_ uuid;
begin
  org := case p_tipo
    when 'testar_fonte'   then (select organizacao_id from "HubDedAI".fontes where id = p_alvo)
    when 'listar_streams' then (select organizacao_id from "HubDedAI".fontes where id = p_alvo)
    when 'testar_destino' then (select organizacao_id from "HubDedAI".destinos where id = p_alvo)
    else nullif(p_entrada->>'organizacao_id', '')::uuid end;
  if p_tipo in ('ia_gerar','ia_validar') then
    if not "HubDedAI".eh_super_admin() then raise exception 'Só a equipe DED AI usa o construtor.'; end if;
  elsif org is null or not "HubDedAI".pode_editar(org) then
    raise exception 'Sem permissão.';
  end if;
  insert into "HubDedAI".tarefas (organizacao_id, tipo, alvo_id, entrada) values (org, p_tipo, p_alvo, coalesce(p_entrada, '{}'))
  returning id into id_;
  return id_;
end $$;

create or replace function "HubDedAI".executar_conexao(p_conexao uuid) returns uuid
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare c "HubDedAI".conexoes; o "HubDedAI".organizacoes; id_ uuid;
begin
  select * into c from "HubDedAI".conexoes where id = p_conexao;
  if c.id is null or not "HubDedAI".pode_executar(c.organizacao_id) then raise exception 'Sem permissão.'; end if;
  select * into o from "HubDedAI".organizacoes where id = c.organizacao_id;
  if o.status in ('suspensa','cancelada') then raise exception 'Organização %: fale com a DED AI.', o.status; end if;
  if o.status = 'teste' and o.teste_ate < current_date then raise exception 'O período de teste terminou.'; end if;
  select id into id_ from "HubDedAI".execucoes where conexao_id = c.id and status in ('pendente','executando') limit 1;
  if id_ is not null then return id_; end if;
  insert into "HubDedAI".execucoes (conexao_id, organizacao_id, gatilho, criada_por)
  values (c.id, c.organizacao_id, 'manual', auth.uid()) returning id into id_;
  return id_;
end $$;

create or replace function "HubDedAI".cancelar_execucao(p_execucao uuid) returns void
language plpgsql security definer set search_path = "HubDedAI", public as $$
begin
  update "HubDedAI".execucoes set status = 'cancelada', finalizada_em = now(), erro = 'cancelada pelo usuário'
  where id = p_execucao and status = 'pendente' and "HubDedAI".pode_executar(organizacao_id);
end $$;

create or replace function "HubDedAI".zerar_estado(p_conexao uuid, p_stream text default null) returns int
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare n int;
begin
  if not exists (select 1 from "HubDedAI".conexoes where id = p_conexao and "HubDedAI".pode_operar(organizacao_id)) then
    raise exception 'Sem permissão.';
  end if;
  delete from "HubDedAI".estados_stream where conexao_id = p_conexao and (p_stream is null or stream = p_stream);
  get diagnostics n = row_count;
  return n;
end $$;

-- Convite: o worker cria o usuário no Auth (API admin) e manda o e-mail.
create or replace function "HubDedAI".convidar(p_organizacao uuid, p_email text, p_papel text, p_nome text default '')
returns uuid language plpgsql security definer set search_path = "HubDedAI", public as $$
begin
  if p_papel not in ('admin','tech_lead','desenvolvedor','qa') then raise exception 'Papel inválido.'; end if;
  if not "HubDedAI".pode_gerir_papel(p_organizacao, p_papel) then raise exception 'Sem permissão.'; end if;
  return "HubDedAI".pedir_tarefa_interna(p_organizacao, 'convidar_usuario',
    jsonb_build_object('email', lower(trim(p_email)), 'papel', p_papel, 'nome', p_nome));
end $$;

create or replace function "HubDedAI".pedir_tarefa_interna(p_org uuid, p_tipo text, p_entrada jsonb)
returns uuid language sql security definer set search_path = "HubDedAI", public as $$
  insert into "HubDedAI".tarefas (organizacao_id, tipo, entrada) values (p_org, p_tipo, p_entrada) returning id;
$$;
revoke execute on function "HubDedAI".pedir_tarefa_interna(uuid, text, jsonb) from public, anon, authenticated;

-- ------------------------------------------------------------------ link de credenciais
create or replace function "HubDedAI".criar_pedido_credenciais(
  p_organizacao uuid, p_conector text, p_nome_fonte text, p_mensagem text default '', p_dias int default 7)
returns text language plpgsql security definer set search_path = "HubDedAI", public, extensions as $$
declare token text := encode(extensions.gen_random_bytes(24), 'hex');
begin
  if not "HubDedAI".pode_editar(p_organizacao) then raise exception 'Sem permissão.'; end if;
  if not exists (select 1 from "HubDedAI".conectores where id = p_conector and tipo = 'fonte' and ativo) then
    raise exception 'Conector inválido.';
  end if;
  insert into "HubDedAI".pedidos_credenciais (organizacao_id, conector, nome_fonte, mensagem, token_hash, expira_em, criado_por)
  values (p_organizacao, p_conector, p_nome_fonte, coalesce(p_mensagem, ''),
          encode(extensions.digest(token, 'sha256'), 'hex'), now() + make_interval(days => greatest(1, least(p_dias, 30))),
          auth.uid());
  return token;   -- o link é <site>/credenciais/<token>; só aparece uma vez
end $$;

create or replace function "HubDedAI".revogar_pedido_credenciais(p_pedido uuid) returns void
language plpgsql security definer set search_path = "HubDedAI", public as $$
begin
  update "HubDedAI".pedidos_credenciais set status = 'revogado'
  where id = p_pedido and status = 'pendente' and "HubDedAI".pode_editar(organizacao_id);
end $$;

-- Públicas (sem login): o cliente abre o link e envia as credenciais.
create or replace function "HubDedAI".ver_pedido_credenciais(p_token text) returns jsonb
language plpgsql stable security definer set search_path = "HubDedAI", public, extensions as $$
declare p "HubDedAI".pedidos_credenciais; c "HubDedAI".conectores; o "HubDedAI".organizacoes;
begin
  select * into p from "HubDedAI".pedidos_credenciais where token_hash = encode(extensions.digest(p_token, 'sha256'), 'hex');
  if p.id is null then return jsonb_build_object('erro', 'Link inválido.'); end if;
  if p.status = 'enviado' then return jsonb_build_object('erro', 'As informações já foram enviadas por este link. Obrigado!'); end if;
  if p.status = 'revogado' or p.expira_em < now() then return jsonb_build_object('erro', 'Este link expirou. Peça um novo à DED AI.'); end if;
  select * into c from "HubDedAI".conectores where id = p.conector;
  select * into o from "HubDedAI".organizacoes where id = p.organizacao_id;
  return jsonb_build_object(
    'organizacao', o.nome, 'nome_fonte', p.nome_fonte, 'mensagem', p.mensagem, 'expira_em', p.expira_em,
    'conector', jsonb_build_object('titulo', c.titulo, 'descricao', c.descricao),
    'campos', (select coalesce(jsonb_agg(f), '[]') from jsonb_array_elements(c.campos) f
               where coalesce((f->>'advanced')::boolean, false) = false));
end $$;

create or replace function "HubDedAI".enviar_credenciais(p_token text, p_valores jsonb) returns jsonb
language plpgsql security definer set search_path = "HubDedAI", public, extensions as $$
declare p "HubDedAI".pedidos_credenciais; c "HubDedAI".conectores; config jsonb := '{}'; segredos jsonb := '{}';
        f record; v jsonb; fonte uuid; s record; faltando text[] := '{}';
begin
  select * into p from "HubDedAI".pedidos_credenciais
  where token_hash = encode(extensions.digest(p_token, 'sha256'), 'hex') for update;
  if p.id is null or p.status <> 'pendente' or p.expira_em < now() then
    raise exception 'Link inválido ou expirado.';
  end if;
  select * into c from "HubDedAI".conectores where id = p.conector;
  for f in select value as campo from jsonb_array_elements(c.campos) loop
    v := p_valores -> (f.campo->>'name');
    if (v is null or v = '""'::jsonb or v = 'null'::jsonb) then
      if f.campo ? 'default' and f.campo->'default' <> 'null'::jsonb then v := f.campo->'default';
      elsif coalesce((f.campo->>'required')::boolean, true) then faltando := faltando || (f.campo->>'label'); continue;
      else continue; end if;
    end if;
    if coalesce((f.campo->>'secret')::boolean, false) then segredos := segredos || jsonb_build_object(f.campo->>'name', v);
    else config := config || jsonb_build_object(f.campo->>'name', v); end if;
  end loop;
  if array_length(faltando, 1) > 0 then raise exception 'Preencha: %', array_to_string(faltando, ', '); end if;

  insert into "HubDedAI".fontes (organizacao_id, nome, conector, config)
  values (p.organizacao_id, p.nome_fonte, p.conector, config) returning id into fonte;
  select * into s from "HubDedAI"._gravar_segredos(null, segredos, 'fonte-' || fonte);
  update "HubDedAI".fontes set segredo_id = s.segredo, segredos_campos = s.campos where id = fonte;
  update "HubDedAI".pedidos_credenciais set status = 'enviado', enviado_em = now(), fonte_id = fonte where id = p.id;
  insert into "HubDedAI".tarefas (organizacao_id, tipo, alvo_id, criada_por) values (p.organizacao_id, 'testar_fonte', fonte, null);
  insert into "HubDedAI".auditoria (organizacao_id, ator_email, acao, alvo) values (p.organizacao_id, 'cliente (link)', 'credenciais.enviadas', fonte::text);
  return jsonb_build_object('ok', true, 'fonte_id', fonte);
end $$;

-- ------------------------------------------------------------------ permissões das funções
revoke execute on all functions in schema "HubDedAI" from public, anon;
grant execute on all functions in schema "HubDedAI" to authenticated, service_role;
revoke execute on function "HubDedAI"._gravar_segredos(uuid, jsonb, text) from authenticated;
revoke execute on function "HubDedAI".pedir_tarefa_interna(uuid, text, jsonb) from authenticated;
grant execute on function "HubDedAI".ver_pedido_credenciais(text) to anon;
grant execute on function "HubDedAI".enviar_credenciais(text, jsonb) to anon;

-- ------------------------------------------------------------------ super admin inicial
-- Só no Supabase da nuvem DED AI (papel supabase_admin). Na instalação própria o primeiro admin
-- é o HUB_ADMIN_EMAIL do .env (hub instalar): ninguém de fora vira super admin.
do $$
declare uid uuid;
begin
  if not exists (select 1 from pg_roles where rolname = 'supabase_admin') then return; end if;
  select id into uid from auth.users where email = 'johann.albino.ti@gmail.com';
  if uid is null then
    raise notice 'Crie o usuário johann.albino.ti@gmail.com em Authentication e rode este arquivo de novo.';
  else
    insert into "HubDedAI".super_admins (user_id) values (uid) on conflict do nothing;
  end if;
end $$;

notify pgrst, 'reload schema';
