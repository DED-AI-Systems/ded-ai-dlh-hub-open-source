-- =====================================================================================
-- DED AI Hub · schema_planos.sql
-- Planos (como o Airbyte: um núcleo aberto e planos pagos) e edição da instalação.
--
--   Community   grátis, instalado na máquina do cliente (docker compose, licença ELv2):
--               painel, todos os conectores, LGPD, agenda, logs e alertas, 1 organização,
--               sem cobrança por execução. Papel Tech lead e Construtor com IA ficam de fora.
--   Essencial   nuvem DED AI, créditos por mês, suporte por e-mail.
--   Premium     + Construtor com IA, papel Tech lead, agenda de 15 min, suporte prioritário.
--   Enterprise  + várias organizações, SLA e suporte definidos em contrato, opção de instalar no cliente.
--
--   config      edicao ('cloud' na hub.dedai.com.br, 'community' ou 'autogerida' na máquina do
--               cliente) e a licença validada pelo "hub instalar" (HUB_LICENSE_KEY).
--
-- Os ids antigos ficam (profissional = Premium, empresa = Enterprise): só mudam nome e preço.
-- Contornar a chave de licença é proibido pela licença ELv2. Pode rodar de novo sem apagar dados.
-- =====================================================================================

set search_path = "HubDedAI", public, extensions;

-- ------------------------------------------------------------------ edição e licença
create table if not exists "HubDedAI".config (
  chave         text primary key,      -- edicao | licenca
  valor         jsonb not null,
  atualizado_em timestamptz not null default now()
);
alter table "HubDedAI".config enable row level security;
revoke all on "HubDedAI".config from public, anon, authenticated;

create or replace function "HubDedAI".edicao() returns text
language sql stable security definer set search_path = "HubDedAI", public as $$
  select coalesce((select valor #>> '{}' from "HubDedAI".config where chave = 'edicao'), 'cloud');
$$;

-- Licença válida (assinada pela DED AI e conferida pelo "hub instalar"); nula se não há ou venceu.
create or replace function "HubDedAI".licenca() returns jsonb
language sql stable security definer set search_path = "HubDedAI", public as $$
  select valor from "HubDedAI".config
   where chave = 'licenca' and coalesce((valor->>'expira_em')::date >= current_date, true);
$$;

-- O que a tela precisa saber da instalação (sem dados sensíveis; vale antes do login).
create or replace function "HubDedAI".instancia() returns jsonb
language sql stable security definer set search_path = "HubDedAI", public as $$
  select jsonb_build_object(
    'edicao', "HubDedAI".edicao(),
    'licenca', case when "HubDedAI".licenca() is null then null else jsonb_build_object(
        'plano', "HubDedAI".licenca()->>'plano', 'cliente', "HubDedAI".licenca()->>'cliente',
        'expira_em', "HubDedAI".licenca()->>'expira_em', 'organizacoes', "HubDedAI".licenca()->'organizacoes',
        'recursos', "HubDedAI".licenca()->'recursos') end);
$$;
grant execute on function "HubDedAI".instancia() to anon, authenticated;
revoke execute on function "HubDedAI".edicao() from public, anon;
revoke execute on function "HubDedAI".licenca() from public, anon, authenticated;
grant execute on function "HubDedAI".edicao() to authenticated;

-- ------------------------------------------------------------------ planos
alter table "HubDedAI".planos add column if not exists preco_anual_mensal numeric(12,2);   -- por mês, no anual
alter table "HubDedAI".planos add column if not exists descricao text not null default '';
alter table "HubDedAI".planos add column if not exists sob_consulta boolean not null default false;
alter table "HubDedAI".planos add column if not exists limite_usuarios int;                -- null = sem limite

insert into "HubDedAI".planos (id, nome, preco_mensal, limite_conexoes, limite_linhas_mes, recursos, ordem) values
  ('community', 'Community', 0, null, null, '{}', -1)
on conflict (id) do nothing;

-- Preços de dezembro/2026, em reais, comparados a Airbyte, Fivetran e Hevo (ver docs/precos.md).
update "HubDedAI".planos p set
  nome = v.nome, preco_mensal = v.preco, preco_anual_mensal = v.anual, creditos_mensais = v.creditos,
  preco_credito = v.credito, limite_conexoes = v.conexoes, limite_linhas_mes = null,
  recursos = p.recursos || v.recursos, descricao = v.descricao, sob_consulta = v.consulta, ordem = v.ordem
from (values
  ('community',    'Community',    0::numeric,   null::numeric, 0::numeric,  0::numeric,    10::int,   false, -1,
     '{"sem_creditos": true, "construtor_ia": false, "papeis_avancados": false, "multi_org": false, "agenda_minima_min": 5, "suporte": "nenhum"}'::jsonb,
     'Grátis para sempre na sua máquina. Núcleo completo para 1 organização, até 5 usuários e 10 conexões.'),
  ('teste',        'Teste grátis', 0,            null,          100,         0,             2,         false, 0,
     '{"construtor_ia": false, "papeis_avancados": false, "multi_org": false, "agenda_minima_min": 1440, "suporte": "email"}',
     '14 dias na nuvem DED AI, sem cartão.'),
  ('essencial',    'Essencial',    249,          212,           1000,        0.30,          10,        false, 1,
     '{"construtor_ia": false, "papeis_avancados": false, "multi_org": false, "agenda_minima_min": 60, "suporte": "email"}',
     'Para as primeiras integrações, sem servidor para cuidar.'),
  ('profissional', 'Premium',      990,          842,           5000,        0.22,          50,        false, 2,
     '{"construtor_ia": true, "papeis_avancados": true, "multi_org": false, "agenda_minima_min": 15, "suporte": "prioritario"}',
     'Para o time de dados: conectores sob medida com IA e a hierarquia completa.'),
  ('empresa',      'Enterprise',   3900,         null,          25000,       0.15,          null,      true,  3,
     '{"construtor_ia": true, "papeis_avancados": true, "multi_org": true, "agenda_minima_min": 5, "suporte": "sla", "autogerida": true}',
     'Várias organizações, SLA em contrato e a opção de rodar na sua nuvem com licença.')
) v(id, nome, preco, anual, creditos, credito, conexoes, consulta, ordem, recursos, descricao)
where p.id = v.id;

-- Usuários por organização: Community até 5 (termo de uso: docs/TERMOS-COMMUNITY.md). Planos pagos sem limite.
update "HubDedAI".planos set limite_usuarios = case id when 'community' then 5 else null end;

-- Tabela pública de preços (a landing também pode ler daqui).
create or replace function "HubDedAI".planos_publicos() returns jsonb
language sql stable security definer set search_path = "HubDedAI", public as $$
  select coalesce(jsonb_agg(jsonb_build_object(
    'id', id, 'nome', nome, 'preco_mensal', preco_mensal, 'preco_anual_mensal', preco_anual_mensal,
    'creditos_mensais', creditos_mensais, 'preco_credito', preco_credito, 'limite_conexoes', limite_conexoes,
    'limite_usuarios', limite_usuarios,
    'recursos', recursos, 'descricao', descricao, 'sob_consulta', sob_consulta) order by ordem), '[]')
  from "HubDedAI".planos where ativo and id <> 'teste';
$$;
grant execute on function "HubDedAI".planos_publicos() to anon, authenticated;

-- ------------------------------------------------------------------ sem créditos (Community e instalação própria)
create or replace function "HubDedAI".custo_execucao(p_conexao uuid) returns numeric
language sql stable security definer set search_path = "HubDedAI", public as $$
  select case when coalesce(("HubDedAI".recurso(c.organizacao_id, 'sem_creditos'))::boolean, false) then 0 else
         coalesce(
           (select creditos from "HubDedAI".precos where chave = 'conector:' || f.conector),
           (select creditos from "HubDedAI".precos where chave = 'categoria:' || k.categoria),
           (select creditos from "HubDedAI".precos where chave = 'padrao'), 0)
       + case when d.conector = 'dedai_lakehouse' then 0
              else coalesce((select creditos from "HubDedAI".precos where chave = 'etapa:entrega'), 0) end end
    from "HubDedAI".conexoes c
    join "HubDedAI".fontes f on f.id = c.fonte_id
    join "HubDedAI".destinos d on d.id = c.destino_id
    left join "HubDedAI".conectores k on k.id = f.conector
   where c.id = p_conexao;
$$;

-- ------------------------------------------------------------------ organizações na instalação própria
-- Na máquina do cliente: o plano é o da licença (ou Community), sem teste e sem créditos;
-- o número de organizações é o da licença (Community: 1).
create or replace function "HubDedAI".org_da_instalacao() returns trigger
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare lic jsonb := "HubDedAI".licenca(); limite int; total int;
begin
  if "HubDedAI".edicao() = 'cloud' then return new; end if;
  limite := coalesce((lic->>'organizacoes')::int, 1);
  select count(*) into total from "HubDedAI".organizacoes;
  if total >= limite then
    raise exception 'Esta instalação permite % organização(ões). Várias organizações fazem parte do plano Enterprise (hub.dedai.com.br/#precos).', limite
      using errcode = '23514';
  end if;
  new.plano_id := coalesce(lic->>'plano', 'community');
  new.status := 'ativa';
  new.teste_ate := null;
  new.recursos := coalesce(new.recursos, '{}') || '{"sem_creditos": true}';
  return new;
end $$;
drop trigger if exists a_instalacao on "HubDedAI".organizacoes;
create trigger a_instalacao before insert on "HubDedAI".organizacoes
  for each row execute function "HubDedAI".org_da_instalacao();
revoke execute on function "HubDedAI".org_da_instalacao() from public, anon, authenticated;

-- Fora da nuvem, o processo de cada conexão roda no worker da própria instalação (sem Airflow).
create or replace function "HubDedAI".orquestrador_padrao() returns text
language sql stable security definer set search_path = "HubDedAI", public as $$
  select case when "HubDedAI".edicao() = 'cloud' then 'airflow' else 'worker' end;
$$;
alter table "HubDedAI".processos alter column orquestrador set default "HubDedAI".orquestrador_padrao();

-- ------------------------------------------------------------------ papel Tech lead (Premium e Enterprise)
create or replace function "HubDedAI".validar_papel_plano() returns trigger
language plpgsql security definer set search_path = "HubDedAI", public as $$
begin
  if new.papel = 'tech_lead' and (tg_op = 'INSERT' or old.papel is distinct from new.papel)
     and not coalesce(("HubDedAI".recurso(new.organizacao_id, 'papeis_avancados'))::boolean, false) then
    raise exception 'O papel Tech lead faz parte dos planos Premium e Enterprise. Use Admin, Desenvolvedor ou QA.'
      using errcode = '23514';
  end if;
  return new;
end $$;
drop trigger if exists papel_plano on "HubDedAI".membros;
create trigger papel_plano before insert or update of papel on "HubDedAI".membros
  for each row execute function "HubDedAI".validar_papel_plano();
revoke execute on function "HubDedAI".validar_papel_plano() from public, anon, authenticated;

-- ------------------------------------------------------------------ limite de usuários (Community: 5)
create or replace function "HubDedAI".limite_usuarios(p_org uuid) returns int
language sql stable security definer set search_path = "HubDedAI", public as $$
  select p.limite_usuarios from "HubDedAI".organizacoes o join "HubDedAI".planos p on p.id = o.plano_id where o.id = p_org;
$$;
grant execute on function "HubDedAI".limite_usuarios(uuid) to authenticated;

create or replace function "HubDedAI"._checar_limite_usuarios(p_org uuid, p_user uuid default null) returns void
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare limite int := "HubDedAI".limite_usuarios(p_org); total int;
begin
  if limite is null or "HubDedAI".eh_super_admin() then return; end if;
  select count(*) into total from "HubDedAI".membros
    where organizacao_id = p_org and (p_user is null or user_id is distinct from p_user);
  if total >= limite then
    raise exception 'A versão Community permite até % usuários por instalação. Para mais pessoas ou várias equipes, veja os planos em hub.dedai.com.br/#precos.', limite
      using errcode = '23514';
  end if;
end $$;
revoke execute on function "HubDedAI"._checar_limite_usuarios(uuid, uuid) from public, anon, authenticated;

create or replace function "HubDedAI".validar_limite_usuarios() returns trigger
language plpgsql security definer set search_path = "HubDedAI", public as $$
begin
  if not exists (select 1 from "HubDedAI".membros where organizacao_id = new.organizacao_id and user_id = new.user_id) then
    perform "HubDedAI"._checar_limite_usuarios(new.organizacao_id);
  end if;
  return new;
end $$;
drop trigger if exists limite_usuarios on "HubDedAI".membros;
create trigger limite_usuarios before insert on "HubDedAI".membros
  for each row execute function "HubDedAI".validar_limite_usuarios();
revoke execute on function "HubDedAI".validar_limite_usuarios() from public, anon, authenticated;

create or replace function "HubDedAI".convidar(p_organizacao uuid, p_email text, p_papel text, p_nome text default '')
returns uuid language plpgsql security definer set search_path = "HubDedAI", public as $$
declare uid uuid;
begin
  if p_papel not in ('admin','tech_lead','desenvolvedor','qa') then raise exception 'Papel inválido.'; end if;
  if not "HubDedAI".pode_gerir_papel(p_organizacao, p_papel) then raise exception 'Sem permissão.'; end if;
  if p_papel = 'tech_lead' and not coalesce(("HubDedAI".recurso(p_organizacao, 'papeis_avancados'))::boolean, false) then
    raise exception 'O papel Tech lead faz parte dos planos Premium e Enterprise. Use Admin, Desenvolvedor ou QA.';
  end if;
  select id into uid from auth.users where lower(email) = lower(trim(p_email));
  perform "HubDedAI"._checar_limite_usuarios(p_organizacao, uid);
  if uid is not null and "HubDedAI"._conta_do_obras(uid) and not "HubDedAI"._equipe_ded_ai(uid) then
    raise exception 'Este e-mail já tem conta no Obras. Para o Hub, use outro e-mail.';
  end if;
  return "HubDedAI".pedir_tarefa_interna(p_organizacao, 'convidar_usuario',
    jsonb_build_object('email', lower(trim(p_email)), 'papel', p_papel, 'nome', p_nome));
end $$;
revoke execute on function "HubDedAI".convidar(uuid, text, text, text) from public, anon;
grant execute on function "HubDedAI".convidar(uuid, text, text, text) to authenticated;

-- ------------------------------------------------------------------ Construtor com IA
-- Nuvem: a equipe DED AI constrói o conector para o cliente Premium/Enterprise.
-- Instalação própria: o dono da instalação usa, se a licença incluir.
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
    if "HubDedAI".edicao() <> 'cloud'
       and not coalesce(("HubDedAI".licenca()->'recursos'->>'construtor_ia')::boolean, false) then
      raise exception 'O Construtor com IA faz parte dos planos Premium e Enterprise (hub.dedai.com.br/#precos).';
    end if;
  elsif org is null or not "HubDedAI".pode_editar(org) then
    raise exception 'Sem permissão.';
  end if;
  insert into "HubDedAI".tarefas (organizacao_id, tipo, alvo_id, entrada) values (org, p_tipo, p_alvo, coalesce(p_entrada, '{}'))
  returning id into id_;
  return id_;
end $$;

notify pgrst, 'reload schema';
