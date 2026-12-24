-- =====================================================================================
-- DED AI Hub · schema_processos.sql
-- Processos: cada conexão do Hub vira uma DAG no Airflow (ingest → refine → entrega), gerada
-- sozinha a partir deste banco. As fontes públicas da DED AI (RFB, ANEEL, PGFN...) também
-- aparecem aqui, só para a equipe DED AI.
--
--   processos          1 por DAG (dag_id). Conexão → criado/atualizado por gatilho.
--   execucoes          a mesma tabela das sincronizações: ganha processo, dag_run e etapas.
--   execucao_etapas    ingest, refine, entrega, dbt... com status, tempo, linhas, log e erro.
--
-- Quem escreve: o Airflow e os jobs (ingest/refine) pela role hub_pipeline, só pelas funções
-- pipeline_*. O painel lê com RLS por organização e usa rodar_processo / pausar_processo.
-- Pode rodar de novo sem apagar dados.
-- =====================================================================================

set search_path = "HubDedAI", public, extensions;

-- ------------------------------------------------------------------ role dos jobs e do Airflow
-- Sem senha aqui: defina uma vez no SQL Editor (veja supabase/LEIAME.txt, "Pipeline").
do $$ begin
  if not exists (select from pg_roles where rolname = 'hub_pipeline') then
    create role hub_pipeline nologin;
  end if;
end $$;
grant usage on schema "HubDedAI" to hub_pipeline;

-- ------------------------------------------------------------------ nomes estáveis (pastas e tabelas)
create or replace function "HubDedAI".slug(v text) returns text language sql immutable as $$
  select coalesce(nullif(left(trim(both '_' from regexp_replace(lower(translate(coalesce(v, ''),
    'áàâãäéèêëíìîïóòôõöúùûüçñÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇÑ',
    'aaaaaeeeeiiiiooooouuuucnAAAAAEEEEIIIIOOOOOUUUUCN')), '[^a-z0-9]+', '_', 'g')), 40), ''), 'x');
$$;

alter table "HubDedAI".organizacoes add column if not exists slug text;
alter table "HubDedAI".conexoes     add column if not exists slug text;
update "HubDedAI".organizacoes set slug = "HubDedAI".slug(nome) || '_' || left(replace(id::text, '-', ''), 6) where slug is null;
update "HubDedAI".conexoes     set slug = "HubDedAI".slug(nome) || '_' || left(replace(id::text, '-', ''), 6) where slug is null;

-- Definido uma vez, na criação: renomear não muda pastas, tabelas nem a DAG.
create or replace function "HubDedAI".definir_slug() returns trigger language plpgsql as $$
begin
  if new.slug is null or new.slug = '' then
    new.slug := "HubDedAI".slug(new.nome) || '_' || left(replace(new.id::text, '-', ''), 6);
  end if;
  return new;
end $$;
drop trigger if exists definir_slug on "HubDedAI".organizacoes;
create trigger definir_slug before insert on "HubDedAI".organizacoes for each row execute function "HubDedAI".definir_slug();
drop trigger if exists definir_slug on "HubDedAI".conexoes;
create trigger definir_slug before insert on "HubDedAI".conexoes for each row execute function "HubDedAI".definir_slug();

-- ------------------------------------------------------------------ processos
create table if not exists "HubDedAI".processos (
  id               uuid primary key default gen_random_uuid(),
  dag_id           text not null unique,
  tipo             text not null check (tipo in ('conexao','publico')),
  organizacao_id   uuid references "HubDedAI".organizacoes(id) on delete cascade,   -- null = DED AI
  conexao_id       uuid unique references "HubDedAI".conexoes(id) on delete cascade,
  nome             text not null,
  descricao        text not null default '',
  agenda           text not null default '',          -- cron (America/Sao_Paulo); vazio = só manual
  pausado          boolean not null default false,
  etapas           text[] not null default '{ingest,refine,entrega}',
  orquestrador     text not null default 'airflow' check (orquestrador in ('airflow','worker')),
  airflow_visto_em timestamptz,                         -- última vez que o Airflow montou a DAG
  criado_em        timestamptz not null default now(),
  atualizado_em    timestamptz not null default now()
);
create index if not exists processos_org on "HubDedAI".processos(organizacao_id);

-- Fontes públicas (DAGs escritas à mão no ded-ai-dlh-airflow): só a equipe DED AI vê e comanda.
insert into "HubDedAI".processos (dag_id, tipo, nome, descricao, agenda, etapas) values
  ('dlh_rfb_cnpj',          'publico', 'RFB · CNPJ',                 'Cadastro de empresas da Receita Federal', '5 5 * * *',  '{ingest,refine,dbt}'),
  ('dlh_aneel_tarifas',     'publico', 'ANEEL · Tarifas',            'Tarifas homologadas das distribuidoras',  '10 5 * * *', '{ingest,refine,dbt}'),
  ('dlh_pgfn_divida_ativa', 'publico', 'PGFN · Dívida ativa',        'Dívida ativa da União (pessoa física)',   '15 5 * * *', '{ingest,refine,dbt}'),
  ('dlh_daily',             'publico', 'Lakehouse · dbt diário',     'Silver e gold completos e testes',       '20 6 * * *', '{dbt}'),
  ('dlh_maintenance',       'publico', 'Lakehouse · manutenção',     'Compactação e limpeza das tabelas',      '0 6 * * 0',  '{manutencao}')
on conflict (dag_id) do nothing;

-- Destino "Lakehouse DED AI": os dados já ficam no bronze da organização, sem entrega extra.
insert into "HubDedAI".conectores (id, tipo, titulo, categoria, descricao, campos) values
  ('dedai_lakehouse', 'destino', 'Lakehouse DED AI', 'destino',
   'Os dados ficam no lakehouse da DED AI, separados por organização (Parquet, catálogo para consultas SQL). Nada para configurar.',
   '[]'::jsonb)
on conflict (id) do update set titulo = excluded.titulo, descricao = excluded.descricao, campos = excluded.campos,
  ativo = true, atualizado_em = now()
where not "HubDedAI".conectores.personalizado;

-- Conexão → processo (nome, agenda, pausa e etapas sempre iguais aos da conexão).
create or replace function "HubDedAI".sincronizar_processo() returns trigger
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare dest text;
begin
  select conector into dest from "HubDedAI".destinos where id = new.destino_id;
  insert into "HubDedAI".processos (dag_id, tipo, organizacao_id, conexao_id, nome, agenda, pausado, etapas)
  values ('hub_' || left(replace(new.id::text, '-', ''), 12), 'conexao', new.organizacao_id, new.id, new.nome,
          new.agenda, not new.ativa,
          case when dest = 'dedai_lakehouse' then '{ingest,refine}'::text[] else '{ingest,refine,entrega}'::text[] end)
  on conflict (conexao_id) do update set
    nome = excluded.nome, agenda = excluded.agenda, pausado = excluded.pausado, etapas = excluded.etapas,
    organizacao_id = excluded.organizacao_id, atualizado_em = now();
  return null;
end $$;
revoke execute on function "HubDedAI".sincronizar_processo() from public, anon, authenticated;
drop trigger if exists sincronizar_processo on "HubDedAI".conexoes;
create trigger sincronizar_processo after insert or update on "HubDedAI".conexoes
  for each row execute function "HubDedAI".sincronizar_processo();

-- Conexões que já existiam.
insert into "HubDedAI".processos (dag_id, tipo, organizacao_id, conexao_id, nome, agenda, pausado, etapas)
select 'hub_' || left(replace(c.id::text, '-', ''), 12), 'conexao', c.organizacao_id, c.id, c.nome, c.agenda, not c.ativa,
       case when d.conector = 'dedai_lakehouse' then '{ingest,refine}'::text[] else '{ingest,refine,entrega}'::text[] end
  from "HubDedAI".conexoes c join "HubDedAI".destinos d on d.id = c.destino_id
on conflict (conexao_id) do nothing;

-- ------------------------------------------------------------------ execuções: processo, Airflow e etapas
alter table "HubDedAI".execucoes alter column conexao_id drop not null;
alter table "HubDedAI".execucoes alter column organizacao_id drop not null;
alter table "HubDedAI".execucoes add column if not exists processo_id  uuid references "HubDedAI".processos(id) on delete cascade;
alter table "HubDedAI".execucoes add column if not exists dag_run_id   text;
alter table "HubDedAI".execucoes add column if not exists orquestrador text not null default 'worker';
alter table "HubDedAI".execucoes add column if not exists reivindicada_em timestamptz;
create unique index if not exists execucoes_dag_run on "HubDedAI".execucoes(processo_id, dag_run_id) where dag_run_id is not null;
create index if not exists execucoes_processo on "HubDedAI".execucoes(processo_id, criada_em desc);
do $$ begin
  alter table "HubDedAI".execucoes drop constraint if exists execucoes_orquestrador_check;
  alter table "HubDedAI".execucoes add constraint execucoes_orquestrador_check check (orquestrador in ('airflow','worker'));
end $$;

update "HubDedAI".execucoes e set processo_id = p.id
  from "HubDedAI".processos p where p.conexao_id = e.conexao_id and e.processo_id is null;

-- Toda execução nova ganha o processo e o orquestrador dele (o worker só pega as suas).
create or replace function "HubDedAI".preparar_execucao() returns trigger
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare p "HubDedAI".processos;
begin
  if new.processo_id is null and new.conexao_id is not null then
    select * into p from "HubDedAI".processos where conexao_id = new.conexao_id;
  elsif new.processo_id is not null then
    select * into p from "HubDedAI".processos where id = new.processo_id;
  end if;
  if p.id is not null then
    new.processo_id := p.id;
    new.orquestrador := p.orquestrador;
    new.organizacao_id := coalesce(new.organizacao_id, p.organizacao_id);
    new.conexao_id := coalesce(new.conexao_id, p.conexao_id);
  end if;
  return new;
end $$;
revoke execute on function "HubDedAI".preparar_execucao() from public, anon, authenticated;
drop trigger if exists a_preparar on "HubDedAI".execucoes;
create trigger a_preparar before insert on "HubDedAI".execucoes
  for each row execute function "HubDedAI".preparar_execucao();

create table if not exists "HubDedAI".execucao_etapas (
  id             bigserial primary key,
  execucao_id    uuid not null references "HubDedAI".execucoes(id) on delete cascade,
  etapa          text not null,                 -- ingest refine entrega dbt manutencao
  ordem          int not null default 0,
  status         text not null default 'pendente'
                 check (status in ('pendente','executando','ok','falhou','pulada')),
  tentativa      int not null default 1,
  job_id         text not null default '',      -- AWS Batch
  iniciada_em    timestamptz,
  finalizada_em  timestamptz,
  linhas         bigint not null default 0,
  bytes          bigint not null default 0,
  detalhe        jsonb not null default '{}',   -- por stream: linhas, arquivos, local, estado...
  log            text not null default '',
  erro           text not null default '',
  unique (execucao_id, etapa)
);

-- ------------------------------------------------------------------ RLS
alter table "HubDedAI".processos       enable row level security;
alter table "HubDedAI".execucao_etapas enable row level security;

do $$
declare p record;
begin
  for p in select policyname, tablename from pg_policies where schemaname = 'HubDedAI'
            and tablename in ('processos','execucao_etapas') loop
    execute format('drop policy %I on "HubDedAI".%I', p.policyname, p.tablename);
  end loop;
end $$;

-- organizacao_id nulo (fontes públicas): pode_ver(null) só é verdadeiro para o super admin.
create policy processos_ler on "HubDedAI".processos for select to authenticated using ("HubDedAI".pode_ver(organizacao_id));
create policy etapas_ler on "HubDedAI".execucao_etapas for select to authenticated using (
  exists (select 1 from "HubDedAI".execucoes e where e.id = execucao_id and "HubDedAI".pode_ver(e.organizacao_id)));

grant select on "HubDedAI".processos, "HubDedAI".execucao_etapas to authenticated;
revoke insert, update, delete on "HubDedAI".processos, "HubDedAI".execucao_etapas from authenticated;
grant all on "HubDedAI".processos, "HubDedAI".execucao_etapas to service_role;
grant usage, select on sequence "HubDedAI".execucao_etapas_id_seq to service_role;

-- hub_pipeline: lê o que precisa para montar as DAGs e rodar os jobs; escreve só pelas funções
-- pipeline_* e no estado incremental dos streams.
grant select on "HubDedAI".organizacoes, "HubDedAI".planos, "HubDedAI".conectores, "HubDedAI".fontes,
  "HubDedAI".destinos, "HubDedAI".conexoes, "HubDedAI".execucoes, "HubDedAI".estados_stream,
  "HubDedAI".processos, "HubDedAI".execucao_etapas to hub_pipeline;
grant insert, update on "HubDedAI".estados_stream to hub_pipeline;

do $$
declare t text;
begin
  foreach t in array array['organizacoes','planos','conectores','fontes','destinos','conexoes','execucoes',
                           'estados_stream','processos','execucao_etapas'] loop
    execute format('drop policy if exists pipeline_ler on "HubDedAI".%I', t);
    execute format('create policy pipeline_ler on "HubDedAI".%I for select to hub_pipeline using (true)', t);
  end loop;
  execute 'drop policy if exists pipeline_estado on "HubDedAI".estados_stream';
  execute 'create policy pipeline_estado on "HubDedAI".estados_stream for all to hub_pipeline using (true) with check (true)';
end $$;

-- ------------------------------------------------------------------ painel: rodar e pausar
create or replace function "HubDedAI".rodar_processo(p_processo uuid) returns uuid
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare p "HubDedAI".processos; id_ uuid;
begin
  select * into p from "HubDedAI".processos where id = p_processo;
  if p.id is null then raise exception 'Processo não encontrado.'; end if;
  if p.conexao_id is not null then return "HubDedAI".executar_conexao(p.conexao_id); end if;
  if not "HubDedAI".eh_super_admin() then raise exception 'Só a equipe DED AI roda as fontes públicas.'; end if;
  select id into id_ from "HubDedAI".execucoes where processo_id = p.id and status in ('pendente','executando') limit 1;
  if id_ is not null then return id_; end if;
  insert into "HubDedAI".execucoes (processo_id, gatilho, criada_por) values (p.id, 'manual', auth.uid()) returning id into id_;
  return id_;
end $$;

create or replace function "HubDedAI".pausar_processo(p_processo uuid, p_pausar boolean) returns void
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare p "HubDedAI".processos;
begin
  select * into p from "HubDedAI".processos where id = p_processo;
  if p.id is null then raise exception 'Processo não encontrado.'; end if;
  if p.conexao_id is not null then
    if not "HubDedAI".pode_operar(p.organizacao_id) then raise exception 'Sem permissão.'; end if;
    update "HubDedAI".conexoes set ativa = not p_pausar where id = p.conexao_id;   -- o gatilho atualiza o processo
  else
    if not "HubDedAI".eh_super_admin() then raise exception 'Só a equipe DED AI pausa as fontes públicas.'; end if;
    update "HubDedAI".processos set pausado = p_pausar, atualizado_em = now() where id = p.id;
  end if;
end $$;

revoke execute on function "HubDedAI".rodar_processo(uuid) from public, anon;
revoke execute on function "HubDedAI".pausar_processo(uuid, boolean) from public, anon;
grant execute on function "HubDedAI".rodar_processo(uuid) to authenticated;
grant execute on function "HubDedAI".pausar_processo(uuid, boolean) to authenticated;

-- ------------------------------------------------------------------ pipeline (Airflow e jobs)
-- Processos que o Airflow monta como DAG. "pausado" já considera organização suspensa,
-- cancelada ou com teste vencido.
create or replace function "HubDedAI".pipeline_processos() returns table (
  id uuid, dag_id text, tipo text, nome text, agenda text, pausado boolean, etapas text[],
  organizacao_id uuid, organizacao text, organizacao_slug text, conexao_id uuid, conexao_slug text,
  atualizado_em timestamptz)
language sql stable security definer set search_path = "HubDedAI", public as $$
  select p.id, p.dag_id, p.tipo, p.nome, p.agenda,
         p.pausado or coalesce(o.status in ('suspensa','cancelada') or (o.status = 'teste' and o.teste_ate < current_date), false),
         p.etapas, p.organizacao_id, coalesce(o.nome, 'DED AI'), o.slug, p.conexao_id, c.slug, p.atualizado_em
    from "HubDedAI".processos p
    left join "HubDedAI".organizacoes o on o.id = p.organizacao_id
    left join "HubDedAI".conexoes c on c.id = p.conexao_id
   where p.orquestrador = 'airflow'
   order by p.dag_id;
$$;

-- O Airflow avisa que montou estas DAGs (o painel mostra "sincronizado com o Airflow").
create or replace function "HubDedAI".pipeline_visto(p_dag_ids text[]) returns int
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare n int;
begin
  update "HubDedAI".processos set airflow_visto_em = now() where dag_id = any(p_dag_ids);
  get diagnostics n = row_count;
  return n;
end $$;

-- Execuções pedidas no painel ("Rodar agora") que o Airflow ainda não disparou. Marca como
-- reivindicadas (run_id = hub__<id>) para não disparar duas vezes. Uma reivindicação que não
-- virou execução em 15 minutos volta para a fila.
create or replace function "HubDedAI".pipeline_reivindicar(p_limite int default 20)
returns table (execucao_id uuid, dag_id text, dag_run_id text)
language plpgsql security definer set search_path = "HubDedAI", public as $$
begin
  update "HubDedAI".execucoes set dag_run_id = null, reivindicada_em = null
   where status = 'pendente' and orquestrador = 'airflow' and reivindicada_em < now() - interval '15 minutes';
  return query
  with alvo as (
    select e.id from "HubDedAI".execucoes e join "HubDedAI".processos p on p.id = e.processo_id
     where e.status = 'pendente' and e.orquestrador = 'airflow' and e.dag_run_id is null and p.airflow_visto_em is not null
     order by e.criada_em limit p_limite for update of e skip locked)
  update "HubDedAI".execucoes e set dag_run_id = 'hub__' || e.id::text, reivindicada_em = now()
    from alvo, "HubDedAI".processos p
   where e.id = alvo.id and p.id = e.processo_id
  returning e.id, p.dag_id, e.dag_run_id;
end $$;

-- Disparo falhou (ex.: DAG ainda não montada): volta para a fila.
create or replace function "HubDedAI".pipeline_liberar(p_execucao uuid) returns void
language sql security definer set search_path = "HubDedAI", public as $$
  update "HubDedAI".execucoes set dag_run_id = null, reivindicada_em = null
   where id = p_execucao and status = 'pendente';
$$;

-- Início de um dag run: usa a execução pedida no painel (conf) ou cria uma (agenda do Airflow).
-- Devolve a execução; status 'falhou' aqui = não pode rodar (ex.: sem créditos) e a DAG pula as etapas.
create or replace function "HubDedAI".pipeline_abrir(p_dag_id text, p_dag_run_id text,
  p_execucao uuid default null, p_gatilho text default 'agenda')
returns jsonb language plpgsql security definer set search_path = "HubDedAI", public as $$
declare p "HubDedAI".processos; e "HubDedAI".execucoes; i int := 0; et text;
begin
  select * into p from "HubDedAI".processos where dag_id = p_dag_id;
  if p.id is null then raise exception 'Processo % não existe no Hub.', p_dag_id; end if;
  if p_execucao is not null then
    select * into e from "HubDedAI".execucoes where id = p_execucao and processo_id = p.id;
  end if;
  if e.id is null then
    select * into e from "HubDedAI".execucoes where processo_id = p.id and dag_run_id = p_dag_run_id;
  end if;
  if e.id is null then
    insert into "HubDedAI".execucoes (processo_id, gatilho, dag_run_id)
    values (p.id, case when p_gatilho in ('manual','agenda','api') then p_gatilho else 'agenda' end, p_dag_run_id)
    returning * into e;
  end if;
  if e.status = 'pendente' then
    update "HubDedAI".execucoes set status = 'executando', iniciada_em = coalesce(iniciada_em, now()),
           dag_run_id = p_dag_run_id, worker = 'airflow'
     where id = e.id returning * into e;
  end if;
  if e.status = 'executando' then
    foreach et in array p.etapas loop
      i := i + 1;
      insert into "HubDedAI".execucao_etapas (execucao_id, etapa, ordem) values (e.id, et, i)
      on conflict (execucao_id, etapa) do nothing;
    end loop;
  end if;
  return jsonb_build_object('id', e.id, 'status', e.status, 'erro', e.erro, 'conexao_id', e.conexao_id,
                            'organizacao_id', e.organizacao_id, 'etapas', p.etapas);
end $$;

-- Estado de uma etapa. Os jobs mandam os detalhes (linhas, log...); o Airflow manda o status,
-- o job do Batch e o erro mesmo quando o job morre sem avisar. Campos ausentes não mudam.
create or replace function "HubDedAI".pipeline_etapa(p_execucao uuid, p_etapa text, p_status text,
  p_dados jsonb default '{}') returns void
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare d jsonb := coalesce(p_dados, '{}');
begin
  if p_status is not null and p_status not in ('pendente','executando','ok','falhou','pulada') then
    raise exception 'Status de etapa inválido: %', p_status;
  end if;
  insert into "HubDedAI".execucao_etapas (execucao_id, etapa, ordem, status)
  values (p_execucao, p_etapa, coalesce((d->>'ordem')::int, 99), coalesce(p_status, 'pendente'))
  on conflict (execucao_id, etapa) do nothing;
  update "HubDedAI".execucao_etapas set
    status        = coalesce(p_status, status),
    -- o job pode avisar "ok" antes do Airflow confirmar: um "executando" atrasado não volta atrás
    -- (só uma nova tentativa, com tentativa maior, recomeça a etapa)
    iniciada_em   = case when p_status = 'executando' and (iniciada_em is null or coalesce((d->>'tentativa')::int, tentativa) > tentativa)
                         then now() else iniciada_em end,
    finalizada_em = case when p_status in ('ok','falhou','pulada') then now()
                         when p_status = 'executando' and coalesce((d->>'tentativa')::int, tentativa) > tentativa then null
                         else finalizada_em end,
    tentativa     = greatest(tentativa, coalesce((d->>'tentativa')::int, tentativa)),
    job_id        = coalesce(d->>'job_id', job_id),
    linhas        = coalesce((d->>'linhas')::bigint, linhas),
    bytes         = coalesce((d->>'bytes')::bigint, bytes),
    detalhe       = case when d ? 'detalhe' then d->'detalhe' else detalhe end,
    log           = case when d ? 'log' then right(d->>'log', 200000) else log end,
    erro          = case when d ? 'erro' then left(d->>'erro', 4000) when p_status in ('ok','executando') then '' else erro end
  where execucao_id = p_execucao and etapa = p_etapa
    and not (status in ('ok','pulada') and p_status = 'executando'
             and coalesce((d->>'tentativa')::int, tentativa) <= tentativa);
  update "HubDedAI".execucoes set status = 'executando', iniciada_em = coalesce(iniciada_em, now())
   where id = p_execucao and status = 'pendente' and p_status = 'executando';
end $$;

-- Fim do dag run. Sem p_status: deduz das etapas (alguma falhou → falhou).
create or replace function "HubDedAI".pipeline_fechar(p_execucao uuid, p_status text default null, p_erro text default '')
returns text language plpgsql security definer set search_path = "HubDedAI", public as $$
declare st text; err text; lin bigint; byt bigint; est jsonb; lg text;
begin
  -- Etapa que ficou "executando" (job morto, Airflow reiniciado) não terminou.
  update "HubDedAI".execucao_etapas set status = 'falhou', finalizada_em = now(),
         erro = coalesce(nullif(erro, ''), 'a etapa não terminou (job interrompido)')
   where execucao_id = p_execucao and status = 'executando';
  update "HubDedAI".execucao_etapas set status = 'pulada', finalizada_em = now()
   where execucao_id = p_execucao and status = 'pendente';

  select string_agg(etapa || ': ' || erro, E'\n' order by ordem) filter (where status = 'falhou'),
         coalesce(max(linhas) filter (where etapa = 'ingest'), max(linhas), 0),
         coalesce(sum(bytes) filter (where etapa = 'refine'), 0),
         coalesce(jsonb_object_agg(etapa, detalhe) filter (where detalhe <> '{}'), '{}'),
         string_agg('== ' || etapa || E'\n' || log, E'\n' order by ordem) filter (where log <> '')
    into err, lin, byt, est, lg
    from "HubDedAI".execucao_etapas where execucao_id = p_execucao;

  st := coalesce(p_status, case when err is not null then 'falhou' else 'ok' end);
  update "HubDedAI".execucoes set
    status = st, finalizada_em = now(), linhas = lin, bytes = byt, estatisticas = est,
    log = right(coalesce(lg, log), 200000),
    erro = case when st = 'falhou' then left(coalesce(nullif(p_erro, ''), err, erro, 'falhou'), 4000) else '' end
   where id = p_execucao and status in ('pendente','executando');
  return st;
end $$;

-- Credenciais da fonte/destino: o Vault só abre por aqui (jobs e worker).
create or replace function "HubDedAI".ler_segredo(p_id uuid) returns text
language sql stable security definer set search_path = "HubDedAI", public as $$
  select decrypted_secret from vault.decrypted_secrets where id = p_id;
$$;

do $$
declare f text;
begin
  foreach f in array array[
    '"HubDedAI".pipeline_processos()', '"HubDedAI".pipeline_visto(text[])', '"HubDedAI".pipeline_reivindicar(int)',
    '"HubDedAI".pipeline_liberar(uuid)', '"HubDedAI".pipeline_abrir(text, text, uuid, text)',
    '"HubDedAI".pipeline_etapa(uuid, text, text, jsonb)', '"HubDedAI".pipeline_fechar(uuid, text, text)',
    '"HubDedAI".ler_segredo(uuid)'] loop
    execute 'revoke execute on function ' || f || ' from public, anon, authenticated';
    execute 'grant execute on function ' || f || ' to hub_pipeline, service_role';
  end loop;
end $$;

-- ------------------------------------------------------------------ alertas com fontes públicas
-- Execução sem conexão (fonte pública): o nome vem do processo e só a equipe DED AI é avisada.
create or replace function "HubDedAI".alertar_execucao() returns trigger
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare anterior text; tipo_ text; titulo_ text; corpo_ text; nome_ text; org_nome text;
begin
  if new.status not in ('ok','falhou') or old.status is not distinct from new.status then return null; end if;
  select e.status into anterior from "HubDedAI".execucoes e
   where e.processo_id is not distinct from new.processo_id
     and e.conexao_id is not distinct from new.conexao_id
     and e.id <> new.id and e.status in ('ok','falhou')
   order by e.finalizada_em desc nulls last limit 1;
  if new.status = 'falhou' and coalesce(anterior, 'ok') = 'ok' then tipo_ := 'falha';
  elsif new.status = 'ok' and anterior = 'falhou' then tipo_ := 'recuperacao';
  else return null; end if;

  select coalesce((select nome from "HubDedAI".conexoes where id = new.conexao_id),
                  (select nome from "HubDedAI".processos where id = new.processo_id), 'Processo')
    into nome_;
  select coalesce((select nome from "HubDedAI".organizacoes where id = new.organizacao_id), 'DED AI') into org_nome;
  if tipo_ = 'falha' then
    titulo_ := 'Falhou: ' || nome_;
    corpo_  := org_nome || ' · ' || left(coalesce(nullif(new.erro, ''), 'erro sem mensagem'), 160);
  else
    titulo_ := 'Voltou a funcionar: ' || nome_;
    corpo_  := org_nome || ' · ' || to_char(new.linhas, 'FM999G999G999G999') || ' linhas sincronizadas';
  end if;

  insert into "HubDedAI".notificacoes (user_id, organizacao_id, conexao_id, execucao_id, tipo, titulo, corpo)
  select q.user_id, new.organizacao_id, new.conexao_id, new.id, tipo_, titulo_, corpo_
    from (select m.user_id from "HubDedAI".membros m where m.organizacao_id = new.organizacao_id
          union
          select s.user_id from "HubDedAI".super_admins s
            left join "HubDedAI".preferencias_alerta p on p.user_id = s.user_id
           where new.organizacao_id is null or coalesce(p.todas_organizacoes, false)) q
    left join "HubDedAI".preferencias_alerta p on p.user_id = q.user_id
   where case tipo_ when 'falha' then coalesce(p.falhas, true) else coalesce(p.recuperacoes, true) end;
  return null;
end $$;
revoke execute on function "HubDedAI".alertar_execucao() from public, anon, authenticated;

notify pgrst, 'reload schema';
