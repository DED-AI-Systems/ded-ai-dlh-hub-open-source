<script setup>
// Nova conexão em 4 passos, como no Airbyte: fonte → destino → streams → configurações.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Cabecalho from '../../components/Cabecalho.vue'
import ConectorIcone from '../../components/ConectorIcone.vue'
import EditorStreams from '../../components/EditorStreams.vue'
import PoliticaPii from '../../components/PoliticaPii.vue'
import { db, tarefa, AGENDAS } from '../../supabase.js'
import { store } from '../../store.js'
import { t as $t } from '../../i18n.js'

const router = useRouter()
const passo = ref(1)
const fontes = ref([])
const destinos = ref([])
const conectores = ref({})
const fonte = ref(null)
const destino = ref(null)
const streams = ref([])
const nome = ref('')
const agenda = ref('0 6 * * *')
const politica = ref('hash')
const excecoes = ref({})
const erro = ref('')
const ocupado = ref('')

onMounted(async () => {
  try {
    const [f, d, c] = await Promise.all([
      db.list('fontes', { eq: { organizacao_id: store.orgId }, order: 'nome', asc: true }),
      db.list('destinos', { eq: { organizacao_id: store.orgId }, order: 'nome', asc: true }),
      db.list('conectores', { select: 'id,titulo,categoria', order: null }),
    ])
    fontes.value = f; destinos.value = d; conectores.value = Object.fromEntries(c.map(x => [x.id, x]))
  } catch (e) { erro.value = e.message }
})

const catalogo = computed(() => fonte.value?.catalogo?.streams || [])
const PASSOS = [$t('Fonte'), $t('Destino'), $t('Streams'), $t('Configurações')]

async function listarStreams() {
  erro.value = ''; ocupado.value = $t('Lendo as tabelas da fonte…')
  try {
    await tarefa('listar_streams', fonte.value.id)
    fonte.value = await db.get('fontes', fonte.value.id)
    const atuais = Object.fromEntries(streams.value.map(s => [s.name, s]))
    streams.value = catalogo.value.map(s => atuais[s.name] || ({ name: s.name, selected: catalogo.value.length <= 20,
      sync_mode: s.supports_incremental && s.cursor_candidates?.length ? 'incremental' : 'full_refresh',
      cursor: s.cursor_candidates?.[0] || null, primary_key: s.primary_key }))
  } catch (e) { erro.value = e.message } finally { ocupado.value = '' }
}

async function irPara(n) {
  if (n === 3) {
    nome.value = nome.value || `${fonte.value.nome} → ${destino.value.nome}`
    passo.value = 3
    if (!catalogo.value.length) await listarStreams()
    else if (!streams.value.length) {
      streams.value = catalogo.value.map(s => ({ name: s.name, selected: catalogo.value.length <= 20, sync_mode: 'full_refresh', cursor: null, primary_key: s.primary_key }))
    }
    return
  }
  passo.value = n
}

async function criar(executar) {
  erro.value = ''; ocupado.value = $t('Criando a conexão…')
  try {
    const c = await db.insert('conexoes', { organizacao_id: store.orgId, nome: nome.value, fonte_id: fonte.value.id,
      destino_id: destino.value.id, streams: streams.value, agenda: agenda.value, politica_pii: politica.value, excecoes_pii: excecoes.value })
    if (executar) await db.rpc('executar_conexao', { p_conexao: c.id })
    router.push(`/app/conexoes/${c.id}`)
  } catch (e) { erro.value = e.message } finally { ocupado.value = '' }
}
</script>

<template>
  <section>
    <Cabecalho :titulo="$t('Nova conexão')" voltar="/app/conexoes" />
    <ol class="passos">
      <li v-for="(p, i) in PASSOS" :key="p" :class="{ atual: passo === i + 1, feito: passo > i + 1 }">
        <span>{{ passo > i + 1 ? '✓' : i + 1 }}</span>{{ p }}
      </li>
    </ol>
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <p v-if="ocupado" class="alerta info">{{ ocupado }}</p>

    <div v-if="passo === 1" class="cartao cartao-in">
      <div class="linha"><h3>{{ $t('Escolha a fonte') }}</h3><span class="espaco" /><router-link to="/app/fontes/nova" class="btn btn-p">{{ $t('+ Nova fonte') }}</router-link></div>
      <div class="lista-escolha">
        <button v-for="f in fontes" :key="f.id" class="escolha" :class="{ sel: fonte?.id === f.id }" @click="fonte = f; streams = []; irPara(2)">
          <ConectorIcone :titulo="conectores[f.conector]?.titulo" :categoria="conectores[f.conector]?.categoria" />
          <span><strong>{{ f.nome }}</strong><small>{{ conectores[f.conector]?.titulo }}</small></span>
          <span v-if="f.ultimo_teste_ok === false" class="selo erro">{{ $t('Teste falhou') }}</span>
        </button>
      </div>
      <p v-if="!fontes.length" class="muted">{{ $t('Nenhuma fonte cadastrada. Crie uma primeiro.') }}</p>
    </div>

    <div v-if="passo === 2" class="cartao cartao-in">
      <div class="linha"><h3>{{ $t('Escolha o destino') }}</h3><span class="espaco" /><router-link to="/app/destinos/nova" class="btn btn-p">{{ $t('+ Novo destino') }}</router-link></div>
      <div class="lista-escolha">
        <button v-for="d in destinos" :key="d.id" class="escolha" :class="{ sel: destino?.id === d.id }" @click="destino = d; irPara(3)">
          <ConectorIcone :titulo="conectores[d.conector]?.titulo" categoria="destino" />
          <span><strong>{{ d.nome }}</strong><small>{{ conectores[d.conector]?.titulo }}</small></span>
        </button>
      </div>
      <p v-if="!destinos.length" class="muted">{{ $t('Nenhum destino cadastrado. Crie um primeiro.') }}</p>
      <button class="btn" style="margin-top:16px" @click="passo = 1">{{ $t('Voltar') }}</button>
    </div>

    <div v-if="passo === 3">
      <div class="linha" style="margin-bottom:12px">
        <p class="muted">{{ $t('Escolha o que copiar de') }} <strong>{{ fonte.nome }}</strong> {{ $t('e como.') }}</p>
        <span class="espaco" />
        <button class="btn btn-p" :disabled="!!ocupado" @click="listarStreams">{{ $t('Atualizar lista') }}</button>
      </div>
      <EditorStreams v-model="streams" :catalogo="catalogo" />
      <div class="linha rodape">
        <button class="btn" @click="passo = 2">{{ $t('Voltar') }}</button><span class="espaco" />
        <button class="btn btn-primario" :disabled="!streams.some(s => s.selected)" @click="passo = 4">{{ $t('Continuar') }}</button>
      </div>
    </div>

    <div v-if="passo === 4" class="cartao cartao-in estreito">
      <label class="campo"><span>{{ $t('Nome da conexão') }}</span><input v-model="nome" required /></label>
      <label class="campo"><span>{{ $t('Frequência') }}</span>
        <select v-model="agenda"><option v-for="a in AGENDAS" :key="a.cron" :value="a.cron">{{ a.label }}</option></select>
        <small>{{ $t('Horário de Brasília.') }}</small>
      </label>
      <h3 style="margin:8px 0">{{ $t('Dados pessoais (LGPD)') }}</h3>
      <PoliticaPii v-model:politica="politica" v-model:excecoes="excecoes" />
      <div class="linha rodape">
        <button class="btn" @click="passo = 3">{{ $t('Voltar') }}</button><span class="espaco" />
        <button class="btn" :disabled="!!ocupado || !nome" @click="criar(false)">{{ $t('Criar') }}</button>
        <button class="btn btn-primario" :disabled="!!ocupado || !nome" @click="criar(true)">{{ $t('Criar e sincronizar agora') }}</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.passos { display: flex; gap: 8px; list-style: none; padding: 0; margin: 0 0 20px; }
.passos li { display: flex; align-items: center; gap: 8px; padding: 6px 14px 6px 6px; border-radius: 99px; background: #ececf2; color: var(--texto-2); font-weight: 500; font-size: 14px; }
.passos li span { width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; background: #fff; font-size: 12px; }
.passos li.atual { background: var(--primaria); color: #fff; }
.passos li.atual span { color: var(--primaria); }
.passos li.feito span { background: var(--ok); color: #fff; }
.lista-escolha { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; margin-top: 14px; }
.escolha { display: flex; gap: 12px; align-items: center; padding: 12px; border: 1px solid var(--linha); border-radius: 10px; background: #fff; cursor: pointer; text-align: left; font: inherit; color: inherit; }
.escolha:hover, .escolha.sel { border-color: var(--primaria); }
.escolha small { display: block; color: var(--texto-2); font-size: 13px; }
.escolha .selo { margin-left: auto; }
.rodape { margin-top: 18px; }
.estreito { max-width: 760px; }
</style>
