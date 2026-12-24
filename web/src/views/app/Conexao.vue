<script setup>
import ErroExecucao from '../../components/ErroExecucao.vue'
import DiagramaConexao from '../../components/DiagramaConexao.vue'
import BaixarDados from '../../components/BaixarDados.vue'
// Página da conexão com as abas do Airbyte: Status, Histórico, Streams e Configurações.
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ConectorIcone from '../../components/ConectorIcone.vue'
import StatusExecucao from '../../components/StatusExecucao.vue'
import EditorStreams from '../../components/EditorStreams.vue'
import PoliticaPii from '../../components/PoliticaPii.vue'
import { db, fmt, tarefa, AGENDAS } from '../../supabase.js'
import { store } from '../../store.js'
import { t as $t } from '../../i18n.js'

const route = useRoute()
const router = useRouter()
const id = route.params.id
const aba = ref(route.query.aba || 'status')
const conexao = ref(null)
const fonte = ref(null)
const destino = ref(null)
const conectores = ref({})
const execucoes = ref([])
const estados = ref([])
const aberta = ref(null)
const erro = ref('')
const ok = ref('')
const ocupado = ref('')
const edicao = ref({})
let timer

async function carregar(tudo = false) {
  try {
    if (tudo) {
      const cx = await db.get('conexoes', id)
      const [f, d, c] = await Promise.all([db.get('fontes', cx.fonte_id), db.get('destinos', cx.destino_id),
        db.list('conectores', { select: 'id,titulo,categoria,tipo', order: null })])
      fonte.value = f; destino.value = d; conectores.value = Object.fromEntries(c.map(x => [x.id, x]))
      edicao.value = JSON.parse(JSON.stringify(cx))
      conexao.value = cx
    }
    const [ex, es] = await Promise.all([
      db.list('execucoes', { select: '*, execucao_etapas(etapa,status,tentativa,ordem)', eq: { conexao_id: id }, limit: 50 }),
      db.list('estados_stream', { eq: { conexao_id: id }, order: 'stream', asc: true }),
    ])
    execucoes.value = ex; estados.value = es
  } catch (e) { erro.value = e.message }
}
onMounted(async () => { await carregar(true); timer = setInterval(() => carregar(), 5000) })
onUnmounted(() => clearInterval(timer))

const atual = computed(() => execucoes.value.find(e => ['pendente', 'executando'].includes(e.status)))
const ultima = computed(() => execucoes.value.find(e => !['pendente', 'executando'].includes(e.status)))
const ultimaOk = computed(() => execucoes.value.find(e => e.status === 'ok'))
const streamsSel = computed(() => (conexao.value?.streams || []).filter(s => s.selected))
const agendaTxt = computed(() => AGENDAS.find(a => a.cron === conexao.value?.agenda)?.label || conexao.value?.agenda || $t('Manual'))
// Estatística do stream: na raiz (worker) ou por etapa (Airflow: leitura tem os dados pessoais, organização o tamanho)
const estat = (n) => { const x = ultimaOk.value?.estatisticas || {}; return x[n] || (x.ingest?.[n] || x.refine?.[n] ? { ...(x.refine?.[n] || {}), ...(x.ingest?.[n] || {}) } : null) }
const estadoDe = (n) => estados.value.find(e => e.stream === n)
const mudou = computed(() => JSON.stringify(edicao.value) !== JSON.stringify(conexao.value))

async function sincronizar() {
  erro.value = ''
  try { await db.rpc('executar_conexao', { p_conexao: id }); await carregar() } catch (e) { erro.value = e.message }
}
async function cancelar() {
  try { await db.rpc('cancelar_execucao', { p_execucao: atual.value.id }); await carregar() } catch (e) { erro.value = e.message }
}
async function salvar() {
  erro.value = ''; ok.value = ''
  try {
    const { nome, agenda, ativa, streams, politica_pii, excecoes_pii } = edicao.value
    conexao.value = await db.update('conexoes', id, { nome, agenda, ativa, streams, politica_pii, excecoes_pii })
    edicao.value = JSON.parse(JSON.stringify(conexao.value))
    ok.value = $t('Alterações salvas.')
  } catch (e) { erro.value = e.message }
}
async function atualizarSchema() {
  erro.value = ''; ocupado.value = $t('Lendo as tabelas da fonte…')
  try {
    await tarefa('listar_streams', fonte.value.id)
    fonte.value = await db.get('fontes', fonte.value.id)
    const nomes = new Set(fonte.value.catalogo.streams.map(s => s.name))
    const sumiram = edicao.value.streams.filter(s => s.selected && !nomes.has(s.name)).map(s => s.name)
    ok.value = sumiram.length ? $t('Lista atualizada. Não existem mais na fonte: {v0}', { v0: (sumiram.join(', ')) }) : $t('Lista de tabelas atualizada.')
  } catch (e) { erro.value = e.message } finally { ocupado.value = '' }
}
async function zerar(stream = null) {
  if (!confirm(stream ? $t('Na próxima sincronização, {v0} será lido do zero. Continuar?', { v0: (stream) }) : $t('Na próxima sincronização, todos os streams incrementais serão lidos do zero. Continuar?'))) return
  try { const n = await db.rpc('zerar_estado', { p_conexao: id, p_stream: stream }); ok.value = `${n} estado(s) zerado(s).`; await carregar() } catch (e) { erro.value = e.message }
}
async function excluir() {
  if (!confirm($t('Excluir esta conexão e o histórico dela? Os dados já gravados no destino continuam lá.'))) return
  try { await db.remove('conexoes', id); router.push('/app/conexoes') } catch (e) { erro.value = e.message }
}
function trocarAba(a) { aba.value = a; router.replace({ query: { aba: a } }) }
</script>

<template>
  <section v-if="conexao">
    <router-link to="/app/conexoes" class="voltar">{{ $t('← Conexões') }}</router-link>
    <header class="linha cab">
      <div class="fluxo">
        <router-link :to="`/app/fontes/${fonte.id}`" class="linha"><ConectorIcone :titulo="conectores[fonte.conector]?.titulo" :categoria="conectores[fonte.conector]?.categoria" />{{ fonte.nome }}</router-link>
        <span class="seta">→</span>
        <router-link :to="`/app/destinos/${destino.id}`" class="linha"><ConectorIcone :titulo="conectores[destino.conector]?.titulo" categoria="destino" />{{ destino.nome }}</router-link>
      </div>
      <span class="espaco" />
      <template v-if="store.podeExecutar">
        <button v-if="atual?.status === 'pendente'" class="btn" @click="cancelar">{{ $t('Cancelar') }}</button>
        <button class="btn btn-primario" :disabled="!!atual" @click="sincronizar">{{ atual ? $t('Sincronizando…') : $t('Sincronizar agora') }}</button>
      </template>
    </header>
    <h1 class="nome">{{ conexao.nome }} <span v-if="!conexao.ativa" class="selo">{{ $t('Pausada') }}</span></h1>

    <nav class="abas">
      <button v-for="[k, t] in [['status', $t('Status')], ['historico', $t('Histórico')], ['streams', $t('Streams')], ['config', $t('Configurações')]]" :key="k"
        :class="{ ativa: aba === k }" @click="trocarAba(k)">{{ t }}</button>
    </nav>
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <p v-if="ok" class="alerta ok">{{ ok }}</p>
    <p v-if="ocupado" class="alerta info">{{ ocupado }}</p>

    <!-- STATUS -->
    <div v-if="aba === 'status'">
      <div class="kpis">
        <div class="cartao cartao-in"><small>{{ $t('Situação') }}</small><StatusExecucao :execucao="atual || ultima" /></div>
        <div class="cartao cartao-in"><small>{{ $t('Última com sucesso') }}</small><strong>{{ fmt.relativo(ultimaOk?.finalizada_em) }}</strong></div>
        <div class="cartao cartao-in"><small>{{ $t('Linhas na última') }}</small><strong>{{ fmt.num(ultimaOk?.linhas) }}</strong></div>
        <div class="cartao cartao-in"><small>{{ $t('Frequência') }}</small><strong>{{ agendaTxt }}</strong><small v-if="conexao.proxima_execucao">{{ $t('próxima {p0}', { p0: (fmt.data(conexao.proxima_execucao)) }) }}</small></div>
      </div>
      <ErroExecucao v-if="ultima?.status === 'falhou'" :key="ultima.id" :chave="ultima.id" :erro="ultima.erro || 'falhou'" />
      <DiagramaConexao v-if="fonte && destino" :conexao="conexao" :fonte="fonte" :destino="destino" :conectores="conectores"
        :execucao="atual || ultima" :ultima-ok="ultimaOk" />
      <div class="cartao">
        <table class="tabela">
          <thead><tr><th>{{ $t('Stream') }}</th><th>{{ $t('Modo') }}</th><th>{{ $t('Linhas (última)') }}</th><th>{{ $t('Tamanho') }}</th><th>{{ $t('Dados pessoais tratados') }}</th><th>{{ $t('Estado incremental') }}</th></tr></thead>
          <tbody>
            <tr v-for="s in streamsSel" :key="s.name">
              <td class="mono">{{ s.name }}</td>
              <td>{{ s.sync_mode === 'incremental' ? `Incremental · ${s.cursor}` : $t('Completa') }}</td>
              <td>{{ fmt.num(estat(s.name)?.linhas) }}</td>
              <td>{{ fmt.bytes(estat(s.name)?.bytes) }}</td>
              <td>
                <span v-for="(p, col) in estat(s.name)?.pii || {}" :key="col" class="selo aviso pii" :title="p.tipo">{{ col }}: {{ p.politica }}</span>
                <span v-if="!Object.keys(estat(s.name)?.pii || {}).length" class="muted">—</span>
              </td>
              <td class="mono pequeno">{{ estadoDe(s.name) ? JSON.stringify(estadoDe(s.name).estado) : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- HISTÓRICO -->
    <div v-if="aba === 'historico'" class="cartao">
      <table class="tabela">
        <thead><tr><th>{{ $t('Status') }}</th><th>{{ $t('Início') }}</th><th>{{ $t('Duração') }}</th><th>{{ $t('Linhas') }}</th><th>{{ $t('Tamanho') }}</th><th>{{ $t('Origem') }}</th></tr></thead>
        <tbody>
          <template v-for="e in execucoes" :key="e.id">
            <tr class="clicavel" @click="aberta = aberta === e.id ? null : e.id">
              <td><StatusExecucao :execucao="e" /></td>
              <td>{{ fmt.data(e.iniciada_em || e.criada_em) }}</td>
              <td>{{ fmt.duracao(e.iniciada_em, e.finalizada_em) }}</td>
              <td>{{ fmt.num(e.linhas) }}</td>
              <td>{{ fmt.bytes(e.bytes) }}</td>
              <td class="muted">{{ { manual: $t('Manual'), agenda: $t('Agendada'), api: 'API' }[e.gatilho] }}</td>
            </tr>
            <tr v-if="aberta === e.id"><td colspan="6" class="log-cel">
              <ErroExecucao :erro="e.erro" :fechavel="false" />
              <BaixarDados v-if="e.status === 'ok'" :execucao="e" compacto class="baixar-hist" />
              <pre class="log">{{ e.log || $t('Sem log ainda.') }}</pre>
            </td></tr>
          </template>
        </tbody>
      </table>
      <p v-if="!execucoes.length" class="vazio">{{ $t('Nenhuma sincronização ainda.') }}</p>
    </div>

    <!-- STREAMS -->
    <div v-if="aba === 'streams'">
      <div class="linha" style="margin-bottom:12px">
        <span class="espaco" />
        <button v-if="store.podeEditar" class="btn btn-p" :disabled="!!ocupado" @click="atualizarSchema">{{ $t('Atualizar lista de tabelas') }}</button>
        <button v-if="store.podeOperar" class="btn btn-p" @click="zerar()">{{ $t('Ler tudo do zero') }}</button>
      </div>
      <EditorStreams v-model="edicao.streams" :catalogo="fonte.catalogo?.streams || []" :somente-leitura="!store.podeEditar" />
      <div v-if="store.podeEditar" class="linha" style="margin-top:14px">
        <span class="espaco" /><button class="btn btn-primario" :disabled="!mudou" @click="salvar">{{ $t('Salvar alterações') }}</button>
      </div>
    </div>

    <!-- CONFIGURAÇÕES -->
    <div v-if="aba === 'config'" class="cartao cartao-in estreito">
      <fieldset :disabled="!store.podeEditar">
        <label class="campo"><span>{{ $t('Nome') }}</span><input v-model="edicao.nome" /></label>
        <label class="campo"><span>{{ $t('Frequência') }}</span>
          <select v-model="edicao.agenda"><option v-for="a in AGENDAS" :key="a.cron" :value="a.cron">{{ a.label }}</option>
            <option v-if="!AGENDAS.some(a => a.cron === edicao.agenda)" :value="edicao.agenda">{{ edicao.agenda }}</option></select>
          <small>{{ $t('Horário de Brasília.') }}</small>
        </label>
        <label class="linha campo"><input v-model="edicao.ativa" type="checkbox" /> <span>{{ $t('Conexão ativa (desmarque para pausar a agenda)') }}</span></label>
        <h3 style="margin:8px 0">{{ $t('Dados pessoais (LGPD)') }}</h3>
        <PoliticaPii v-model:politica="edicao.politica_pii" v-model:excecoes="edicao.excecoes_pii" :somente-leitura="!store.podeEditar" />
      </fieldset>
      <div v-if="store.podeEditar" class="linha" style="margin-top:16px">
        <button class="btn btn-perigo" @click="excluir">{{ $t('Excluir conexão') }}</button>
        <span class="espaco" /><button class="btn btn-primario" :disabled="!mudou" @click="salvar">{{ $t('Salvar alterações') }}</button>
      </div>
    </div>
  </section>
  <p v-else-if="erro" class="alerta">{{ erro }}</p>
</template>

<style scoped>
.voltar { display: inline-block; margin-bottom: 10px; font-size: 14px; color: var(--texto-2); }
.fluxo { display: flex; align-items: center; gap: 14px; font-weight: 500; }
.fluxo a { color: var(--texto); }
.seta { color: var(--texto-3); font-size: 20px; }
.nome { font-size: 22px; margin: 14px 0 18px; display: flex; gap: 10px; align-items: center; }
.abas { display: flex; gap: 4px; border-bottom: 1px solid var(--linha); margin-bottom: 20px; }
.abas button { border: 0; background: none; padding: 10px 14px; font: 500 14.5px inherit; font-family: inherit; color: var(--texto-2); cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -1px; }
.abas button.ativa { color: var(--primaria); border-bottom-color: var(--primaria); }
.kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 16px; }
.kpis .cartao-in { display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }
.kpis small { color: var(--texto-3); font-size: 12.5px; }
.kpis strong { font-size: 18px; }
.pii { margin: 2px 4px 2px 0; font-size: 12px; }
.log-cel { background: #fbfbfd; }
.log { margin: 0; max-height: 380px; overflow: auto; background: #15152a; color: #d8d8ee; padding: 14px; border-radius: 8px; white-space: pre-wrap; }
.estreito { max-width: 760px; }
fieldset { border: 0; padding: 0; margin: 0; }
@media (max-width: 900px) { .kpis { grid-template-columns: 1fr 1fr; } }
.baixar-hist { margin: 10px 0 }
</style>
