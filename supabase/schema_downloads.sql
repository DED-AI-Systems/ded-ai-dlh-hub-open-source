-- =====================================================================================
-- DED AI Hub · schema_downloads.sql
-- Baixar os dados de uma execução pelo painel (CSV, Excel ou Parquet, link de 1 hora).
-- Quem pode: qualquer papel da organização que pode rodar execuções (inclusive QA).
-- O worker gera o arquivo (tarefa "baixar_dados") e devolve o link no resultado da tarefa.
-- Pode rodar de novo sem apagar dados.
-- =====================================================================================

set search_path = "HubDedAI", public, extensions;

alter table "HubDedAI".tarefas drop constraint if exists tarefas_tipo_check;
alter table "HubDedAI".tarefas add constraint tarefas_tipo_check check (tipo in (
  'testar_fonte','listar_streams','testar_destino','ia_gerar','ia_validar','convidar_usuario','baixar_dados'));

-- Mesma regra do schema_planos.sql, mais o download.
create or replace function "HubDedAI".pedir_tarefa(p_tipo text, p_alvo uuid, p_entrada jsonb default '{}')
returns uuid language plpgsql security definer set search_path = "HubDedAI", public as $$
declare org uuid; id_ uuid;
begin
  org := case p_tipo
    when 'testar_fonte'   then (select organizacao_id from "HubDedAI".fontes where id = p_alvo)
    when 'listar_streams' then (select organizacao_id from "HubDedAI".fontes where id = p_alvo)
    when 'testar_destino' then (select organizacao_id from "HubDedAI".destinos where id = p_alvo)
    when 'baixar_dados'   then (select organizacao_id from "HubDedAI".execucoes where id = p_alvo)
    else nullif(p_entrada->>'organizacao_id', '')::uuid end;
  if p_tipo in ('ia_gerar','ia_validar') then
    if not "HubDedAI".eh_super_admin() then raise exception 'Só a equipe DED AI usa o construtor.'; end if;
    if "HubDedAI".edicao() <> 'cloud'
       and not coalesce(("HubDedAI".licenca()->'recursos'->>'construtor_ia')::boolean, false) then
      raise exception 'O Construtor com IA faz parte dos planos Premium e Enterprise (hub.dedai.com.br/#precos).';
    end if;
  elsif p_tipo = 'baixar_dados' then
    if org is null or not "HubDedAI".pode_executar(org) then raise exception 'Sem permissão.'; end if;
    if (select status from "HubDedAI".execucoes where id = p_alvo) <> 'ok' then
      raise exception 'Só dá para baixar os dados de uma execução concluída.';
    end if;
    if coalesce(p_entrada->>'formato', 'csv') not in ('csv','xlsx','parquet') then raise exception 'Formato inválido.'; end if;
  elsif org is null or not "HubDedAI".pode_editar(org) then
    raise exception 'Sem permissão.';
  end if;
  insert into "HubDedAI".tarefas (organizacao_id, tipo, alvo_id, entrada) values (org, p_tipo, p_alvo, coalesce(p_entrada, '{}'))
  returning id into id_;
  return id_;
end $$;

notify pgrst, 'reload schema';
