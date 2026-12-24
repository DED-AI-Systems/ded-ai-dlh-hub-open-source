-- Testes de permissão (RLS, funções e alertas). Rode depois do shim e das migrações:
--   DATABASE_URL=… scripts/testar-banco.sh   (aplica o shim, o ORDEM.txt e este arquivo)
\set ON_ERROR_STOP 1
begin;
insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-000000000001', 'equipe@dedai.com.br'),
  ('00000000-0000-0000-0000-00000000000a', 'admin@padaria.com'),
  ('00000000-0000-0000-0000-00000000000b', 'membro@padaria.com'),
  ('00000000-0000-0000-0000-00000000000c', 'admin@outra.com');
insert into "HubDedAI".super_admins values ('00000000-0000-0000-0000-000000000001');
insert into "HubDedAI".organizacoes (id, nome) values
  ('10000000-0000-0000-0000-00000000000a', 'Padaria'), ('10000000-0000-0000-0000-00000000000c', 'Outra');
insert into "HubDedAI".membros values
  ('10000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-00000000000a', 'admin'),
  ('10000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-00000000000b', 'qa'),
  ('10000000-0000-0000-0000-00000000000c', '00000000-0000-0000-0000-00000000000c', 'admin');
insert into "HubDedAI".conectores (id, tipo, titulo, categoria, campos) values
  ('postgres', 'fonte', 'PostgreSQL', 'banco',
   '[{"name":"host","label":"Endereço","required":true},{"name":"port","label":"Porta","default":5432},
     {"name":"password","label":"Senha","secret":true,"required":true},
     {"name":"schemas","label":"Schemas","required":false,"advanced":true}]'),
  ('lakehouse', 'destino', 'Lakehouse', 'destino', '[{"name":"uri","label":"Local"}]')
on conflict (id) do update set campos = excluded.campos;  -- o catálogo (schema_catalogo.sql) já criou: o teste usa campos mínimos
commit;

create or replace function pg_temp.como(uid text, papel text default 'authenticated') returns void language plpgsql as $$
begin
  perform set_config('request.jwt.claims', json_build_object('sub', uid, 'role', papel)::text, false);
  execute format('set role %I', papel);
end $$;

-- 1. Admin da Padaria cria fonte: senha vai para o Vault, não para a tabela.
select pg_temp.como('00000000-0000-0000-0000-00000000000a');
select "HubDedAI".salvar_fonte(null, '10000000-0000-0000-0000-00000000000a', 'ERP', 'postgres',
  '{"host":"db.padaria.com","port":5432}', '{"password":"s3nha"}') as fonte \gset
do $$ begin
  if (select count(*) from "HubDedAI".fontes) <> 1 then raise exception 'admin deveria ver a fonte'; end if;
  if (select config::text from "HubDedAI".fontes) like '%s3nha%' then raise exception 'senha vazou para config'; end if;
  if (select segredos_campos from "HubDedAI".fontes) <> '{password}' then raise exception 'segredos_campos errado'; end if;
  if (select count(*) from "HubDedAI".tarefas where tipo = 'testar_fonte') <> 1 then raise exception 'sem tarefa de teste'; end if;
end $$;
-- "********" mantém a senha; outro valor troca
select "HubDedAI".salvar_fonte(:'fonte', '10000000-0000-0000-0000-00000000000a', 'ERP 2', 'postgres',
  '{"host":"db.padaria.com"}', '{"password":"********"}');
reset role;
do $$ begin
  if (select decrypted_secret from vault.decrypted_secrets) <> '{"password": "s3nha"}' then
    raise exception 'segredo mudou: %', (select decrypted_secret from vault.decrypted_secrets); end if;
end $$;

-- 2. Outra organização não vê nada da Padaria.
select pg_temp.como('00000000-0000-0000-0000-00000000000c');
do $$ begin
  if (select count(*) from "HubDedAI".fontes) <> 0 then raise exception 'vazamento entre organizações'; end if;
  if (select count(*) from "HubDedAI".organizacoes) <> 1 then raise exception 'vê organizações dos outros'; end if;
  begin
    perform "HubDedAI".salvar_fonte(null, '10000000-0000-0000-0000-00000000000a', 'X', 'postgres', '{}', '{}');
    raise exception 'admin de outra org criou fonte';
  exception when raise_exception then
    if sqlerrm <> 'Sem permissão.' then raise; end if;
  end;
end $$;
reset role;

-- 3. Membro vê, mas não altera; não muda plano.
select pg_temp.como('00000000-0000-0000-0000-00000000000b');
do $$ begin
  if (select count(*) from "HubDedAI".fontes) <> 1 then raise exception 'membro deveria ver a fonte'; end if;
  update "HubDedAI".fontes set nome = 'hack';
  if exists (select 1 from "HubDedAI".fontes where nome = 'hack') then raise exception 'membro alterou fonte'; end if;
end $$;
reset role;
select pg_temp.como('00000000-0000-0000-0000-00000000000a');
do $$ begin
  begin
    update "HubDedAI".organizacoes set plano_id = 'empresa';
    raise exception 'admin mudou o plano';
  exception when raise_exception then
    if sqlerrm not like 'Só a DED AI%' then raise; end if;
  end;
  update "HubDedAI".organizacoes set razao_social = 'Padaria LTDA';   -- dados fiscais: pode
end $$;

-- 4. Link de credenciais: admin gera, cliente (anônimo) envia uma vez.
select "HubDedAI".criar_pedido_credenciais('10000000-0000-0000-0000-00000000000a', 'postgres', 'Banco do PDV', 'Acesso de leitura') as token \gset
reset role;
select pg_temp.como('', 'anon');
select set_config('teste.token', :'token', false);
do $$ declare pedido jsonb := "HubDedAI".ver_pedido_credenciais(current_setting('teste.token')); begin
  if pedido->>'organizacao' <> 'Padaria' then raise exception 'pedido errado'; end if;
  if jsonb_array_length(pedido->'campos') <> 3 then raise exception 'campos avançados apareceram'; end if;
end $$;
do $$ begin
  begin
    perform "HubDedAI".enviar_credenciais(current_setting('teste.token'), '{"host":"pdv.local"}');
    raise exception 'aceitou sem senha';
  exception when raise_exception then
    if sqlerrm not like 'Preencha:%' then raise; end if;
  end;
end $$;
select "HubDedAI".enviar_credenciais(:'token', '{"host":"pdv.local","password":"xyz"}');
do $$ begin
  if "HubDedAI".ver_pedido_credenciais(current_setting('teste.token'))->>'erro' not like 'As informações já foram enviadas%' then
    raise exception 'link não ficou de uso único'; end if;
  begin
    perform count(*) from "HubDedAI".fontes;
    raise exception 'anônimo leu fontes';
  exception when insufficient_privilege then null;
  end;
end $$;
reset role;
do $$ begin
  if (select config->>'port' from "HubDedAI".fontes where nome = 'Banco do PDV') <> '5432' then raise exception 'default não aplicado'; end if;
end $$;

-- 5. Conexão: limite do plano (teste = 2) e executar.
insert into "HubDedAI".destinos (id, organizacao_id, nome, conector, config)
  values ('20000000-0000-0000-0000-00000000000a', '10000000-0000-0000-0000-00000000000a', 'Lake', 'lakehouse', '{"uri":"./x"}');
select pg_temp.como('00000000-0000-0000-0000-00000000000a');
insert into "HubDedAI".conexoes (organizacao_id, nome, fonte_id, destino_id)
  values ('10000000-0000-0000-0000-00000000000a', 'c1', :'fonte', '20000000-0000-0000-0000-00000000000a'),
         ('10000000-0000-0000-0000-00000000000a', 'c2', :'fonte', '20000000-0000-0000-0000-00000000000a');
do $$ begin
  begin
    insert into "HubDedAI".conexoes (organizacao_id, nome, fonte_id, destino_id)
    values ('10000000-0000-0000-0000-00000000000a', 'c3', (select id from "HubDedAI".fontes limit 1), '20000000-0000-0000-0000-00000000000a');
    raise exception 'passou do limite do plano';
  exception when check_violation then
    if sqlerrm not like 'O plano permite 2%' then raise; end if;
  end;
end $$;
select "HubDedAI".executar_conexao((select id from "HubDedAI".conexoes where nome = 'c1')) as exec1 \gset
select "HubDedAI".executar_conexao((select id from "HubDedAI".conexoes where nome = 'c1')) as exec2 \gset
select set_config('teste.e1', :'exec1', false), set_config('teste.e2', :'exec2', false);
do $$ begin
  if current_setting('teste.e1') <> current_setting('teste.e2') then raise exception 'duas execuções simultâneas da mesma conexão'; end if;
  if (select count(*) from "HubDedAI".auditoria where acao = 'conexoes.insert') <> 2 then raise exception 'auditoria'; end if;
end $$;
reset role;

-- 6. Super admin vê tudo e muda o plano.
select pg_temp.como('00000000-0000-0000-0000-000000000001');
update "HubDedAI".organizacoes set plano_id = 'empresa', status = 'ativa' where nome = 'Padaria';
do $$ begin
  if (select count(*) from "HubDedAI".organizacoes) <> 2 then raise exception 'super não vê todas'; end if;
end $$;
reset role;
select 'RLS: todos os testes passaram' as resultado;

-- 7. ALERTAS: falha → alerta para os membros; falha repetida não; recuperação sim.
create or replace function pg_temp.terminar(st text, msg text default '') returns void language plpgsql as $$
declare e uuid;
begin
  insert into "HubDedAI".execucoes (conexao_id, organizacao_id, status)
  select id, organizacao_id, 'executando' from "HubDedAI".conexoes where nome = 'c1' returning id into e;
  update "HubDedAI".execucoes set status = st, erro = msg, linhas = 1234, finalizada_em = clock_timestamp() where id = e;
end $$;
update "HubDedAI".execucoes set status = 'cancelada' where status in ('pendente','executando');
select pg_temp.terminar('falhou', 'senha recusada');
select pg_temp.terminar('falhou', 'senha recusada de novo');
do $$ begin
  if (select count(*) from "HubDedAI".notificacoes where tipo = 'falha') <> 2 then raise exception 'falha deveria alertar admin e membro uma vez'; end if;
  if (select corpo from "HubDedAI".notificacoes limit 1) not like 'Padaria · senha recusada' then raise exception 'corpo do alerta'; end if;
end $$;
select pg_temp.terminar('ok');
do $$ begin
  if (select count(*) from "HubDedAI".notificacoes where tipo = 'recuperacao') <> 2 then raise exception 'recuperação deveria alertar'; end if;
  if (select titulo from "HubDedAI".notificacoes where tipo = 'recuperacao' limit 1) <> 'Voltou a funcionar: c1' then raise exception 'título'; end if;
end $$;

-- 8. Cada um vê só os próprios alertas e aparelhos.
select pg_temp.como('00000000-0000-0000-0000-00000000000b');
do $$ begin
  if (select count(*) from "HubDedAI".notificacoes) <> 2 then raise exception 'membro deveria ver só os 2 dele'; end if;
  if "HubDedAI".marcar_lidas() <> 2 then raise exception 'marcar_lidas'; end if;
  perform "HubDedAI".registrar_aparelho('ExponentPushToken[membro]', 'android', 'Moto G');
  begin
    insert into "HubDedAI".notificacoes (user_id, tipo, titulo) values (auth.uid(), 'aviso', 'falso');
    raise exception 'membro não pode criar notificação';
  exception when insufficient_privilege then null; end;
  begin
    perform "HubDedAI".registrar_aparelho('qualquer coisa', 'android');
    raise exception 'token inválido aceito';
  exception when raise_exception then
    if sqlerrm not like 'Token de push inválido%' then raise; end if;
  end;
end $$;
reset role;
select pg_temp.como('00000000-0000-0000-0000-00000000000a');
do $$ begin
  if (select count(*) from "HubDedAI".notificacoes where lida_em is null) <> 2 then raise exception 'lidas do membro afetaram o admin'; end if;
  if (select count(*) from "HubDedAI".aparelhos) <> 0 then raise exception 'admin viu aparelho do membro'; end if;
  -- mesmo celular, outra conta: o token passa para quem entrou por último
  perform "HubDedAI".registrar_aparelho('ExponentPushToken[membro]', 'ios', 'iPhone');
  if (select count(*) from "HubDedAI".aparelhos) <> 1 then raise exception 'token não passou para o admin'; end if;
  -- admin desliga alertas de falha
  insert into "HubDedAI".preferencias_alerta (user_id, falhas) values (auth.uid(), false)
  on conflict (user_id) do update set falhas = false;
end $$;
reset role;
select pg_temp.como('00000000-0000-0000-0000-000000000001');
insert into "HubDedAI".preferencias_alerta (user_id, todas_organizacoes) values (auth.uid(), true);
reset role;
select pg_temp.terminar('falhou', 'disco cheio');
do $$ begin
  if (select count(*) from "HubDedAI".notificacoes where corpo like '%disco cheio') <> 2 then
    raise exception 'esperado: membro + super admin (admin desligou falhas)'; end if;
  if exists (select 1 from "HubDedAI".notificacoes n join auth.users u on u.id = n.user_id
              where n.corpo like '%disco cheio' and u.email = 'admin@padaria.com') then raise exception 'admin recebeu'; end if;
end $$;
select 'ALERTAS: todos os testes passaram' as resultado;

-- 9. UMA CONTA, UM SISTEMA: conta do Obras não entra no Hub (simula as tabelas do Obras).
create table if not exists public.membros (user_id uuid);
create table if not exists public.super_admins (user_id uuid);
insert into auth.users (id, email) values ('00000000-0000-0000-0000-0000000000d1', 'mestre@construtora.com');
insert into public.membros values ('00000000-0000-0000-0000-0000000000d1');
insert into public.membros values ('00000000-0000-0000-0000-000000000001');  -- equipe DED AI também no Obras
select pg_temp.como('00000000-0000-0000-0000-00000000000a');
do $$ begin
  begin
    perform "HubDedAI".convidar('10000000-0000-0000-0000-00000000000a', 'Mestre@Construtora.com', 'qa');
    raise exception 'convite de conta do Obras deveria ser recusado';
  exception when raise_exception then
    if sqlerrm not like 'Este e-mail já tem conta no Obras%' then raise; end if;
  end;
  if not "HubDedAI".tem_acesso_hub() then raise exception 'admin do Hub deveria ter acesso'; end if;
end $$;
reset role;
do $$ begin
  begin
    insert into "HubDedAI".membros (organizacao_id, user_id, papel)
    values ('10000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-0000000000d1', 'qa');
    raise exception 'gatilho deveria barrar conta do Obras';
  exception when check_violation then null;
  end;
  -- equipe DED AI pode estar nos dois
  insert into "HubDedAI".membros (organizacao_id, user_id, papel)
  values ('10000000-0000-0000-0000-00000000000c', '00000000-0000-0000-0000-000000000001', 'admin');
end $$;
select pg_temp.como('00000000-0000-0000-0000-0000000000d1');
do $$ begin
  if "HubDedAI".tem_acesso_hub() then raise exception 'conta do Obras não pode ter acesso ao Hub'; end if;
end $$;
reset role;
select pg_temp.como('00000000-0000-0000-0000-000000000001');
do $$ begin
  if not "HubDedAI".tem_acesso_hub() then raise exception 'equipe DED AI deveria ter acesso'; end if;
end $$;
reset role;
drop table public.membros;
drop table public.super_admins;
select 'UMA CONTA, UM SISTEMA: todos os testes passaram' as resultado;

-- 10. PROCESSOS: conexão vira DAG; painel roda e pausa; Airflow (hub_pipeline) abre, etapas e fecha.
reset role;
update "HubDedAI".execucoes set status = 'cancelada' where status in ('pendente','executando');
do $$ declare c uuid; p "HubDedAI".processos; begin
  select id into c from "HubDedAI".conexoes where nome = 'c1';
  select * into p from "HubDedAI".processos where conexao_id = c;
  if p.id is null then raise exception 'conexão sem processo'; end if;
  if p.dag_id <> 'hub_' || left(replace(c::text, '-', ''), 12) then raise exception 'dag_id errado: %', p.dag_id; end if;
  if p.etapas <> '{ingest,refine,entrega}' then raise exception 'etapas erradas: %', p.etapas; end if;
  if (select slug from "HubDedAI".organizacoes where nome = 'Padaria') not like 'padaria\_%' then raise exception 'slug da organização'; end if;
  if (select count(*) from "HubDedAI".processos where tipo = 'publico') < 5 then raise exception 'processos públicos'; end if;
end $$;
-- membro não pausa; admin pausa (vira conexão inativa) e retoma
select pg_temp.como('00000000-0000-0000-0000-00000000000b');
do $$ begin
  if (select count(*) from "HubDedAI".processos) <> 2 then raise exception 'membro deveria ver os 2 processos da Padaria (e nenhum público): %', (select count(*) from "HubDedAI".processos); end if;
  begin
    perform "HubDedAI".pausar_processo((select id from "HubDedAI".processos where nome = 'c1'), true);
    raise exception 'membro pausou';
  exception when raise_exception then if sqlerrm <> 'Sem permissão.' then raise; end if; end;
end $$;
reset role;
select pg_temp.como('00000000-0000-0000-0000-00000000000a');
do $$ begin
  perform "HubDedAI".pausar_processo((select id from "HubDedAI".processos where nome = 'c1'), true);
  if (select ativa from "HubDedAI".conexoes where nome = 'c1') then raise exception 'pausar não desativou a conexão'; end if;
  if not (select pausado from "HubDedAI".processos where nome = 'c1') then raise exception 'processo não pausou'; end if;
  perform "HubDedAI".pausar_processo((select id from "HubDedAI".processos where nome = 'c1'), false);
  begin
    perform "HubDedAI".rodar_processo((select id from "HubDedAI".processos where dag_id = 'dlh_aneel_tarifas'));
    raise exception 'cliente rodou fonte pública';
  exception when raise_exception then if sqlerrm not like 'Processo não encontrado%' and sqlerrm not like 'Só a equipe%' then raise; end if; end;
end $$;
select "HubDedAI".rodar_processo((select id from "HubDedAI".processos where nome = 'c1')) as exec_p \gset
reset role;

-- Airflow: só dispara DAG já montada; reivindica uma vez; abre, etapas, fecha.
set role hub_pipeline;
do $$ declare r record; n int; begin
  if (select count(*) from "HubDedAI".pipeline_reivindicar()) <> 0 then raise exception 'disparou DAG que o Airflow ainda não montou'; end if;
  n := "HubDedAI".pipeline_visto(array(select dag_id from "HubDedAI".pipeline_processos()));
  if n < 7 then raise exception 'pipeline_visto: %', n; end if;
  select * into r from "HubDedAI".pipeline_reivindicar();
  if r.dag_run_id <> 'hub__' || r.execucao_id then raise exception 'run id'; end if;
  if (select count(*) from "HubDedAI".pipeline_reivindicar()) <> 0 then raise exception 'reivindicou duas vezes'; end if;
  perform set_config('teste.dag', r.dag_id, false);
  perform set_config('teste.run', r.dag_run_id, false);
  begin
    insert into "HubDedAI".execucoes (processo_id) values (null);
    raise exception 'hub_pipeline inseriu execução direto';
  exception when insufficient_privilege then null; end;
end $$;
select "HubDedAI".pipeline_abrir(current_setting('teste.dag'), current_setting('teste.run'), :'exec_p'::uuid, 'manual') as aberta \gset
do $$ declare a jsonb := current_setting('teste.aberta', true)::jsonb; begin null; end $$;
select "HubDedAI".pipeline_etapa(:'exec_p'::uuid, 'ingest', 'executando', '{"job_id":"job-1"}');
select "HubDedAI".pipeline_etapa(:'exec_p'::uuid, 'ingest', 'ok', '{"linhas": 10, "bytes": 99, "log": "lidas 10 linhas"}');
select "HubDedAI".pipeline_etapa(:'exec_p'::uuid, 'ingest', 'executando', '{}');  -- callback atrasado do Airflow
select "HubDedAI".pipeline_etapa(:'exec_p'::uuid, 'refine', 'falhou', '{"erro": "schema mudou"}');
select "HubDedAI".pipeline_fechar(:'exec_p'::uuid) as fim \gset
reset role;
do $$ declare e "HubDedAI".execucoes; begin
  select * into e from "HubDedAI".execucoes where id = current_setting('teste.exec', true)::uuid;
end $$;
select status, erro like 'refine: schema mudou%' as erro_ok, linhas from "HubDedAI".execucoes where id = :'exec_p' \gset r_
do $$ begin
  if current_setting('teste.x', true) is not null then null; end if;
end $$;
\if :r_erro_ok
\else
  select 1/0 as erro_execucao_sem_motivo;
\endif
select (select status from "HubDedAI".execucao_etapas where execucao_id = :'exec_p' and etapa = 'ingest') = 'ok' as ingest_ok,
       (select status from "HubDedAI".execucao_etapas where execucao_id = :'exec_p' and etapa = 'entrega') = 'pulada' as entrega_pulada,
       :'r_status' = 'falhou' and :'r_linhas' = '10' as fechou_ok \gset
\if :ingest_ok
\else
  select 1/0 as ingest_voltou_para_executando;
\endif
\if :entrega_pulada
\else
  select 1/0 as entrega_deveria_ser_pulada;
\endif
\if :fechou_ok
\else
  select 1/0 as fechar_errado;
\endif
-- agenda do Airflow sem execução pedida: abrir cria uma; reabrir o mesmo run não duplica
set role hub_pipeline;
select ("HubDedAI".pipeline_abrir(current_setting('teste.dag'), 'scheduled__1', null, 'agenda'))->>'id' as a1 \gset
select ("HubDedAI".pipeline_abrir(current_setting('teste.dag'), 'scheduled__1', null, 'agenda'))->>'id' as a2 \gset
select "HubDedAI".pipeline_fechar(:'a1'::uuid, 'ok');
reset role;
select :'a1' = :'a2' as mesmo_run \gset
\if :mesmo_run
\else
  select 1/0 as abrir_duplicou;
\endif
-- etapa de outra organização não aparece para a Outra
select pg_temp.como('00000000-0000-0000-0000-00000000000c');
do $$ begin
  if exists (select 1 from "HubDedAI".execucao_etapas) then raise exception 'etapas vazaram entre organizações'; end if;
end $$;
reset role;
select 'PROCESSOS: todos os testes passaram' as resultado;

-- 11. CRÉDITOS: plano renova, execução cobra, falha estorna, sem saldo bloqueia.
reset role;
select coalesce(sum(creditos) filter (where tipo = 'execucao'), 0) as cobrado,
       coalesce(sum(creditos) filter (where tipo = 'estorno'), 0) as estornado,
       coalesce(sum(creditos) filter (where tipo = 'plano'), 0) as plano
  from "HubDedAI".creditos_movimentos where organizacao_id = '10000000-0000-0000-0000-00000000000a' \gset
select (:'plano'::numeric = 100 and :'cobrado'::numeric < 0 and :'estornado'::numeric = -(:'cobrado'::numeric)
        or (select count(*) from "HubDedAI".execucoes where organizacao_id = '10000000-0000-0000-0000-00000000000a' and status = 'ok' and custo_creditos > 0) > 0) as creditos_ok \gset
\if :creditos_ok
\else
  select 1/0 as cobranca_ou_estorno_errado;
\endif
select pg_temp.como('00000000-0000-0000-0000-00000000000a');
do $$ declare r jsonb; custo numeric; begin
  r := "HubDedAI".creditos_resumo('10000000-0000-0000-0000-00000000000a');
  if (r->>'creditos_mensais')::numeric <> (select p.creditos_mensais from "HubDedAI".planos p join "HubDedAI".organizacoes o on o.plano_id = p.id
      where o.id = '10000000-0000-0000-0000-00000000000a') or (r->>'saldo')::numeric < 0 then raise exception 'resumo: %', r; end if;
  select creditos into custo from "HubDedAI".custos_conexoes('10000000-0000-0000-0000-00000000000a')
   where conexao_id = (select id from "HubDedAI".conexoes where nome = 'c1');
  if custo <> 3 then raise exception 'custo esperado 2 (banco) + 1 (entrega) = 3, veio %', custo; end if;
  begin
    perform "HubDedAI".adicionar_creditos('10000000-0000-0000-0000-00000000000a', 1000);
    raise exception 'cliente se deu créditos';
  exception when raise_exception then if sqlerrm not like 'Só a DED AI%' then raise; end if; end;
  begin
    insert into "HubDedAI".creditos_movimentos (organizacao_id, tipo, creditos) values ('10000000-0000-0000-0000-00000000000a', 'bonus', 999);
    raise exception 'cliente inseriu no extrato';
  exception when insufficient_privilege then null; end;
  if exists (select 1 from "HubDedAI".creditos_movimentos where organizacao_id <> '10000000-0000-0000-0000-00000000000a') then
    raise exception 'extrato de outra organização visível'; end if;
end $$;
reset role;
-- zera o saldo: painel recebe erro; agenda nasce "falhou" sem cobrar
insert into "HubDedAI".creditos_movimentos (organizacao_id, tipo, creditos, descricao)
select '10000000-0000-0000-0000-00000000000a', 'ajuste', -"HubDedAI".saldo_creditos('10000000-0000-0000-0000-00000000000a'), 'teste';
update "HubDedAI".execucoes set status = 'cancelada' where status in ('pendente','executando');
select pg_temp.como('00000000-0000-0000-0000-00000000000a');
do $$ begin
  perform "HubDedAI".executar_conexao((select id from "HubDedAI".conexoes where nome = 'c1'));
  raise exception 'executou sem créditos';
exception when raise_exception then if sqlerrm not like 'Créditos insuficientes%' then raise; end if;
end $$;
reset role;
select set_config('request.jwt.claims', '', false);  -- agenda/Airflow: sem usuário
insert into "HubDedAI".execucoes (conexao_id, organizacao_id, gatilho)
select id, organizacao_id, 'agenda' from "HubDedAI".conexoes where nome = 'c1' returning status = 'falhou' and custo_creditos = 0 as bloqueou \gset
\if :bloqueou
\else
  select 1/0 as agenda_sem_credito_deveria_falhar;
\endif
-- super admin recarrega; execução cobra; cancelar estorna
select pg_temp.como('00000000-0000-0000-0000-000000000001');
select "HubDedAI".adicionar_creditos('10000000-0000-0000-0000-00000000000a', 10, 'compra', 'Pacote teste') as saldo1 \gset
reset role;
select pg_temp.como('00000000-0000-0000-0000-00000000000a');
select "HubDedAI".executar_conexao((select id from "HubDedAI".conexoes where nome = 'c1')) as e_cobrada \gset
select "HubDedAI".cancelar_execucao(:'e_cobrada');
select ("HubDedAI".creditos_resumo('10000000-0000-0000-0000-00000000000a'))->>'saldo' as saldo2 \gset
reset role;
select :'saldo1'::numeric = 10 and :'saldo2'::numeric = 10 as estornou \gset
\if :estornou
\else
  select 1/0 as cancelar_nao_estornou;
\endif
select 'CRÉDITOS: todos os testes passaram' as resultado;

-- 12. HIERARQUIA: admin > tech_lead > desenvolvedor > qa.
reset role;
select set_config('request.jwt.claims', '', false);
update "HubDedAI".execucoes set status = 'cancelada' where status in ('pendente','executando');
insert into "HubDedAI".creditos_movimentos (organizacao_id, tipo, creditos) values ('10000000-0000-0000-0000-00000000000a', 'bonus', 100);
insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000000e1', 'lider@padaria.com'), ('00000000-0000-0000-0000-0000000000e2', 'dev@padaria.com');
insert into "HubDedAI".membros (organizacao_id, user_id, papel) values
  ('10000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-0000000000e1', 'tech_lead'),
  ('10000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-0000000000e2', 'desenvolvedor');
do $$ begin
  begin
    insert into "HubDedAI".membros (organizacao_id, user_id, papel) values ('10000000-0000-0000-0000-00000000000c', '00000000-0000-0000-0000-0000000000e2', 'membro');
    raise exception 'papel membro ainda aceito';
  exception when check_violation then null; end;
end $$;
-- QA: vê, roda e cancela; não edita, não apaga, não pausa, não convida
select pg_temp.como('00000000-0000-0000-0000-00000000000b');
do $$ declare e uuid; begin
  e := "HubDedAI".executar_conexao((select id from "HubDedAI".conexoes where nome = 'c1'));
  perform "HubDedAI".cancelar_execucao(e);
  update "HubDedAI".conexoes set nome = 'qa mudou' where nome = 'c1';
  if exists (select 1 from "HubDedAI".conexoes where nome = 'qa mudou') then raise exception 'QA editou conexão'; end if;
  begin perform "HubDedAI".convidar('10000000-0000-0000-0000-00000000000a', 'x@padaria.com', 'qa'); raise exception 'QA convidou';
  exception when raise_exception then if sqlerrm <> 'Sem permissão.' then raise; end if; end;
  begin perform "HubDedAI".salvar_fonte(null, '10000000-0000-0000-0000-00000000000a', 'X', 'postgres', '{}', '{}'); raise exception 'QA criou fonte';
  exception when raise_exception then if sqlerrm <> 'Sem permissão.' then raise; end if; end;
end $$;
reset role;
-- Desenvolvedor: cria e edita, roda; não apaga, não pausa, não convida
select pg_temp.como('00000000-0000-0000-0000-0000000000e2');
do $$ declare f uuid; n int; begin
  f := "HubDedAI".salvar_fonte(null, '10000000-0000-0000-0000-00000000000a', 'Planilha dev', 'postgres', '{"host":"h"}', '{"password":"p"}');
  update "HubDedAI".conexoes set nome = 'c1 dev' where nome = 'c1';
  if not exists (select 1 from "HubDedAI".conexoes where nome = 'c1 dev') then raise exception 'dev não editou'; end if;
  update "HubDedAI".conexoes set nome = 'c1' where nome = 'c1 dev';
  delete from "HubDedAI".fontes where id = f;
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'dev apagou fonte'; end if;
  begin perform "HubDedAI".pausar_processo((select id from "HubDedAI".processos where nome = 'c1'), true); raise exception 'dev pausou';
  exception when raise_exception then if sqlerrm <> 'Sem permissão.' then raise; end if; end;
  begin perform "HubDedAI".convidar('10000000-0000-0000-0000-00000000000a', 'y@padaria.com', 'qa'); raise exception 'dev convidou';
  exception when raise_exception then if sqlerrm <> 'Sem permissão.' then raise; end if; end;
  if exists (select 1 from "HubDedAI".creditos_movimentos) then raise exception 'dev vê o extrato de créditos'; end if;
end $$;
reset role;
-- Tech lead: apaga, pausa, convida dev/QA; não convida admin, não mexe em admin
select pg_temp.como('00000000-0000-0000-0000-0000000000e1');
do $$ declare n int; begin
  delete from "HubDedAI".fontes where nome = 'Planilha dev';
  get diagnostics n = row_count;
  if n <> 1 then raise exception 'tech lead não apagou'; end if;
  perform "HubDedAI".pausar_processo((select id from "HubDedAI".processos where nome = 'c1'), true);
  perform "HubDedAI".pausar_processo((select id from "HubDedAI".processos where nome = 'c1'), false);
  perform "HubDedAI".convidar('10000000-0000-0000-0000-00000000000a', 'novo.dev@padaria.com', 'desenvolvedor');
  begin perform "HubDedAI".convidar('10000000-0000-0000-0000-00000000000a', 'chefe@padaria.com', 'admin'); raise exception 'tech lead convidou admin';
  exception when raise_exception then if sqlerrm <> 'Sem permissão.' then raise; end if; end;
  update "HubDedAI".membros set papel = 'qa' where papel = 'admin';
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'tech lead rebaixou admin'; end if;
  update "HubDedAI".membros set papel = 'qa' where user_id = '00000000-0000-0000-0000-0000000000e2';
  get diagnostics n = row_count;
  if n <> 1 then raise exception 'tech lead não mudou o dev para QA'; end if;
  if not exists (select 1 from "HubDedAI".creditos_movimentos) then raise exception 'tech lead não vê o extrato'; end if;
end $$;
reset role;
select 'HIERARQUIA: todos os testes passaram' as resultado;

-- 13. PLANOS e EDIÇÃO: Tech lead só no Premium/Enterprise; instalação própria sem créditos e com 1 organização.
reset role;
select set_config('request.jwt.claims', '', false);
do $$ begin
  begin
    insert into "HubDedAI".membros (organizacao_id, user_id, papel) values
      ('10000000-0000-0000-0000-00000000000c', '00000000-0000-0000-0000-0000000000e1', 'tech_lead');
    raise exception 'tech lead aceito no plano teste';
  exception when check_violation then null; end;
end $$;
select (select count(*) from jsonb_array_elements("HubDedAI".planos_publicos())) = 4 as quatro_planos \gset
\if :quatro_planos
\else
  select 1/0 as planos_publicos_errado;
\endif
begin;
insert into "HubDedAI".config (chave, valor) values ('edicao', '"community"');
do $$ begin
  begin
    insert into "HubDedAI".organizacoes (nome) values ('Segunda');
    raise exception 'community aceitou outra organização';
  exception when check_violation then null; end;
end $$;
delete from "HubDedAI".organizacoes where id <> '10000000-0000-0000-0000-00000000000a';
delete from "HubDedAI".organizacoes;
insert into "HubDedAI".organizacoes (id, nome) values ('10000000-0000-0000-0000-0000000000f1', 'Minha empresa');
select plano_id = 'community' and status = 'ativa' and (recursos->>'sem_creditos')::boolean as org_community
  from "HubDedAI".organizacoes \gset
\if :org_community
\else
  select 1/0 as org_nao_virou_community;
\endif
select "HubDedAI".orquestrador_padrao() = 'worker' as worker_padrao \gset
\if :worker_padrao
\else
  select 1/0 as orquestrador_errado;
\endif
rollback;
select 'PLANOS: todos os testes passaram' as resultado;

-- 14. LIMITES DA COMMUNITY: até 5 usuários e 10 conexões por instalação.
begin;
insert into "HubDedAI".config (chave, valor) values ('edicao', '"community"');
delete from "HubDedAI".organizacoes;
insert into "HubDedAI".organizacoes (id, nome) values ('10000000-0000-0000-0000-0000000000f1', 'Minha empresa');
insert into auth.users (id, email)
  select ('00000000-0000-0000-0000-0000000001' || lpad(i::text, 2, '0'))::uuid, 'u' || i || '@empresa.com'
  from generate_series(1, 6) i;
insert into "HubDedAI".membros (organizacao_id, user_id, papel)
  select '10000000-0000-0000-0000-0000000000f1', ('00000000-0000-0000-0000-0000000001' || lpad(i::text, 2, '0'))::uuid,
         case when i = 1 then 'admin' else 'desenvolvedor' end
  from generate_series(1, 5) i;
do $$ begin
  begin
    insert into "HubDedAI".membros (organizacao_id, user_id, papel)
      values ('10000000-0000-0000-0000-0000000000f1', '00000000-0000-0000-0000-000000000106', 'qa');
    raise exception 'community aceitou o 6º usuário';
  exception when check_violation then
    if sqlerrm not like 'A versão Community permite até 5 usuários%' then raise; end if;
  end;
end $$;
-- convidar também barra antes de criar a tarefa
select pg_temp.como('00000000-0000-0000-0000-000000000101');
do $$ begin
  begin
    perform "HubDedAI".convidar('10000000-0000-0000-0000-0000000000f1', 'novo@empresa.com', 'qa');
    raise exception 'convite passou do limite';
  exception when check_violation then null; end;
end $$;
reset role;
select (select limite_conexoes = 10 and limite_usuarios = 5 from "HubDedAI".planos where id = 'community')
   and (select bool_and(limite_usuarios is null) from "HubDedAI".planos where id <> 'community') as limites_ok \gset
\if :limites_ok
\else
  select 1/0 as limites_community_errados;
\endif
rollback;
select 'LIMITES COMMUNITY: todos os testes passaram' as resultado;

-- 15. FRESCOR: execução ok copia o dado mais recente de cada stream; sem dado novo, mantém o último.
reset role;
select set_config('request.jwt.claims', '', false);
begin;
insert into "HubDedAI".execucoes (conexao_id, organizacao_id, status, estatisticas)
select id, organizacao_id, 'ok', jsonb_build_object('ingest', jsonb_build_object(
  'vendas', jsonb_build_object('linhas', 10, 'frescor', jsonb_build_object('coluna', 'updated_at', 'metodo', 'coluna',
            'dado_mais_recente', '2026-12-20T10:00:00Z', 'lido_em', '2026-12-24T10:00:00Z')),
  'clientes', jsonb_build_object('linhas', 3, 'frescor', jsonb_build_object('coluna', null, 'metodo', 'leitura',
            'dado_mais_recente', null, 'lido_em', '2026-12-24T10:00:00Z'))))
from "HubDedAI".conexoes where nome = 'c1';
insert into "HubDedAI".execucoes (conexao_id, organizacao_id, status, estatisticas)
select id, organizacao_id, 'ok', jsonb_build_object('vendas', jsonb_build_object('linhas', 0,
  'frescor', jsonb_build_object('coluna', 'updated_at', 'metodo', 'leitura', 'dado_mais_recente', null, 'lido_em', '2026-12-25T10:00:00Z')))
from "HubDedAI".conexoes where nome = 'c1';
select (select dado_mais_recente = '2026-12-20T10:00:00Z' and metodo = 'coluna' and lido_em = '2026-12-25T10:00:00Z'
          from "HubDedAI".frescor where stream = 'vendas')
   and (select metodo = 'leitura' and dado_mais_recente is null from "HubDedAI".frescor where stream = 'clientes') as frescor_ok \gset
\if :frescor_ok
\else
  select 1/0 as frescor_errado;
\endif
select pg_temp.como('00000000-0000-0000-0000-00000000000c');
select (select count(*) from "HubDedAI".frescor) = 0 as frescor_isolado \gset
\if :frescor_isolado
\else
  select 1/0 as frescor_vazou_para_outra_org;
\endif
select pg_temp.como('00000000-0000-0000-0000-00000000000a');
select (select count(*) from "HubDedAI".frescor) = 2 as frescor_visivel \gset
\if :frescor_visivel
\else
  select 1/0 as frescor_nao_visivel_para_a_org;
\endif
reset role;
rollback;
select 'FRESCOR: todos os testes passaram' as resultado;

-- 16. CADASTRO: conta criada pelo Hub ganha organização de teste e aceite dos termos.
reset role;
select set_config('request.jwt.claims', '', false);
begin;
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-000000000201', 'dona@lojax.com', '{"sistema": "hub", "empresa": "Loja X", "nome": "Dona", "termos": "1.0"}'),
  ('00000000-0000-0000-0000-000000000202', 'obra@construtora.com', '{"sistema": "obras", "empresa": "Construtora"}'),
  ('00000000-0000-0000-0000-000000000203', 'sem@empresa.com', '{"sistema": "hub"}');
select (select count(*) = 1 from "HubDedAI".organizacoes o join "HubDedAI".membros m on m.organizacao_id = o.id
          where m.user_id = '00000000-0000-0000-0000-000000000201' and o.nome = 'Loja X' and o.plano_id = 'teste'
            and o.status = 'teste' and o.teste_ate = current_date + 14 and m.papel = 'admin' and m.email = 'dona@lojax.com')
   and (select count(*) = 3 from "HubDedAI".aceites_termos where user_id = '00000000-0000-0000-0000-000000000201')
   and not exists (select 1 from "HubDedAI".membros where user_id in ('00000000-0000-0000-0000-000000000202', '00000000-0000-0000-0000-000000000203'))
   as cadastro_ok \gset
\if :cadastro_ok
\else
  select 1/0 as cadastro_errado;
\endif
-- quem se cadastrou tem acesso ao Hub e vê só a própria organização
select pg_temp.como('00000000-0000-0000-0000-000000000201');
select "HubDedAI".tem_acesso_hub() and (select count(*) = 1 from "HubDedAI".organizacoes) as cadastro_acesso \gset
\if :cadastro_acesso
\else
  select 1/0 as cadastro_sem_acesso;
\endif
reset role;
select set_config('request.jwt.claims', '', false);
-- na instalação própria o gatilho não cria nada
insert into "HubDedAI".config (chave, valor) values ('edicao', '"community"') on conflict (chave) do update set valor = excluded.valor;
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-000000000204', 'outra@loja.com', '{"sistema": "hub", "empresa": "Outra"}');
select not exists (select 1 from "HubDedAI".membros where user_id = '00000000-0000-0000-0000-000000000204') as cadastro_proprio_ok \gset
\if :cadastro_proprio_ok
\else
  select 1/0 as cadastro_na_instalacao_propria;
\endif
rollback;
select 'CADASTRO: todos os testes passaram' as resultado;
