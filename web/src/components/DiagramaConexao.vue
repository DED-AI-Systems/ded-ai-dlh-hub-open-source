<script setup>
// Diagrama interativo da conexão: fonte → tabelas → etapas → destino, com o andamento da execução
// atual (ou da última) e, ao clicar, os detalhes de cada parte, onde os dados ficam e o download.
import { computed, ref } from 'vue'
import ConectorIcone from './ConectorIcone.vue'
import BaixarDados from './BaixarDados.vue'
import { ETAPAS } from '../execucao.js'
import { fmt, POLITICAS } from '../supabase.js'
import { store } from '../store.js'
import { t as $t } from '../i18n.js'

const props = defineProps({
  conexao: { type: Object, required: true },
  fonte: { type: Object, required: true },
  destino: { type: Object, required: true },
  conectores: { type: Object, default: () => ({}) },
  execucao: { type: Object, default: null },     // em andamento, ou a última
  ultimaOk: { type: Object, default: null },
})
const sel = ref('destino')

const kFonte = computed(() => props.conectores[props.fonte.conector] || {})
const kDestino = computed(() => props.conectores[props.destino.conector] || {})
const streams = computed(() => (props.conexao.streams || []).filter(s => s.selected !== false))
const slug = (v) => (v || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')
const orgSlug = computed(() => store.org?.slug || slug(store.org?.nome))
const lakeDedAI = computed(() => props.destino.conector === 'dedai_lakehouse')
const viaWorker = computed(() => (props.execucao?.orquestrador || (store.nuvem ? 'airflow' : 'worker')) === 'worker')

// Estatística do stream em qualquer formato (worker: na raiz; Airflow: por etapa)
function est(e, nome) {
  const s = e?.estatisticas || {}
  return s[nome] || s.refine?.[nome] || s.entrega?.[nome] || s.ingest?.[nome] || null
}
// Frescor gravado pelo ingest/worker em estatisticas.<stream>.frescor
const frescorStream = (nome) => props.ultimaOk?.estatisticas?.ingest?.[nome]?.frescor || props.ultimaOk?.estatisticas?.[nome]?.frescor || null
function pii(nome) {
  const s = props.ultimaOk?.estatisticas || {}
  return (s[nome] || s.ingest?.[nome] || s.refine?.[nome] || {}).pii || {}
}

const passos = computed(() => {
  if (viaWorker.value) {
    return [
      { k: 'ingest', nome: $t('Leitura'), desc: $t('Busca só o que mudou na fonte (incremental) ou a tabela inteira.') },
      { k: 'lgpd', nome: 'LGPD', desc: $t('Detecta CPF, e-mail, telefone e nome e aplica a regra escolhida antes de gravar.') },
      { k: 'entrega', nome: $t('Gravação'), desc: $t('Grava no destino, com manifesto e histórico.') },
    ]
  }
  return [
    { k: 'ingest', nome: ETAPAS.ingest.nome, desc: $t('Busca os dados na fonte e guarda o arquivo original por execução.') },
    { k: 'lgpd', nome: 'LGPD', desc: $t('Dados pessoais detectados e tratados na leitura, antes de qualquer gravação.') },
    { k: 'refine', nome: ETAPAS.refine.nome, desc: $t('Grava em Parquet, uma pasta por dia, e registra a tabela para consulta em SQL.') },
    ...(lakeDedAI.value ? [] : [{ k: 'entrega', nome: ETAPAS.entrega.nome, desc: $t('Envia para {v0}.', { v0: (props.destino.nome) }) }]),
  ]
})
function statusPasso(k) {
  const e = props.execucao
  if (!e) return ''
  const ets = e.execucao_etapas || []
  const alvo = k === 'lgpd' ? 'ingest' : k
  const et = ets.find(x => x.etapa === alvo)
  if (et) return et.status
  if (viaWorker.value) return { executando: 'executando', ok: 'ok', falhou: 'falhou', pendente: 'pendente' }[e.status] || ''
  return e.status === 'ok' ? 'ok' : e.status === 'pendente' ? 'pendente' : ''
}
const rodando = computed(() => ['pendente', 'executando'].includes(props.execucao?.status))
const CLS = { ok: 'ok', falhou: 'erro', executando: 'info', pendente: 'aviso', pulada: '' }
const NOME = { ok: $t('Concluída'), falhou: $t('Falhou'), executando: $t('Em andamento'), pendente: $t('Aguardando'), pulada: $t('Pulada') }

// Onde os dados ficam
const onde = computed(() => {
  const d = props.destino, cfg = d.config || {}, cx = slug(props.conexao.nome)
  if (lakeDedAI.value) {
    return {
      titulo: $t('Lakehouse DED AI'),
      texto: $t('Os dados ficam na nuvem da DED AI, em arquivos Parquet (formato aberto, lido por Power BI, Python, Spark e Athena), uma pasta por dia. Cada execução acrescenta arquivos novos, sem apagar o histórico.'),
      caminho: (s) => `hub/${orgSlug.value}/${cx}/${slug(s)}/dt=AAAA-MM-DD/part-…parquet`,
      sql: (s) => `select * from hub_${orgSlug.value}.${slug(`${orgSlug.value}__${cx}__${s}`)} where dt = '…'`,
    }
  }
  if (d.conector === 'lakehouse') {
    return {
      titulo: $t('Seu lakehouse'),
      texto: $t('Arquivos Parquet em {v0}, uma pasta por dia, com um manifesto (_manifest.json) que descreve colunas, dados pessoais tratados, linhas e o SHA-256 de cada arquivo.', { v0: (cfg.uri || $t('seu bucket/pasta')) }),
      caminho: (s) => `${(cfg.uri || '').replace(/\/$/, '')}/${orgSlug.value}/${cx}/${slug(s)}/dt=AAAA-MM-DD/`,
      sql: cfg.glue_database ? (s) => `select * from ${cfg.glue_database}.${slug(`${orgSlug.value}__${cx}__${s}`)}` : null,
    }
  }
  const tabela = (s) => slug(`${cx}__${s}`)
  if (/postgres|sqlserver|oracle/.test(d.conector)) {
    const schema = cfg.schema || { postgres_destino: 'public', sqlserver_destino: 'dbo' }[d.conector] || cfg.username || ''
    const onde = d.conector === 'oracle_destino' ? $t('serviço {v0}', { v0: (cfg.service_name || '') }) : $t('banco {v0}', { v0: (cfg.database || '') })
    return {
      titulo: kDestino.value.titulo || $t('Seu banco de dados'),
      texto: $t('Uma tabela por tabela da fonte no {v0}, schema {v1}. O nome é <conexão>__<tabela>; colunas novas na fonte entram sozinhas e, no modo incremental, linhas com a mesma chave são atualizadas.', { v0: (onde), v1: (schema) }),
      caminho: (s) => (schema ? `${schema}.${tabela(s)}` : tabela(s)),
      sql: (s) => `select * from ${schema ? schema + '.' : ''}${tabela(s)}`,
    }
  }
  if (/mysql|sqlite/.test(d.conector)) {
    const base = d.conector === 'sqlite_destino' ? $t('arquivo {v0}', { v0: (cfg.path || '') }) : $t('banco {v0}', { v0: (cfg.database || '') })
    return {
      titulo: kDestino.value.titulo || $t('Seu banco de dados'),
      texto: $t('Uma tabela por tabela da fonte no {v0}. O nome é <conexão>__<tabela>; colunas novas na fonte entram sozinhas e, no modo incremental, linhas com a mesma chave são atualizadas.', { v0: (base) }),
      caminho: (s) => tabela(s),
      sql: (s) => `select * from ${tabela(s)}`,
    }
  }
  if (d.conector === 'mongodb_destino') {
    return {
      titulo: 'MongoDB',
      texto: $t('Uma coleção por tabela da fonte no banco {v0}. Cada linha vira um documento; com chave primária, o _id é a chave e rodar de novo atualiza em vez de duplicar.', { v0: (cfg.database || 'hub') }),
      caminho: (s) => `${cfg.database || 'hub'}.${tabela(s)}`,
      sql: (s) => `db.${tabela(s)}.find()`,
    }
  }
  if (d.conector === 'dynamodb_destino') {
    const px = cfg.prefix ?? 'hub_'
    return {
      titulo: $t('Amazon DynamoDB'),
      texto: $t('Uma tabela do DynamoDB por tabela da fonte, na região {v0}, com a chave hub_id (a chave primária da fonte). A tabela é criada sozinha, sob demanda.', { v0: (cfg.region || 'us-east-1') }),
      caminho: (s) => `${px}${tabela(s)}`,
      sql: null,
    }
  }
  if (d.conector === 'elasticsearch_destino') {
    const px = cfg.prefix ?? 'hub_'
    return {
      titulo: $t('Elasticsearch / OpenSearch'),
      texto: $t('Um índice por tabela da fonte em {v0}, pronto para busca e dashboards (Kibana / OpenSearch Dashboards). Na carga completa o índice novo entra no lugar do antigo de uma vez.', { v0: (cfg.url || $t('seu cluster')) }),
      caminho: (s) => `${px}${tabela(s)}`,
      sql: (s) => `GET ${px}${tabela(s)}/_search`,
    }
  }
  return { titulo: d.nome, texto: $t('Os dados vão para {v0}.', { v0: (d.nome) }), caminho: () => '', sql: null }
})
const localReal = (s) => {
  const proprio = est(props.ultimaOk, s.name)?.local
  if (proprio) return proprio
  // Tabela sem linhas na última execução: mesmo caminho das outras, trocando só o nome da tabela
  for (const o of streams.value) {
    const l = est(props.ultimaOk, o.name)?.local
    const m = l && l.match(/^(.*\/)[^/]+\/dt=[^/]+\/?$/)
    if (m) return `${m[1]}${slug(s.name)}/dt=AAAA-MM-DD/`
  }
  return ''
}
const podeBaixar = computed(() => props.ultimaOk && (!viaWorker.value || streams.value.some(s => localReal(s))))
const streamSel = computed(() => (sel.value.startsWith('s:') ? streams.value.find(s => 's:' + s.name === sel.value) : null))
const passoSel = computed(() => (sel.value.startsWith('p:') ? passos.value.find(p => 'p:' + p.k === sel.value) : null))
async function copiar(t) { try { await navigator.clipboard.writeText(t) } catch { /* sem permissão */ } }
</script>

<template>
  <div class="diagrama cartao">
    <div class="fluxo" :class="{ rodando }">
      <button class="no fonte" :class="{ sel: sel === 'fonte' }" @click="sel = 'fonte'">
        <ConectorIcone :titulo="kFonte.titulo || fonte.conector" :categoria="kFonte.categoria" :tamanho="36" />
        <span><small>{{ $t('Fonte') }}</small><strong>{{ fonte.nome }}</strong><em>{{ kFonte.titulo }}</em></span>
      </button>
      <span class="seta" aria-hidden="true"><i /></span>

      <div class="grupo">
        <small class="rotulo">{{ $t('{p0} tabela{p1}', { p0: (streams.length), p1: (streams.length === 1 ? '' : 's') }) }}</small>
        <button v-for="s in streams.slice(0, 6)" :key="s.name" class="no tabela" :class="{ sel: sel === 's:' + s.name }" @click="sel = 's:' + s.name">
          <span class="mono">{{ s.name }}</span>
          <small>{{ s.sync_mode === 'incremental' ? 'incremental' : 'completa' }}<template v-if="est(ultimaOk, s.name)"> · {{ fmt.num(est(ultimaOk, s.name).linhas) }}</template></small>
        </button>
        <small v-if="streams.length > 6" class="muted">{{ $t('+ {p0} na aba Streams', { p0: (streams.length - 6) }) }}</small>
      </div>
      <span class="seta" aria-hidden="true"><i /></span>

      <div class="passos">
        <template v-for="(p, i) in passos" :key="p.k">
          <button class="no passo" :class="[CLS[statusPasso(p.k)], { sel: sel === 'p:' + p.k }]" @click="sel = 'p:' + p.k">
            <span class="bola" :class="CLS[statusPasso(p.k)]">{{ statusPasso(p.k) === 'ok' ? '✓' : statusPasso(p.k) === 'falhou' ? '!' : i + 1 }}</span>
            <strong>{{ p.nome }}</strong>
          </button>
          <span v-if="i < passos.length - 1" class="seta curta" aria-hidden="true"><i /></span>
        </template>
      </div>
      <span class="seta" aria-hidden="true"><i /></span>

      <button class="no destino" :class="{ sel: sel === 'destino' }" @click="sel = 'destino'">
        <ConectorIcone :titulo="kDestino.titulo || destino.conector" categoria="destino" :tamanho="36" />
        <span><small>{{ $t('Destino') }}</small><strong>{{ destino.nome }}</strong><em>{{ $t('Onde os dados ficam →') }}</em></span>
      </button>
    </div>

    <!-- detalhe do que foi clicado -->
    <div class="detalhe">
      <template v-if="sel === 'fonte'">
        <h4>{{ fonte.nome }} <small class="muted">· {{ kFonte.titulo }}</small></h4>
        <p>{{ $t('A DED AI lê esta fonte {p0} só para leitura: nada é alterado no seu sistema.', { p0: (fonte.config?.host ? $t('em {v0}', { v0: (fonte.config.host) }) : '') }) }}
          <template v-if="fonte.ultimo_teste_ok !== null"> {{ $t('Último teste:') }} <strong>{{ fonte.ultimo_teste_ok ? 'ok' : 'falhou' }}</strong>.</template></p>
        <router-link :to="`/app/fontes/${fonte.id}`" class="btn btn-secundario">{{ $t('Ver a fonte') }}</router-link>
      </template>

      <template v-else-if="streamSel">
        <h4 class="mono">{{ streamSel.name }}</h4>
        <ul class="fatos">
          <li><span>{{ $t('Modo') }}</span>{{ streamSel.sync_mode === 'incremental' ? $t('Incremental por {v0} (só o que mudou)', { v0: (streamSel.cursor) }) : $t('Completa (a tabela inteira a cada execução)') }}</li>
          <li><span>{{ $t('Linhas na última') }}</span>{{ fmt.num(est(ultimaOk, streamSel.name)?.linhas) }}</li>
          <li v-if="frescorStream(streamSel.name)"><span>{{ $t('Dado mais recente') }}</span>
            <template v-if="frescorStream(streamSel.name).dado_mais_recente">{{ fmt.data(frescorStream(streamSel.name).dado_mais_recente) }}
              <small class="muted">({{ frescorStream(streamSel.name).coluna }}, {{ fmt.relativo(frescorStream(streamSel.name).dado_mais_recente) }})</small></template>
            <template v-else>{{ $t('a fonte não tem coluna de data · lido {p0}', { p0: (fmt.relativo(frescorStream(streamSel.name).lido_em)) }) }}</template></li>
          <li><span>{{ $t('Dados pessoais') }}</span>
            <template v-if="Object.keys(pii(streamSel.name)).length"><span v-for="(p, c) in pii(streamSel.name)" :key="c" class="selo aviso">{{ c }}: {{ p.politica }}</span></template>
            <template v-else>{{ $t('nenhum detectado') }}</template></li>
          <li><span>{{ $t('No destino') }}</span><code>{{ localReal(streamSel) || onde.caminho(streamSel.name) }}</code></li>
        </ul>
        <BaixarDados v-if="podeBaixar" :execucao="ultimaOk" :stream="streamSel.name" compacto />
      </template>

      <template v-else-if="passoSel">
        <h4>{{ passoSel.nome }} <span v-if="statusPasso(passoSel.k)" class="selo" :class="CLS[statusPasso(passoSel.k)]">{{ NOME[statusPasso(passoSel.k)] }}</span></h4>
        <p>{{ passoSel.desc }}</p>
        <p v-if="passoSel.k === 'lgpd'" class="muted">{{ $t('Regra desta conexão: {p0}.', { p0: (POLITICAS[conexao.politica_pii] || conexao.politica_pii) }) }}</p>
      </template>

      <template v-else>
        <h4>{{ $t('Onde os dados ficam · {p0}', { p0: (onde.titulo) }) }}</h4>
        <p>{{ onde.texto }}</p>
        <ul v-if="streams.length" class="caminhos">
          <li v-for="s in streams.slice(0, 8)" :key="s.name">
            <span class="mono">{{ s.name }}</span>
            <code>{{ localReal(s) || onde.caminho(s.name) }}</code>
            <button v-if="onde.sql" class="btn-link btn" :title="$t('Copiar a consulta')" @click="copiar(onde.sql(s.name))">{{ $t('Copiar consulta') }}</button>
          </li>
        </ul>
        <div v-if="podeBaixar" class="baixar-bloco">
          <h5>{{ $t('Baixar os dados da última execução') }}</h5>
          <BaixarDados :execucao="ultimaOk" />
        </div>
        <p v-else class="muted">{{ $t('O download aparece depois da primeira execução concluída.') }}</p>
      </template>
    </div>
  </div>
</template>

<style scoped>
.diagrama { padding: 18px; margin-bottom: 16px; }
.fluxo { display: flex; align-items: center; gap: 0; overflow-x: auto; padding: 6px 2px 14px; }
.no { border: 1px solid var(--linha); background: #fff; border-radius: 12px; padding: 10px 12px; cursor: pointer; font: inherit;
  text-align: left; display: flex; gap: 10px; align-items: center; transition: box-shadow .15s, border-color .15s; flex: none; }
.no:hover { border-color: var(--primaria); }
.no.sel { border-color: var(--primaria); box-shadow: 0 0 0 3px rgba(91, 85, 240, .15); }
.no small { display: block; font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--texto-3); }
.no strong { display: block; font-size: 14px; }
.no em { display: block; font-style: normal; font-size: 12px; color: var(--texto-2); }
.fonte, .destino { min-width: 190px; }
.destino { background: var(--fundo); }
.grupo { display: flex; flex-direction: column; gap: 6px; flex: none; }
.grupo .rotulo { font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--texto-3); }
.tabela { flex-direction: column; align-items: flex-start; gap: 2px; padding: 6px 10px; max-width: 220px; }
.tabela .mono { font-size: 12.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 196px; }
.tabela small { text-transform: none; letter-spacing: 0; }
.passos { display: flex; align-items: center; background: var(--fundo); border-radius: 14px; padding: 8px; flex: none; }
.passo { flex-direction: column; gap: 4px; padding: 8px 10px; min-width: 86px; align-items: center; text-align: center; }
.bola { width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; font-size: 12px; font-weight: 700;
  background: #e9e9f2; color: var(--texto-2); }
.bola.ok { background: #19a35b; color: #fff; } .bola.erro { background: #d9363e; color: #fff; }
.bola.info { background: var(--primaria); color: #fff; animation: pulsa 1.1s infinite; }
.bola.aviso { background: #f0b400; color: #fff; }
@keyframes pulsa { 50% { box-shadow: 0 0 0 6px rgba(91, 85, 240, .18) } }
.seta { position: relative; width: 38px; height: 2px; background: var(--linha); flex: none; overflow: hidden; }
.seta.curta { width: 18px; }
.seta::after { content: ''; position: absolute; right: 0; top: -4px; border: 5px solid transparent; border-left-color: var(--linha); }
.rodando .seta i { position: absolute; top: -2px; left: -8px; width: 6px; height: 6px; border-radius: 50%; background: var(--primaria);
  animation: corre 1.1s linear infinite; }
@keyframes corre { to { left: 100% } }
.detalhe { border-top: 1px solid var(--linha); padding-top: 14px; }
.detalhe h4 { font-size: 16px; margin-bottom: 6px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.detalhe h5 { font-size: 14px; margin: 14px 0 8px; }
.detalhe p { color: var(--texto-2); font-size: 14px; margin-bottom: 8px; max-width: 820px; }
.fatos { list-style: none; padding: 0; margin: 0 0 12px; display: grid; gap: 6px; font-size: 14px; }
.fatos li > span:first-child { display: inline-block; min-width: 140px; color: var(--texto-3); }
.caminhos { list-style: none; padding: 0; margin: 0; display: grid; gap: 6px; }
.caminhos li { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; font-size: 13px; }
.caminhos .mono { min-width: 160px; font-weight: 600; }
code { font-family: 'IBM Plex Mono', monospace; font-size: 12px; background: var(--fundo); padding: 2px 6px; border-radius: 5px; word-break: break-all; }
.baixar-bloco { margin-top: 6px; }
@media (max-width: 860px) {
  .fluxo { flex-direction: column; align-items: stretch; }
  .seta { width: 2px; height: 22px; align-self: center; }
  .seta::after { right: -4px; top: auto; bottom: 0; border-left-color: transparent; border-top-color: var(--linha); }
  .seta.curta { width: 12px; height: 2px; }
  .rodando .seta i { animation: none; display: none; }
  .passos { justify-content: center; flex-wrap: wrap; }
}
</style>
