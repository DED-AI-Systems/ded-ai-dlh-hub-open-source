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
const tituloFrescor = (f) => f?.streams.map(s => `${s.stream}: ${s.dado_mais_recente ? fmt.data(s.dado_mais_recente) + ' (' + s.coluna + ')' : 'sem coluna de data · lido ' + fmt.relativo(s.lido_em)}`).join('\n')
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
    rot: x.d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) }))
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
  if (/^\*\/\d+$/.test(mi) && h === '*' && ds === '*') return `A cada ${mi.slice(2)} min`
  if (/^\d+$/.test(mi) && h === '*' && ds === '*') return 'A cada hora'
  if (/^\d+$/.test(mi) && /^\*\/\d+$/.test(h) && ds === '*') return `A cada ${h.slice(2)} horas`
  if (/^\d+$/.test(mi) && /^\d+$/.test(h)) {
    if (ds === '*') return `Todo dia às ${hora(h, mi)}`
    if (ds === '1-5') return `Dias úteis às ${hora(h, mi)}`
    const DIAS_S = ['domingo', 'segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado']
    if (/^[0-6]$/.test(ds)) return `Toda ${DIAS_S[ds]} às ${hora(h, mi)}`
  }
  return cron
}
const agendaTxt = (c) => AGENDAS.find(a => a.cron === c.agenda)?.label || (c.agenda ? cronTexto(c.agenda) : 'Manual')
const daqui = (v) => {
  const s = Math.round((new Date(v) - Date.now()) / 1000)
  if (s <= 60) return 'agora'
  if (s < 3600) return `em ${Math.round(s / 60)} min`
  if (s < 86400) return `em ${Math.round(s / 3600)} h`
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
    <Cabecalho titulo="Painel" :subtitulo="`Tudo de ${store.org?.nome || 'sua organização'} numa tela. Atualiza sozinho a cada 15 segundos${atualizado ? ' · ' + atualizado.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : ''}.`">
      <router-link v-if="store.podeEditar" to="/app/conexoes/nova" class="btn btn-primario">+ Nova conexão</router-link>
    </Cabecalho>
    <p v-if="erro" class="alerta">{{ erro }}</p>

    <!-- Atenção -->
    <div v-if="comFalha.length || recursosComErro.length || desatualizadas.length" class="cartao atencao">
      <strong>Precisa de atenção</strong>
      <ul>
        <li v-for="c in comFalha" :key="c.id"><router-link :to="`/app/conexoes/${c.id}`">{{ c.nome }}</router-link>
          <span class="muted">falhou {{ fmt.relativo(ultima[c.id].criada_em) }}</span></li>
        <li v-for="c in desatualizadas" :key="'d' + c.id"><router-link :to="`/app/conexoes/${c.id}`">{{ c.nome }}</router-link>
          <span class="muted">dado mais recente da fonte é de {{ fmt.relativo(frescorDe[c.id].pior.dado_mais_recente) }} ({{ frescorDe[c.id].pior.stream }})</span></li>
        <li v-for="r in recursosComErro" :key="r.tipo + r.id"><router-link :to="r.link">{{ r.nome }}</router-link>
          <span class="muted">{{ r.tipo === 'fonte' ? 'fonte' : 'destino' }} sem acesso no último teste</span></li>
      </ul>
    </div>

    <!-- Números -->
    <div class="kpis">
      <div class="cartao kpi clicavel" @click="ir('/app/conexoes')">
        <span>Conexões ativas</span><strong>{{ ativas }}<small> / {{ conexoes.length }}</small></strong>
        <small v-if="plano?.limite_conexoes" class="muted">limite {{ plano.limite_conexoes }}</small>
        <div v-if="plano?.limite_conexoes" class="barra"><i :style="{ width: pct(conexoes.length, plano.limite_conexoes) + '%' }" /></div>
      </div>
      <div class="cartao kpi">
        <span>Execuções hoje</span><strong>{{ hoje.length }}</strong>
        <small><b class="t-ok">{{ hoje.filter(e => e.status === 'ok').length }} ok</b> · <b class="t-erro">{{ hoje.filter(e => e.status === 'falhou').length }} falhas</b> · {{ rodando.length }} agora</small>
      </div>
      <div class="cartao kpi">
        <span>Sucesso em 7 dias</span><strong :class="{ 't-erro': sucesso7 !== null && sucesso7 < 90 }">{{ sucesso7 === null ? '—' : sucesso7 + '%' }}</strong>
        <small class="muted">{{ semana.length }} execuções</small>
      </div>
      <div class="cartao kpi">
        <span>Linhas no mês</span><strong>{{ fmt.num(linhasMes) }}</strong>
        <small class="muted">sincronizadas com sucesso</small>
      </div>
      <div v-if="creditos" class="cartao kpi clicavel" @click="ir('/app/creditos')">
        <span>Créditos</span><strong>{{ fmt.num(creditos.saldo) }}</strong>
        <small class="muted">{{ fmt.num(creditos.consumo_mes) }} usados no mês · renova {{ new Date(creditos.renova_em + 'T12:00').toLocaleDateString('pt-BR') }}</small>
      </div>
      <div class="cartao kpi clicavel" @click="ir('/app/configuracoes')">
        <span>Usuários</span><strong>{{ membros.length }}<small v-if="plano?.limite_usuarios"> / {{ plano.limite_usuarios }}</small></strong>
        <small class="muted">{{ papeis || '—' }}</small>
        <div v-if="plano?.limite_usuarios" class="barra"><i :style="{ width: pct(membros.length, plano.limite_usuarios) + '%' }" /></div>
      </div>
    </div>
    <p v-if="plano?.limite_usuarios && (membros.length >= plano.limite_usuarios || conexoes.length >= (plano.limite_conexoes || Infinity))" class="muted limite">
      Você chegou ao limite {{ store.nuvem ? 'do plano' : 'da versão Community' }}. Para mais usuários, conexões ou várias equipes,
      <a :href="SITE_PRECOS" target="_blank" rel="noopener">veja os planos</a>.</p>

    <!-- Gráfico + agora -->
    <div class="grade-2">
      <div class="cartao bloco">
        <h3>Execuções nos últimos {{ DIAS }} dias</h3>
        <div class="grafico" role="img" :aria-label="`Execuções por dia nos últimos ${DIAS} dias`">
          <div v-for="d in porDia" :key="d.chave" class="col" :title="`${d.rot}: ${d.ok} ok, ${d.falhou} falhas`">
            <div class="pilha"><i class="f" :style="{ height: d.hFalha + '%' }" /><i class="o" :style="{ height: d.hOk + '%' }" /></div>
            <small>{{ d.rot.slice(0, 2) }}</small>
          </div>
        </div>
        <p class="legenda"><span><i class="o" /> Concluídas</span><span><i class="f" /> Falhas</span></p>
      </div>
      <div class="cartao bloco">
        <h3>Agora</h3>
        <p v-if="!rodando.length" class="muted">Nada rodando no momento.</p>
        <ul class="lista">
          <li v-for="e in rodando" :key="e.id" class="clicavel" @click="ir(`/app/conexoes/${e.conexao_id}`)">
            <strong>{{ nomeConexao[e.conexao_id] || 'Conexão' }}</strong>
            <span class="linha"><StatusExecucao :execucao="e" /><small class="muted">{{ fmt.relativo(e.iniciada_em || e.criada_em) }}</small></span>
          </li>
        </ul>
        <h3 class="sub">Próximas execuções</h3>
        <p v-if="!proximas.length" class="muted">Nenhuma conexão agendada.</p>
        <ul class="lista">
          <li v-for="c in proximas" :key="c.id" class="clicavel" @click="ir(`/app/conexoes/${c.id}`)">
            <strong>{{ c.nome }}</strong><small class="muted">{{ c.proxima_execucao ? daqui(c.proxima_execucao) + ' · ' : '' }}{{ agendaTxt(c) }}</small>
          </li>
        </ul>
      </div>
    </div>

    <!-- Saúde das conexões -->
    <div class="cartao">
      <div class="cab-bloco"><h3>Saúde das conexões</h3><router-link to="/app/conexoes" class="muted">Ver todas →</router-link></div>
      <p v-if="!carregando && !conexoes.length" class="muted vazio-in">Nenhuma conexão ainda.
        <router-link v-if="store.podeEditar" to="/app/conexoes/nova">Criar a primeira</router-link></p>
      <div v-else class="rolagem"><table class="tabela">
        <thead><tr><th>Conexão</th><th>Fonte → destino</th><th>Última execução</th><th title="Data do registro mais recente que veio da fonte">Frescor</th><th>Linhas</th><th>Duração</th><th>Frequência</th></tr></thead>
        <tbody>
          <tr v-for="c in saude" :key="c.id" class="clicavel" :class="{ inativa: !c.ativa }" @click="ir(`/app/conexoes/${c.id}`)">
            <td><strong>{{ c.nome }}</strong><small v-if="!c.ativa" class="muted"> · pausada</small></td>
            <td><span class="linha"><ConectorIcone :titulo="conectores[c.fonte?.conector]?.titulo" :categoria="conectores[c.fonte?.conector]?.categoria" :tamanho="20" />{{ c.fonte?.nome }}
              <span class="muted">→</span><ConectorIcone :titulo="conectores[c.destino?.conector]?.titulo" categoria="destino" :tamanho="20" />{{ c.destino?.nome }}</span></td>
            <td><span class="linha"><StatusExecucao :status="ultima[c.id]?.status || (c.ativa ? 'pendente' : '')" /><small class="muted">{{ ultima[c.id] ? fmt.relativo(ultima[c.id].criada_em) : 'ainda não rodou' }}</small></span></td>
            <td :title="tituloFrescor(frescorDe[c.id])">
              <span v-if="frescorDe[c.id]?.pior" class="linha"><span class="ponto" :class="nivelFrescor(frescorDe[c.id])" />{{ fmt.relativo(frescorDe[c.id].pior.dado_mais_recente) }}</span>
              <small v-else-if="frescorDe[c.id]" class="muted">sem data na fonte</small>
              <span v-else class="muted">—</span>
            </td>
            <td>{{ ultima[c.id] ? fmt.num(ultima[c.id].linhas) : '—' }}</td>
            <td class="muted">{{ ultima[c.id] ? fmt.duracao(ultima[c.id].iniciada_em, ultima[c.id].finalizada_em) : '—' }}</td>
            <td class="muted">{{ agendaTxt(c) }}</td>
          </tr>
        </tbody>
      </table></div>
    </div>

    <!-- Falhas, fontes/destinos -->
    <div class="grade-2">
      <div class="cartao bloco">
        <h3>Falhas recentes</h3>
        <p v-if="!falhasRecentes.length" class="muted">Nenhuma falha nos últimos {{ DIAS }} dias.</p>
        <ul class="lista">
          <li v-for="e in falhasRecentes" :key="e.id" class="clicavel falha" @click="ir(`/app/conexoes/${e.conexao_id}`)">
            <span class="linha"><strong>{{ nomeConexao[e.conexao_id] || 'Conexão' }}</strong><small class="muted">{{ fmt.data(e.criada_em) }}</small></span>
            <small class="muted">{{ store.superAdmin || !store.nuvem ? (e.erro || 'sem detalhe').slice(0, 160) : mensagemCliente(e.erro) }}</small>
          </li>
        </ul>
      </div>
      <div class="cartao bloco">
        <div class="cab-bloco"><h3>Fontes e destinos</h3>
          <span class="muted">{{ fontes.length }} {{ fontes.length === 1 ? 'fonte' : 'fontes' }} · {{ destinos.length }} {{ destinos.length === 1 ? 'destino' : 'destinos' }}</span></div>
        <ul class="lista">
          <li v-for="f in fontes.slice(0, 6)" :key="'f' + f.id" class="clicavel" @click="ir(`/app/fontes/${f.id}`)">
            <span class="linha"><ConectorIcone :titulo="conectores[f.conector]?.titulo" :categoria="conectores[f.conector]?.categoria" :tamanho="20" /><strong>{{ f.nome }}</strong></span>
            <small :class="f.ultimo_teste_ok === false ? 't-erro' : 'muted'">{{ f.ultimo_teste_ok === false ? 'sem acesso' : f.ultimo_teste_ok ? 'acesso ok' : 'não testada' }} · fonte</small>
          </li>
          <li v-for="d in destinos.slice(0, 6)" :key="'d' + d.id" class="clicavel" @click="ir(`/app/destinos/${d.id}`)">
            <span class="linha"><ConectorIcone :titulo="conectores[d.conector]?.titulo" categoria="destino" :tamanho="20" /><strong>{{ d.nome }}</strong></span>
            <small :class="d.ultimo_teste_ok === false ? 't-erro' : 'muted'">{{ d.ultimo_teste_ok === false ? 'sem acesso' : d.ultimo_teste_ok ? 'acesso ok' : 'não testado' }} · destino</small>
          </li>
        </ul>
        <p v-if="semRodar.length" class="muted aviso-in">{{ semRodar.length }} conexão(ões) ativa(s) ainda sem nenhuma execução.</p>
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
