-- =====================================================================================
-- DED AI Hub · schema_frescor.sql
-- Frescor dos dados: para cada conexão e stream, a data do registro mais recente que veio da
-- fonte (coluna de atualização, cursor do incremental ou data do fato). O ingest (nuvem) e o
-- worker (Community) medem durante a leitura (backend/src/hub/engine/frescor.py) e gravam em
-- estatisticas.<stream>.frescor; ao terminar com sucesso, o banco copia para esta tabela.
-- Sem dado novo (incremental sem linhas), fica o último registro conhecido.
-- =====================================================================================

create table if not exists "HubDedAI".frescor (
  conexao_id         uuid not null references "HubDedAI".conexoes(id) on delete cascade,
  organizacao_id     uuid not null references "HubDedAI".organizacoes(id) on delete cascade,
  stream             text not null,
  coluna             text,                                -- coluna usada (null = sem data na fonte)
  metodo             text not null default 'leitura' check (metodo in ('cursor','coluna','leitura')),
  dado_mais_recente  timestamptz,                         -- registro mais recente da fonte
  lido_em            timestamptz not null,                -- quando o Hub leu
  execucao_id        uuid,
  primary key (conexao_id, stream)
);
create index if not exists frescor_org on "HubDedAI".frescor (organizacao_id);

alter table "HubDedAI".frescor enable row level security;
drop policy if exists frescor_ler on "HubDedAI".frescor;
create policy frescor_ler on "HubDedAI".frescor for select to authenticated
  using ("HubDedAI".pode_ver(organizacao_id));
grant select on "HubDedAI".frescor to authenticated;

create or replace function "HubDedAI".registrar_frescor() returns trigger
language plpgsql security definer set search_path = "HubDedAI", public as $$
declare est jsonb := coalesce(new.estatisticas, '{}'); k text; v jsonb; f jsonb;
begin
  if new.status <> 'ok' or (tg_op = 'UPDATE' and old.status = 'ok') then return new; end if;
  if est ? 'ingest' then est := est->'ingest'; end if;          -- nuvem: estatísticas por etapa
  for k, v in select * from jsonb_each(est) loop
    continue when jsonb_typeof(v) <> 'object' or not (v ? 'frescor') or jsonb_typeof(v->'frescor') <> 'object';
    f := v->'frescor';
    insert into "HubDedAI".frescor as fr (conexao_id, organizacao_id, stream, coluna, metodo, dado_mais_recente, lido_em, execucao_id)
    values (new.conexao_id, new.organizacao_id, k, f->>'coluna', coalesce(f->>'metodo', 'leitura'),
            nullif(f->>'dado_mais_recente', '')::timestamptz, coalesce(nullif(f->>'lido_em', '')::timestamptz, now()), new.id)
    on conflict (conexao_id, stream) do update set
      coluna            = coalesce(excluded.coluna, fr.coluna),
      metodo            = case when excluded.dado_mais_recente is null then fr.metodo else excluded.metodo end,
      dado_mais_recente = case when excluded.dado_mais_recente is null then fr.dado_mais_recente
                               else greatest(excluded.dado_mais_recente,
                                             case when excluded.metodo = fr.metodo and excluded.coluna is not distinct from fr.coluna
                                                  then fr.dado_mais_recente end) end,
      lido_em           = excluded.lido_em,
      execucao_id       = excluded.execucao_id;
  end loop;
  return new;
end $$;
revoke execute on function "HubDedAI".registrar_frescor() from public, anon, authenticated;
drop trigger if exists frescor on "HubDedAI".execucoes;
create trigger frescor after insert or update of status, estatisticas on "HubDedAI".execucoes
  for each row execute function "HubDedAI".registrar_frescor();
