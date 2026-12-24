<script setup>
// Painel do admin: a organização inteira numa tela (conexões, execuções, falhas, fila, agenda,
// uso do plano, fontes, destinos e equipe), atualizando sozinho. Cada item leva ao detalhe.
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Cabecalho from '../../components/Cabecalho.vue'
import ConectorIcone from '../../components/ConectorIcone.vue'
import StatusExecucao from '../../components/StatusExecucao.vue'
import { db, fmt, supabase, AGENDAS } from '../../supabase.js'
import { mensagemCliente } from '../../execucao.js'
import { nomePapel, store } from '../../store.js'
import { SITE_PRECOS } from '../../edicao.js'
import { t as $t, LOCALE } from '../../i18n.js'

const router = useRouter()
const DIAS = 14
const conexoes = ref([]), execucoes = ref([]), rodando = ref([]), fontes = ref([]), destinos = ref([])
const membros = ref([]), conectores = ref({}), plano = ref(null), creditos = ref(null), frescor = ref([])
const erro = ref(''), carregando = ref(true), atualizado = ref(null)
let timer

async function carregar() {
  const org = store.orgId
  if (!org) return
  try {
    const desde = new Date(Date.now() - DIAS * 86400000); desde.setHours(0, 0, 0, 0)
    const [cx, ex, rd, fo, de, me, cn, o, fr] = await Promise.all([
      db.list('conexoes', { select: 'id,nome,ativa,agenda,proxima_execucao,fonte:fontes(id,nome,conector),destino:destinos(id,nome,conector)', eq: { organizacao_id: org }, order: 'nome', asc: true }),
      supabase.from('execucoes').select('id,conexao_id,status,criada_em,iniciada_em,finalizada_em,linhas,erro')
        .eq('organizacao_id', org).gte('criada_em', desde.toISOString()).order('criada_em', { ascending: false }).limit(3000),
      db.list('execucoes', { select: 'id,conexao_id,status,orquestrador,criada_em,iniciada_em,execucao_etapas(etapa,status,tentativa,ordem)', eq: { organizacao_id: org }, limit: 50 })
        .then(l => l.filter(e => ['pendente', 'executando'].includes(e.status))),
      db.list('fontes', { select: 'id,nome,conector,ultimo_teste_ok,ultimo_teste_em', eq: { organizacao_id: org }, order: 'nome', asc: true }),
      db.list('destinos', { select: 'id,nome,conector,ultimo_teste_ok,ultimo_teste_em', eq: { organizacao_id: org }, order: 'nome', asc: true }),
      db.list('membros', { eq: { organizacao_id: org }, order: 'criado_em', asc: true }),
      Object.keys(conectores.value).length ? null : db.list('conectores', { select: 'id,titulo,categoria', order: null }),
      plano.value ? null : db.get('organizacoes', org, 'plano_id').then(r => db.get('planos', r.plano_id)),
      db.list('frescor', { eq: { organizacao_id: org }, order: null }).catch(() => []),
    ])
    if (ex.error) throw ex.error
    conexoes.value = cx; execucoes.value = ex.data || []; rodando.value = rd
    fontes.value = fo; destinos.value = de; membros.value = me; frescor.value = fr
    if (cn) conectores.value = Object.fromEntries(cn.map(c => [c.id, c]))
    if (o) plano.value = o
    if (!store.semCreditos) creditos.value = await db.rpc('creditos_resumo', { p_org: org }).catch(() => null)
    atualizado.value = new Date(); erro.value = ''
  } catch (e) { erro.value = e.message } finally { carregando.value = false }
}
onMounted(() => { carregar(); timer = setInterval(carregar, 15000) })
onUnmounted(() => clearInterval(timer))

// ---------------------------------------------------------------- números
const nomeConexao = computed(() => Object.fromEntries(conexoes.value.map(c => [c.id, c.nome])))
const ultima = computed(() => {
  const m = {}
  for (const e of execucoes.value) if (!m[e.conexao_id] && !['pendente', 'executando'].includes(e.status)) m[e.conexao_id] = e
  return m
})
const hojeIni = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d }
const mesIni = () => { const d = new Date(); d.setDate(1); d.setHours(0, 0, 0, 0); return d }
const hoje = computed(() => execucoes.value.filter(e => new Date(e.criada_em) >= hojeIni()))
const semana = computed(() => execucoes.value.filter(e => new Date(e.criada_em) >= new Date(Date.now() - 7 * 86400000) && ['ok', 'falhou'].includes(e.status)))
const sucesso7 = computed(() => (semana.value.length ? Math.round(100 * semana.value.filter(e => e.status === 'ok').length / semana.value.length) : null))
const linhasMes = computed(() => execucoes.value.filter(e => e.status === 'ok' && new Date(e.criada_em) >= mesIni()).reduce((s, e) => s + Number(e.linhas), 0))
const ativas = computed(() => conexoes.value.filter(c => c.ativa).length)
const comFalha = computed(() => conexoes.value.filter(c => ultima.value[c.id]?.status === 'falhou'))
const semRodar = computed(() => conexoes.value.filter(c => c.ativa && !ultima.value[c.id]))
const recursosComErro = computed(() => [
  ...fontes.value.filter(f => f.ultimo_teste_ok === false).map(f => ({ ...f, tipo: 'fonte', link: `/app/fontes/${f.id}` })),
  ...destinos.value.filter(d => d.ultimo_teste_ok === false).map(d => ({ ...d, tipo: 'destino', link: `/app/destinos/${d.id}` })),
])

// Frescor: por conexão, o stream mais desatualizado (o registro mais recente mais antigo)
const frescorDe = computed(() => {
  const m = {}
  for (const f of frescor.value) {
    const x = m[f.conexao_id] || (m[f.conexao_id] = { streams: [], pior: null, semData: 0 })
    x.streams.push(f)
    if (!f.dado_mais_recente) x.semData++
    else if (!x.pior || new Date(f.dado_mais_recente) < new Date(x.pior.dado_mais_recente)) x.pior = f
  }
  return m
})
const horas = (v) => (Date.now() - new Date(v)) / 3600000
const nivelFrescor = (f) => (!f?.pior ? '' : horas(f.pior.dado_mais_recente) <= 24 ? 'ok' : horas(f.pior.dado_mais_recente) <= 72 ? 'aviso' : 'erro')
const tituloFrescor = (f) => f?.streams.map(s => `${s.stream}: ${s.dado_mais_recente ? fmt.data(s.dado_mais_recente) + ' (' + s.coluna + ')' : $t('sem coluna de data · lido ') + fmt.relativo(s.lido_em)}`).join('\n')
const desatualizadas = computed(() => conexoes.value.filter(c => c.ativa && nivelFrescor(frescorDe.value[c.id]) === 'erro'))

// Gráfico: execuções por dia (ok e falha)
const porDia = computed(() => {
  const dias = []
  for (let i = DIAS - 1; i >= 0; i--) {
    const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - i)
    dias.push({ d, chave: d.toDateString(), ok: 0, falhou: 0 })
  }
  const idx = Object.fromEntries(dias.map((x, i) => [x.chave, i]))
  for (const e of execucoes.value) {
    const i = idx[new Date(e.criada_em).toDateString()]
    if (i !== undefined && (e.status === 'ok' || e.status === 'falhou')) dias[i][e.status]++
  }
  const max = Math.max(1, ...dias.map(x => x.ok + x.falhou))
  return dias.map(x => ({ ...x, hOk: (x.ok / max) * 100, hFalha: (x.falhou / max) * 100,
    rot: x.d.toLocaleDateString(LOCALE, { day: '2-digit', month: '2-digit' }) }))
})

// Tabela de saúde: falhas primeiro, depois sem execução, depois o resto
const saude = computed(() => {
  const peso = (c) => (!c.ativa ? 3 : ultima.value[c.id]?.status === 'falhou' ? 0 : !ultima.value[c.id] ? 1 : 2)
  return [...conexoes.value].sort((a, b) => peso(a) - peso(b) || a.nome.localeCompare(b.nome))
})
const falhasRecentes = computed(() => execucoes.value.filter(e => e.status === 'falhou').slice(0, 8))
// Agendadas: com horário calculado primeiro; as que o worker ainda vai calcular vêm depois.
const proximas = computed(() => conexoes.value.filter(c => c.ativa && c.agenda)
  .sort((a, b) => (a.proxima_execucao ? new Date(a.proxima_execucao) : Infinity) - (b.proxima_execucao ? new Date(b.proxima_execucao) : Infinity))
  .slice(0, 8))
// Cron em português: "*/15 * * * *" → "A cada 15 min", "0 7 * * 1-5" → "Dias úteis às 07:00"
function cronTexto(cron) {
  const p = (cron || '').trim().split(/\s+/)
  if (p.length !== 5) return cron
  const [mi, h, dm, me, ds] = p
  const hora = (hh, mm) => `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`
  if (dm !== '*' || me !== '*') return cron
  if (/^\*\/\d+$/.test(mi) && h === '*' && ds === '*') return $t('A cada {v0} min', { v0: (mi.slice(2)) })
  if (/^\d+$/.test(mi) && h === '*' && ds === '*') return $t('A cada hora')
  if (/^\d+$/.test(mi) && /^\*\/\d+$/.test(h) && ds === '*') return $t('A cada {v0} horas', { v0: (h.slice(2)) })
  if (/^\d+$/.test(mi) && /^\d+$/.test(h)) {
    if (ds === '*') return $t('Todo dia às {v0}', { v0: (hora(h, mi)) })
    if (ds === '1-5') return $t('Dias úteis às {v0}', { v0: (hora(h, mi)) })
    const DIAS_S = ['domingo', 'segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado']
    if (/^[0-6]$/.test(ds)) return $t('Toda {v0} às {v1}', { v0: (DIAS_S[ds]), v1: (hora(h, mi)) })
  }
  return cron
}
const agendaTxt = (c) => AGENDAS.find(a => a.cron === c.agenda)?.label || (c.agenda ? cronTexto(c.agenda) : $t('Manual'))
const daqui = (v) => {
  const s = Math.round((new Date(v) - Date.now()) / 1000)
  if (s <= 60) return $t('agora')
  if (s < 3600) return $t('em {v0} min', { v0: (Math.round(s / 60)) })
  if (s < 86400) return $t('em {v0} h', { v0: (Math.round(s / 3600)) })
  return fmt.data(v)
}
const papeis = computed(() => {
  const m = {}
  for (const x of membros.value) m[x.papel] = (m[x.papel] || 0) + 1
  return Object.entries(m).map(([p, n]) => `${n} ${nomePapel(p)}`).join(' · ')
})
const pct = (a, b) => (b ? Math.min(100, Math.round((a / b) * 100)) : 0)
const ir = (p) => router.push(p)
</script>

<template>
  <section class="painel">
    <Cabecalho :titulo="$t('Painel')" :subtitulo="$t('Tudo de {v0} numa tela. Atualiza sozinho a cada 15 segundos{v1}.', { v0: (store.org?.nome || $t('sua organização')), v1: (atualizado ? ' · ' + atualizado.toLocaleTimeString(LOCALE, { hour: '2-digit', minute: '2-digit' }) : '') })">
      <router-link v-if="store.podeEditar" to="/app/conexoes/nova" class="btn btn-primario">{{ $t('+ Nova conexão') }}</router-link>
    </Cabecalho>
    <p v-if="erro" class="alerta">{{ erro }}</p>

    <!-- Atenção -->
    <div v-if="comFalha.length || recursosComErro.length || desatualizadas.length" class="cartao atencao">
      <strong>{{ $t('Precisa de atenção') }}</strong>
      <ul>
        <li v-for="c in comFalha" :key="c.id"><router-link :to="`/app/conexoes/${c.id}`">{{ c.nome }}</router-link>
          <span class="muted">{{ $t('falhou {p0}', { p0: (fmt.relativo(ultima[c.id].criada_em)) }) }}</span></li>
        <li v-for="c in desatualizadas" :key="'d' + c.id"><router-link :to="`/app/conexoes/${c.id}`">{{ c.nome }}</router-link>
          <span class="muted">{{ $t('dado mais recente da fonte é de {p0} ({p1})', { p0: (fmt.relativo(frescorDe[c.id].pior.dado_mais_recente)), p1: (frescorDe[c.id].pior.stream) }) }}</span></li>
        <li v-for="r in recursosComErro" :key="r.tipo + r.id"><router-link :to="r.link">{{ r.nome }}</router-link>
          <span class="muted">{{ r.tipo === 'fonte' ? $t('fonte sem acesso no último teste') : $t('destino sem acesso no último teste') }}</span></li>
      </ul>
    </div>

    <!-- Números -->
    <div class="kpis">
      <div class="cartao kpi clicavel" role="link" tabindex="0" @click="ir('/app/conexoes')" @keydown.enter="ir('/app/conexoes')" :title="$t('Ver conexões')">
        <span>{{ $t('Conexões ativas') }}</span><strong>{{ ativas }}<small> / {{ conexoes.length }}</small></strong>
        <small v-if="plano?.limite_conexoes" class="muted">{{ $t('limite {p0}', { p0: (plano.limite_conexoes) }) }}</small>
        <div v-if="plano?.limite_conexoes" class="barra"><i :style="{ width: pct(conexoes.length, plano.limite_conexoes) + '%' }" /></div>
      </div>
      <div class="cartao kpi">
        <span>{{ $t('Execuções hoje') }}</span><strong>{{ hoje.length }}</strong>
        <small><b class="t-ok">{{ hoje.filter(e => e.status === 'ok').length }} ok</b> · <b class="t-erro">{{ $t('{p0} falhas', { p0: (hoje.filter(e => e.status === 'falhou').length) }) }}</b> {{ $t('· {p0} agora', { p0: (rodando.length) }) }}</small>
      </div>
      <div class="cartao kpi">
        <span>{{ $t('Sucesso em 7 dias') }}</span><strong :class="{ 't-erro': sucesso7 !== null && sucesso7 < 90 }">{{ sucesso7 === null ? '—' : sucesso7 + '%' }}</strong>
        <small class="muted">{{ $t('{p0} execuções', { p0: (semana.length) }) }}</small>
      </div>
      <div class="cartao kpi">
        <span>{{ $t('Linhas no mês') }}</span><strong>{{ fmt.num(linhasMes) }}</strong>
        <small class="muted">{{ $t('sincronizadas com sucesso') }}</small>
      </div>
      <div v-if="creditos" class="cartao kpi clicavel" role="link" tabindex="0" @click="ir('/app/creditos')" @keydown.enter="ir('/app/creditos')" :title="$t('Ver créditos')">
        <span>{{ $t('Créditos') }}</span><strong>{{ fmt.num(creditos.saldo) }}</strong>
        <small class="muted">{{ $t('{p0} usados no mês · renova {p1}', { p0: (fmt.num(creditos.consumo_mes)), p1: (new Date(creditos.renova_em + 'T12:00').toLocaleDateString(LOCALE)) }) }}</small>
      </div>
      <div class="cartao kpi clicavel" role="link" tabindex="0" @click="ir('/app/configuracoes')" @keydown.enter="ir('/app/configuracoes')" :title="$t('Ver usuários')">
        <span>{{ $t('Usuários') }}</span><strong>{{ membros.length }}<small v-if="plano?.limite_usuarios"> / {{ plano.limite_usuarios }}</small></strong>
        <small class="muted">{{ papeis || '—' }}</small>
        <div v-if="plano?.limite_usuarios" class="barra"><i :style="{ width: pct(membros.length, plano.limite_usuarios) + '%' }" /></div>
      </div>
    </div>
    <p v-if="plano?.limite_usuarios && (membros.length >= plano.limite_usuarios || conexoes.length >= (plano.limite_conexoes || Infinity))" class="muted limite">
      {{ $t('Você chegou ao limite {p0}. Para mais usuários, conexões ou várias equipes,', { p0: (store.nuvem ? $t('do plano') : $t('da versão Community')) }) }}
      <a :href="SITE_PRECOS" target="_blank" rel="noopener">{{ $t('veja os planos') }}</a>.</p>

    <!-- Gráfico + agora -->
    <div class="grade-2">
      <div class="cartao bloco">
        <h3>{{ $t('Execuções nos últimos {p0} dias', { p0: (DIAS) }) }}</h3>
        <div class="grafico" role="img" :aria-label="$t('Execuções por dia nos últimos {v0} dias', { v0: (DIAS) })">
          <div v-for="d in porDia" :key="d.chave" class="col" :title="`${d.rot}: ${d.ok} ok, ${d.falhou} falhas`">
            <div class="pilha"><i class="f" :style="{ height: d.hFalha + '%' }" /><i class="o" :style="{ height: d.hOk + '%' }" /></div>
            <small>{{ d.d.getDate() }}</small>
          </div>
        </div>
        <p class="legenda"><span><i class="o" /> {{ $t('Concluídas') }}</span><span><i class="f" /> {{ $t('Falhas') }}</span></p>
      </div>
      <div class="cartao bloco">
        <h3>{{ $t('Agora') }}</h3>
        <p v-if="!rodando.length" class="muted">{{ $t('Nada rodando no momento.') }}</p>
        <ul class="lista">
          <li v-for="e in rodando" :key="e.id" class="clicavel" @click="ir(`/app/conexoes/${e.conexao_id}`)">
            <strong>{{ nomeConexao[e.conexao_id] || $t('Conexão') }}</strong>
            <span class="linha"><StatusExecucao :execucao="e" /><small class="muted">{{ fmt.relativo(e.iniciada_em || e.criada_em) }}</small></span>
          </li>
        </ul>
        <h3 class="sub">{{ $t('Próximas execuções') }}</h3>
        <p v-if="!proximas.length" class="muted">{{ $t('Nenhuma conexão agendada.') }}</p>
        <ul class="lista">
          <li v-for="c in proximas" :key="c.id" class="clicavel" @click="ir(`/app/conexoes/${c.id}`)">
            <strong>{{ c.nome }}</strong><small class="muted">{{ c.proxima_execucao ? daqui(c.proxima_execucao) + ' · ' : '' }}{{ agendaTxt(c) }}</small>
          </li>
        </ul>
      </div>
    </div>

    <!-- Saúde das conexões -->
    <div class="cartao">
      <div class="cab-bloco"><h3>{{ $t('Saúde das conexões') }}</h3><router-link to="/app/conexoes" class="muted">{{ $t('Ver todas →') }}</router-link></div>
      <p v-if="!carregando && !conexoes.length" class="muted vazio-in">{{ $t('Nenhuma conexão ainda.') }}
        <router-link v-if="store.podeEditar" to="/app/conexoes/nova">{{ $t('Criar a primeira') }}</router-link></p>
      <div v-else class="rolagem"><table class="tabela">
        <thead><tr><th>{{ $t('Conexão') }}</th><th>{{ $t('Fonte → destino') }}</th><th>{{ $t('Última execução') }}</th><th :title="$t('Data do registro mais recente que veio da fonte')">{{ $t('Frescor') }}</th><th>{{ $t('Linhas') }}</th><th>{{ $t('Duração') }}</th><th>{{ $t('Frequência') }}</th></tr></thead>
        <tbody>
          <tr v-for="c in saude" :key="c.id" class="clicavel" :class="{ inativa: !c.ativa }" @click="ir(`/app/conexoes/${c.id}`)">
            <td><strong>{{ c.nome }}</strong><small v-if="!c.ativa" class="muted"> {{ $t('· pausada') }}</small></td>
            <td><span class="linha"><ConectorIcone :titulo="conectores[c.fonte?.conector]?.titulo" :categoria="conectores[c.fonte?.conector]?.categoria" :tamanho="20" />{{ c.fonte?.nome }}
              <span class="muted">→</span><ConectorIcone :titulo="conectores[c.destino?.conector]?.titulo" categoria="destino" :tamanho="20" />{{ c.destino?.nome }}</span></td>
            <td><span class="linha"><StatusExecucao :status="ultima[c.id]?.status || (c.ativa ? 'pendente' : '')" /><small class="muted">{{ ultima[c.id] ? fmt.relativo(ultima[c.id].criada_em) : $t('ainda não rodou') }}</small></span></td>
            <td :title="tituloFrescor(frescorDe[c.id])">
              <span v-if="frescorDe[c.id]?.pior" class="linha"><span class="ponto" :class="nivelFrescor(frescorDe[c.id])" />{{ fmt.relativo(frescorDe[c.id].pior.dado_mais_recente) }}</span>
              <small v-else-if="frescorDe[c.id]" class="muted">{{ $t('sem data na fonte') }}</small>
              <span v-else class="muted">—</span>
            </td>
            <td>{{ ultima[c.id] ? fmt.num(ultima[c.id].linhas) : '—' }}</td>
            <td class="muted">{{ ultima[c.id] ? fmt.duracao(ultima[c.id].iniciada_em, ultima[c.id].finalizada_em) : '—' }}</td>
            <td class="muted">{{ agendaTxt(c) }}</td>
          </tr>
        </tbody>
      </table></div>
    </div>

    <!-- Falhas, fontes e destinos -->
    <div class="grade-3">
      <div class="cartao bloco">
        <h3>{{ $t('Falhas recentes') }}</h3>
        <p v-if="!falhasRecentes.length" class="muted">{{ $t('Nenhuma falha nos últimos {p0} dias.', { p0: (DIAS) }) }}</p>
        <ul class="lista">
          <li v-for="e in falhasRecentes" :key="e.id" class="clicavel falha" @click="ir(`/app/conexoes/${e.conexao_id}`)">
            <span class="linha"><strong>{{ nomeConexao[e.conexao_id] || $t('Conexão') }}</strong><small class="muted">{{ fmt.data(e.criada_em) }}</small></span>
            <small class="muted">{{ store.superAdmin || !store.nuvem ? (e.erro || $t('sem detalhe')).slice(0, 160) : mensagemCliente(e.erro) }}</small>
          </li>
        </ul>
      </div>
      <div class="cartao bloco">
        <div class="cab-bloco"><h3>{{ $t('Fontes') }}</h3>
          <router-link to="/app/fontes" class="muted ver">{{ fontes.length === 1 ? $t('1 fonte') : $t('{n} fontes', { n: fontes.length }) }} →</router-link></div>
        <p v-if="!fontes.length" class="muted">{{ $t('Nenhuma fonte cadastrada') }}.</p>
        <ul class="lista">
          <li v-for="f in fontes.slice(0, 8)" :key="'f' + f.id" class="clicavel" @click="ir(`/app/fontes/${f.id}`)">
            <span class="linha"><ConectorIcone :titulo="conectores[f.conector]?.titulo" :categoria="conectores[f.conector]?.categoria" :tamanho="20" /><strong>{{ f.nome }}</strong></span>
            <small :class="f.ultimo_teste_ok === false ? 't-erro' : 'muted'">{{ f.ultimo_teste_ok === false ? $t('sem acesso') : f.ultimo_teste_ok ? $t('acesso ok') : $t('não testada') }}</small>
          </li>
        </ul>
        <p v-if="semRodar.length" class="muted aviso-in">{{ $t('{p0} conexão(ões) ativa(s) ainda sem nenhuma execução.', { p0: (semRodar.length) }) }}</p>
      </div>
      <div class="cartao bloco">
        <div class="cab-bloco"><h3>{{ $t('Destinos') }}</h3>
          <router-link to="/app/destinos" class="muted ver">{{ destinos.length === 1 ? $t('1 destino') : $t('{n} destinos', { n: destinos.length }) }} →</router-link></div>
        <p v-if="!destinos.length" class="muted">{{ $t('Nenhum destino cadastrado') }}.</p>
        <ul class="lista">
          <li v-for="d in destinos.slice(0, 8)" :key="'d' + d.id" class="clicavel" @click="ir(`/app/destinos/${d.id}`)">
            <span class="linha"><ConectorIcone :titulo="conectores[d.conector]?.titulo" categoria="destino" :tamanho="20" /><strong>{{ d.nome }}</strong></span>
            <small :class="d.ultimo_teste_ok === false ? 't-erro' : 'muted'">{{ d.ultimo_teste_ok === false ? $t('sem acesso') : d.ultimo_teste_ok ? $t('acesso ok') : $t('não testado') }}</small>
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>

<style scoped>
.painel { display: flex; flex-direction: column; gap: 16px; }
.atencao { border-left: 4px solid var(--erro); background: var(--erro-claro); padding: 14px 18px; }
.atencao ul { margin: 6px 0 0; padding-left: 18px; }
.atencao li { margin: 2px 0; }
.atencao .muted { margin-left: 6px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }
.kpi { padding: 16px 18px; display: flex; flex-direction: column; gap: 4px; }
.kpi.clicavel { position: relative; cursor: pointer; transition: border-color .15s, box-shadow .15s, transform .15s; }
.kpi.clicavel::after { content: '→'; position: absolute; top: 14px; right: 16px; color: var(--texto-3); font-size: 15px; transition: transform .15s, color .15s; }
.kpi.clicavel:hover, .kpi.clicavel:focus-visible { border-color: var(--primaria); box-shadow: 0 4px 14px rgba(91, 85, 240, .12); transform: translateY(-1px); outline: none; }
.kpi.clicavel:hover::after, .kpi.clicavel:focus-visible::after { color: var(--primaria); transform: translateX(3px); }
.kpi > span { color: var(--texto-2); font-size: 13px; }
.kpi strong { font-size: 28px; font-weight: 650; letter-spacing: -.02em; font-variant-numeric: tabular-nums; }
.kpi strong small { font-size: 15px; color: var(--texto-3); font-weight: 500; }
.kpi > small { font-size: 12.5px; }
.barra { height: 5px; background: var(--fundo); border-radius: 99px; overflow: hidden; margin-top: 6px; }
.barra i { display: block; height: 100%; background: var(--primaria); border-radius: 99px; }
.limite { margin: -4px 0 0; }
.t-ok { color: var(--ok); font-weight: 600; }
.t-erro { color: var(--erro); font-weight: 600; }
.grade-2 { display: grid; grid-template-columns: 1.4fr 1fr; gap: 16px; }
@media (max-width: 980px) { .grade-2 { grid-template-columns: 1fr; } }
.grade-3 { display: grid; grid-template-columns: 1.4fr 1fr 1fr; gap: 16px; align-items: start; }
@media (max-width: 1180px) { .grade-3 { grid-template-columns: 1fr 1fr; } .grade-3 > :first-child { grid-column: 1 / -1; } }
@media (max-width: 720px) { .grade-3 { grid-template-columns: 1fr; } }
.ver { font-size: 13px; }
.ver:hover { color: var(--primaria); }
.lista li.clicavel:hover strong { color: var(--primaria); }
.bloco { padding: 16px 18px; }
.bloco h3, .cab-bloco h3 { font-size: 15px; margin: 0 0 12px; }
.bloco h3.sub { margin-top: 18px; }
.cab-bloco { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; padding: 14px 18px 0; }
.bloco .cab-bloco { padding: 0; }
.vazio-in { padding: 0 18px 16px; }
.grafico { display: flex; align-items: flex-end; gap: 6px; height: 160px; padding-top: 4px; }
.col { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 4px; height: 100%; }
.pilha { flex: 1; width: 100%; max-width: 28px; display: flex; flex-direction: column; justify-content: flex-end; border-radius: 4px; overflow: hidden; background: var(--fundo); }
.pilha i { display: block; width: 100%; }
.o { background: var(--primaria); }
.f { background: var(--erro); }
.col small { font-size: 11px; color: var(--texto-3); }
.legenda { display: flex; gap: 16px; margin: 10px 0 0; font-size: 12.5px; color: var(--texto-2); }
.legenda i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
.lista { list-style: none; margin: 0; padding: 0; }
.lista li { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 8px 0; border-top: 1px solid var(--linha); }
.lista li:first-child { border-top: 0; }
.lista li small { text-align: right; }
.lista li.falha { flex-direction: column; align-items: stretch; gap: 2px; }
.lista li.falha .linha { justify-content: space-between; }
.lista li.falha > small { text-align: left; }
.rolagem { overflow-x: auto; }
.tabela td .linha { flex-wrap: nowrap; white-space: nowrap; }
.inativa { opacity: .55; }
.ponto { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--texto-3); }
.ponto.ok { background: var(--ok); } .ponto.aviso { background: var(--aviso); } .ponto.erro { background: var(--erro); }
.aviso-in { margin: 12px 0 0; font-size: 13px; }
</style>
