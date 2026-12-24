<script setup>
import ErroExecucao from '../../components/ErroExecucao.vue'
import { ETAPAS, erroAmigavel } from '../../execucao.js'
// Processos: cada conexão vira um pipeline no orquestrador (leitura → organização → entrega),
// gerado do banco do Hub. Aqui a organização acompanha cada execução etapa por etapa.
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import Cabecalho from '../../components/Cabecalho.vue'
import StatusExecucao from '../../components/StatusExecucao.vue'
import { db, fmt, supabase, AGENDAS } from '../../supabase.js'
import { store } from '../../store.js'
import { t as $t } from '../../i18n.js'

const processos = ref([])
const execucoes = ref([])
const etapas = ref({})
const custos = ref({})
const aberto = ref(null)       // processo expandido
const execAberta = ref(null)   // execução com etapas visíveis
const logAberto = ref(null)    // etapa com log visível
const publicos = ref(false)    // super admin: fontes públicas da DED AI
const erro = ref('')
const ok = ref('')
const carregando = ref(true)
const ocupado = ref('')
let timer

async function carregar() {
  try {
    let q = supabase.from('processos').select('*').order('nome')
    q = publicos.value ? q.is('organizacao_id', null) : q.eq('organizacao_id', store.orgId)
    const { data: ps, error } = await q
    if (error) throw error
    processos.value = ps
    const ids = ps.map(p => p.id)
    if (ids.length) {
      const { data: ex, error: e2 } = await supabase.from('execucoes')
        .select('id,processo_id,status,orquestrador,gatilho,criada_em,iniciada_em,finalizada_em,linhas,bytes,custo_creditos,erro,execucao_etapas(etapa,status,tentativa,ordem)')
        .in('processo_id', ids).order('criada_em', { ascending: false }).limit(400)
      if (e2) throw e2
      execucoes.value = ex
    } else execucoes.value = []
    if (!publicos.value && store.orgId) {
      const cs = await db.rpc('custos_conexoes', { p_org: store.orgId })
      custos.value = Object.fromEntries((cs || []).map(c => [c.conexao_id, Number(c.creditos)]))
    }
    if (execAberta.value) await carregarEtapas(execAberta.value)
  } catch (e) { erro.value = e.message } finally { carregando.value = false }
}
async function carregarEtapas(execId) {
  const { data, error } = await supabase.from('execucao_etapas').select('*').eq('execucao_id', execId).order('ordem')
  if (!error) etapas.value = { ...etapas.value, [execId]: data }
}
const daProcesso = (p) => execucoes.value.filter(e => e.processo_id === p.id)
const ultima = (p) => daProcesso(p)[0]
const emAndamento = (p) => daProcesso(p).some(e => ['pendente', 'executando'].includes(e.status))
const agendaTxt = (p) => (p.pausado ? $t('Pausado') : AGENDAS.find(a => a.cron === p.agenda)?.label || (p.agenda ? `cron ${p.agenda}` : $t('Só manual')))
const sucesso = (p) => {
  const fim = daProcesso(p).filter(e => ['ok', 'falhou'].includes(e.status)).slice(0, 20)
  return fim.length ? Math.round((fim.filter(e => e.status === 'ok').length / fim.length) * 100) : null
}
const conectado = computed(() => processos.value.some(p => p.airflow_visto_em && Date.now() - new Date(p.airflow_visto_em) < 15 * 60 * 1000))
// No worker (instalação própria) a sincronização é um passo só: leitura com LGPD e gravação.
const etapasDe = (p) => (p.orquestrador === 'worker' ? ['ingest', 'gravacao'] : p.etapas)
const comCreditos = computed(() => !publicos.value && !store.semCreditos)
const podeRodar = computed(() => (publicos.value ? store.superAdmin : store.podeExecutar))
const podePausar = computed(() => (publicos.value ? store.superAdmin : store.podeOperar))

async function rodar(p) {
  erro.value = ''; ok.value = ''; ocupado.value = p.id
  try {
    const id = await db.rpc('rodar_processo', { p_processo: p.id })
    ok.value = $t('{v0}: execução na fila. Começa em até um minuto.', { v0: (p.nome) })
    aberto.value = p.id; await carregar(); abrirExec(id)
  } catch (e) { erro.value = e.message } finally { ocupado.value = '' }
}
async function pausar(p) {
  erro.value = ''; ok.value = ''; ocupado.value = p.id
  try {
    await db.rpc('pausar_processo', { p_processo: p.id, p_pausar: !p.pausado })
    ok.value = p.pausado ? $t('{v0} voltou para a agenda.', { v0: (p.nome) }) : $t('{v0} pausado: não roda mais pela agenda (Rodar agora continua funcionando).', { v0: (p.nome) })
    await carregar()
  } catch (e) { erro.value = e.message } finally { ocupado.value = '' }
}
function abrirExec(id) {
  execAberta.value = execAberta.value === id ? null : id
  logAberto.value = null
  if (execAberta.value) carregarEtapas(id)
}
const MAP_ETAPA = { ok: 'ok', falhou: 'erro', executando: 'info', pendente: '', pulada: '' }
const NOME_STATUS_ETAPA = { ok: $t('Concluída'), falhou: $t('Falhou'), executando: $t('Em andamento'), pendente: $t('Aguardando'), pulada: $t('Pulada') }

watch(publicos, () => { aberto.value = null; execAberta.value = null; carregando.value = true; carregar() })
onMounted(() => { carregar(); timer = setInterval(carregar, 8000) })
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <section>
    <Cabecalho :titulo="$t('Processos')" :subtitulo="$t('Cada conexão vira um processo automático: leitura, organização e entrega, com o andamento de cada etapa.')">
      <label v-if="store.superAdmin && store.nuvem" class="linha alternar"><input v-model="publicos" type="checkbox" /> {{ $t('Fontes públicas da DED AI') }}</label>
    </Cabecalho>
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <p v-if="ok" class="alerta ok">{{ ok }}</p>

    <div v-if="!carregando && !processos.length" class="cartao vazio">
      <h3>{{ $t('Nenhum processo ainda') }}</h3>
      <p>{{ $t('Cada conexão criada vira um processo aqui, sozinha.') }} <router-link to="/app/conexoes">{{ $t('Ir para Conexões') }}</router-link></p>
    </div>

    <template v-else-if="processos.length">
      <p v-if="store.nuvem" class="muted pequeno estado-orq">
        <span class="ponto-orq" :class="{ on: conectado }" />
        {{ conectado ? $t('Orquestrador sincronizado com o Hub') : $t('Aguardando o orquestrador ler os processos (até alguns minutos depois de criar ou mudar uma conexão)') }}
      </p>
      <div v-for="p in processos" :key="p.id" class="cartao processo" :class="{ aberto: aberto === p.id }">
        <div class="cab clicavel" @click="aberto = aberto === p.id ? null : p.id">
          <div class="titulo">
            <strong>{{ p.nome }}</strong>
            <small class="muted">{{ p.descricao || etapasDe(p).map(e => ETAPAS[e]?.nome || e).join(' → ') }}</small>
          </div>
          <div class="dado"><small class="muted">{{ $t('Agenda') }}</small><span>{{ agendaTxt(p) }}</span></div>
          <div class="dado"><small class="muted">{{ $t('Última') }}</small><span class="linha"><StatusExecucao :execucao="ultima(p)" /><small class="muted">{{ fmt.relativo(ultima(p)?.criada_em) }}</small></span></div>
          <div class="dado"><small class="muted">{{ $t('Sucesso (20 últ.)') }}</small><span>{{ sucesso(p) === null ? '—' : sucesso(p) + '%' }}</span></div>
          <div v-if="!store.semCreditos && p.conexao_id && custos[p.conexao_id] !== undefined" class="dado"><small class="muted">{{ $t('Por execução') }}</small><span>{{ $t('{p0} crédito{p1}', { p0: (fmt.num(custos[p.conexao_id])), p1: (custos[p.conexao_id] === 1 ? '' : 's') }) }}</span></div>
          <div class="acoes" @click.stop>
            <button v-if="podeRodar" class="btn btn-p btn-primario" :disabled="ocupado === p.id || emAndamento(p)" @click="rodar(p)">{{ emAndamento(p) ? $t('Rodando…') : $t('Rodar agora') }}</button>
            <button v-if="podePausar" class="btn btn-p" :disabled="ocupado === p.id" @click="pausar(p)">{{ p.pausado ? $t('Retomar') : $t('Pausar') }}</button>
          </div>
        </div>

        <div v-if="aberto === p.id" class="corpo">
          <div class="fluxo">
            <template v-for="(e, i) in etapasDe(p)" :key="e">
              <div class="no"><strong>{{ ETAPAS[e]?.nome || e }}</strong><small class="muted">{{ ETAPAS[e]?.desc }}</small></div>
              <span v-if="i < etapasDe(p).length - 1" class="seta">→</span>
            </template>
          </div>
          <table v-if="daProcesso(p).length" class="tabela">
            <thead><tr><th>{{ $t('Execução') }}</th><th>{{ $t('Status') }}</th><th>{{ $t('Origem') }}</th><th>{{ $t('Duração') }}</th><th>{{ $t('Linhas') }}</th><th v-if="comCreditos">{{ $t('Créditos') }}</th></tr></thead>
            <tbody>
              <template v-for="e in daProcesso(p).slice(0, 15)" :key="e.id">
                <tr class="clicavel" :class="{ sel: execAberta === e.id }" @click="abrirExec(e.id)">
                  <td>{{ fmt.data(e.criada_em) }}</td>
                  <td><StatusExecucao :execucao="e" /></td>
                  <td class="muted">{{ { manual: $t('Rodar agora'), agenda: $t('Agenda'), api: 'API' }[e.gatilho] || e.gatilho }}</td>
                  <td class="muted">{{ fmt.duracao(e.iniciada_em, e.finalizada_em) }}</td>
                  <td>{{ fmt.num(e.linhas) }}</td>
                  <td v-if="comCreditos" class="muted">{{ Number(e.custo_creditos) ? (['falhou', 'cancelada'].includes(e.status) ? 'estornado' : fmt.num(e.custo_creditos)) : '—' }}</td>
                </tr>
                <tr v-if="execAberta === e.id" class="detalhe">
                  <td :colspan="comCreditos ? 6 : 5">
                    <ErroExecucao :erro="e.erro" pequeno :fechavel="false" />
                    <div class="etapas">
                      <div v-for="et in etapas[e.id] || []" :key="et.etapa" class="etapa" :class="MAP_ETAPA[et.status]">
                        <div class="linha">
                          <span class="bolinha" :class="MAP_ETAPA[et.status]" />
                          <strong>{{ ETAPAS[et.etapa]?.nome || et.etapa }}</strong>
                          <span class="selo" :class="MAP_ETAPA[et.status]">{{ NOME_STATUS_ETAPA[et.status] || et.status }}</span>
                          <span class="espaco" />
                          <small class="muted">{{ fmt.duracao(et.iniciada_em, et.finalizada_em) }}<template v-if="et.linhas"> {{ $t('· {p0} linhas', { p0: (fmt.num(et.linhas)) }) }}</template><template v-if="et.tentativa > 1"> {{ $t('· tentativa {p0}', { p0: (et.tentativa) }) }}</template></small>
                          <button v-if="et.log || et.erro" class="btn btn-link btn-p" @click="logAberto = logAberto === e.id + et.etapa ? null : e.id + et.etapa">{{ logAberto === e.id + et.etapa ? $t('Esconder log') : $t('Ver log') }}</button>
                        </div>
                        <p v-if="et.erro && store.superAdmin" class="erro-etapa">{{ erroAmigavel(et.erro).mensagem }}</p>
                        <p v-else-if="et.status === 'executando' && et.tentativa > 1" class="muted pequeno">{{ $t('Tentando de novo.') }}</p>
                        <pre v-if="logAberto === e.id + et.etapa" class="log">{{ et.log || $t('Sem log.') }}</pre>
                        <div v-if="et.detalhe && Object.keys(et.detalhe).length && logAberto === e.id + et.etapa" class="streams">
                          <span v-for="(d, s) in et.detalhe" :key="s" class="selo">{{ $t('{p0}: {p1} linhas', { p0: (s), p1: (fmt.num(d.linhas)) }) }}</span>
                        </div>
                      </div>
                      <p v-if="!(etapas[e.id] || []).length" class="muted pequeno">{{ e.status === 'pendente' ? $t('Na fila: o orquestrador começa em até um minuto.') : (store.nuvem ? $t('Sem etapas registradas (execução feita fora do orquestrador).') : $t('Sincronização feita pelo worker: leitura, LGPD e gravação num passo só. Detalhes na página da conexão.')) }}</p>
                    </div>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
          <p v-else class="muted">{{ $t('Ainda não rodou. {p0}', { p0: (podeRodar ? $t('Use "Rodar agora" para a primeira execução.') : '') }) }}</p>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.alternar { gap: 8px; font-size: 14px; color: var(--texto-2); cursor: pointer; }
.estado-orq { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.ponto-orq { width: 8px; height: 8px; border-radius: 50%; background: #c9c9d6; }
.ponto-orq.on { background: #19a35b; box-shadow: 0 0 0 3px #19a35b22; }
.processo { margin-bottom: 12px; overflow: hidden; }
.processo.aberto { box-shadow: 0 0 0 2px var(--primaria) inset; }
.cab { display: flex; align-items: center; gap: 22px; padding: 14px 18px; flex-wrap: wrap; }
.titulo { flex: 1 1 220px; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.dado { display: flex; flex-direction: column; gap: 2px; font-size: 14px; min-width: 110px; }
.acoes { display: flex; gap: 8px; }
.corpo { border-top: 1px solid var(--linha); padding: 14px 18px 18px; }
.fluxo { display: flex; align-items: stretch; gap: 10px; margin-bottom: 14px; flex-wrap: wrap; }
.no { border: 1px solid var(--linha); border-radius: 10px; padding: 8px 12px; display: flex; flex-direction: column; gap: 2px; background: #fafafe; }
.seta { align-self: center; color: var(--texto-3); }
tr.sel td { background: #f4f3ff; }
.detalhe td { background: #fbfbfe; padding: 12px 14px; }
.etapas { display: flex; flex-direction: column; gap: 8px; }
.etapa { border: 1px solid var(--linha); border-left-width: 4px; border-radius: 8px; padding: 8px 12px; background: #fff; }
.etapa.ok { border-left-color: #19a35b; }
.etapa.erro { border-left-color: #d9363e; }
.etapa.info { border-left-color: var(--primaria); }
.bolinha { flex: 0 0 9px; width: 9px; height: 9px; border-radius: 50%; background: #c9c9d6; }
.bolinha.ok { background: #19a35b; } .bolinha.erro { background: #d9363e; }
.bolinha.info { background: var(--primaria); animation: pulsa 1.2s infinite; }
@keyframes pulsa { 50% { opacity: .3 } }
.erro-etapa { color: #b3262d; font-size: 13px; margin-top: 6px; white-space: pre-wrap; }
.log { margin-top: 8px; max-height: 320px; overflow: auto; background: #14142b; color: #d9d9f0; padding: 10px 12px; border-radius: 8px; font-size: 12px; white-space: pre-wrap; }
.streams { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.alerta.ok { background: #e8f7ee; color: #146c3c; border-color: #bfe6cf; }
</style>
