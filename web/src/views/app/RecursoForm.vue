<script setup>
// Criar/editar fonte ou destino. Fonte nova pode virar um link para o cliente preencher o acesso.
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Cabecalho from '../../components/Cabecalho.vue'
import ConectorIcone from '../../components/ConectorIcone.vue'
import SeletorConector from '../../components/SeletorConector.vue'
import FormularioCampos from '../../components/FormularioCampos.vue'
import { db, erroDeTeste, fmt, supabase, tarefa, TempoEsgotado, TESTE_MS } from '../../supabase.js'
import { store } from '../../store.js'

const route = useRoute()
const router = useRouter()
const tipo = route.meta.tipo
const tabela = tipo === 'fonte' ? 'fontes' : 'destinos'
const id = route.params.id || null
const novo = !id

const conectores = ref([])
const conector = ref(null)
const item = ref(null)
const nome = ref('')
const valores = ref({})
const modo = ref('preencher')       // preencher | link
const mensagem = ref('')
const link = ref('')
const erro = ref('')
const ok = ref('')
const salvando = ref(false)
const testando = ref(false)
// Contagem do teste (no máximo 1 minuto): aparece no botão e na barra de progresso.
const restante = ref(0)
let relogio
function iniciarRelogio() {
  const fim = Date.now() + TESTE_MS
  restante.value = TESTE_MS / 1000
  clearInterval(relogio)
  relogio = setInterval(() => { restante.value = Math.max(0, Math.ceil((fim - Date.now()) / 1000)) }, 250)
}
function pararRelogio() { clearInterval(relogio); restante.value = 0 }
onUnmounted(pararRelogio)
const oque = computed(() => (tipo === 'fonte' ? 'a fonte' : 'o destino'))
const conexoesUsando = ref([])

const somenteLeitura = computed(() => !store.podeEditar)
const titulo = computed(() => novo ? (tipo === 'fonte' ? 'Nova fonte' : 'Novo destino') : item.value?.nome || '')

onMounted(async () => {
  try {
    conectores.value = await db.list('conectores', { eq: { tipo, ativo: true }, order: 'titulo', asc: true })
    if (!novo) {
      item.value = await db.get(tabela, id)
      conector.value = conectores.value.find(c => c.id === item.value.conector)
        || await db.get('conectores', item.value.conector)
      nome.value = item.value.nome
      valores.value = { ...item.value.config }
      conexoesUsando.value = await db.list('conexoes', { select: 'id,nome', eq: { [tipo === 'fonte' ? 'fonte_id' : 'destino_id']: id }, order: 'nome', asc: true })
    }
  } catch (e) { erro.value = e.message }
})

function escolher(c) { conector.value = c; nome.value = c.titulo; valores.value = {} }

function separar() {
  const config = {}, segredos = {}
  for (const c of conector.value.campos) {
    const v = valores.value[c.name]
    if (c.secret) { if (v !== undefined && v !== '') segredos[c.name] = v }
    else if (v !== undefined && v !== '') config[c.name] = v
  }
  return { config, segredos }
}

async function esperarTeste(desde) {
  const fim = Date.now() + TESTE_MS
  while (Date.now() < fim) {
    await new Promise(r => setTimeout(r, Math.min(1500, Math.max(0, fim - Date.now()))))
    const r = await db.get(tabela, item.value.id)
    if (r.ultimo_teste_em && new Date(r.ultimo_teste_em) >= desde) { item.value = r; return r }
  }
  // Ninguém respondeu em 1 minuto: a tarefa ainda está na fila ou rodando?
  const { data } = await supabase.from('tarefas').select('status').eq('alvo_id', item.value.id)
    .in('tipo', ['testar_fonte', 'testar_destino']).order('criada_em', { ascending: false }).limit(1)
  throw new TempoEsgotado(data?.[0]?.status || 'pendente')
}

async function salvar() {
  erro.value = ''; ok.value = ''; salvando.value = true
  try {
    if (novo && modo.value === 'link') {
      const token = await db.rpc('criar_pedido_credenciais', { p_organizacao: store.orgId, p_conector: conector.value.id,
        p_nome_fonte: nome.value, p_mensagem: mensagem.value, p_dias: 7 })
      link.value = `${location.origin}/credenciais/${token}`
      return
    }
    const { config, segredos } = separar()
    const desde = new Date(Date.now() - 2000)
    const novoId = await db.rpc(tipo === 'fonte' ? 'salvar_fonte' : 'salvar_destino', { p_id: id, p_organizacao: store.orgId,
      p_nome: nome.value, p_conector: conector.value.id, p_config: config, p_segredos: segredos })
    if (tipo === 'destino') await db.rpc('pedir_tarefa', { p_tipo: 'testar_destino', p_alvo: novoId })
    item.value = await db.get(tabela, novoId)
    if (novo) router.replace(`/app/${tabela}/${novoId}`)
    testando.value = true
    iniciarRelogio()
    const r = await esperarTeste(desde)
    if (r.ultimo_teste_ok) ok.value = 'Salvo e testado com sucesso.'
    else erro.value = `Salvo, mas o teste falhou: ${r.ultimo_teste_msg}`
  } catch (e) {
    erro.value = e instanceof TempoEsgotado ? `Salvo, mas ${erroDeTeste(e, oque.value).replace(/^E/, 'e')}` : e.message
  } finally { salvando.value = false; testando.value = false; pararRelogio() }
}

async function testar() {
  erro.value = ''; ok.value = ''; testando.value = true
  iniciarRelogio()
  try {
    const r = await tarefa(tipo === 'fonte' ? 'testar_fonte' : 'testar_destino', id, {}, { timeoutMs: TESTE_MS, erroNoPrazo: true })
    item.value = await db.get(tabela, id)
    if (r.ok) ok.value = r.mensagem; else erro.value = `Erro de conexão: ${r.mensagem}`
  } catch (e) { erro.value = erroDeTeste(e, oque.value) } finally { testando.value = false; pararRelogio() }
}

async function excluir() {
  const n = conexoesUsando.value.length
  if (!confirm(n ? `Excluir também ${n} conexão(ões) que usam este item?` : 'Excluir de vez?')) return
  try { await db.remove(tabela, id); router.push(`/app/${tabela}`) } catch (e) { erro.value = e.message }
}
async function copiar() { try { await navigator.clipboard.writeText(link.value); ok.value = 'Link copiado.' } catch { /* sem clipboard */ } }
</script>

<template>
  <section class="estreito">
    <Cabecalho :titulo="titulo" :voltar="`/app/${tabela}`">
      <template v-if="!novo">
        <button v-if="store.podeEditar" class="btn" :disabled="testando || salvando" @click="testar"><span v-if="testando" class="giro" />{{ testando ? `Testando… ${restante}s` : 'Testar conexão' }}</button>
        <button v-if="store.podeOperar" class="btn btn-perigo" @click="excluir">Excluir</button>
      </template>
    </Cabecalho>
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <p v-if="ok" class="alerta ok">{{ ok }}</p>

    <SeletorConector v-if="novo && !conector" :conectores="conectores" @escolher="escolher" />

    <div v-else-if="link" class="cartao cartao-in">
      <h3>Link pronto</h3>
      <p class="muted" style="margin:6px 0 14px">Envie para quem tem o acesso. Vale 7 dias e só pode ser usado uma vez; ele não aparece de novo.</p>
      <div class="linha"><input :value="link" readonly class="mono" /><button class="btn btn-primario" @click="copiar">Copiar</button></div>
      <p style="margin-top:16px"><router-link to="/app/fontes">Voltar para as fontes</router-link></p>
    </div>

    <div v-if="testando" class="testando" role="status" aria-live="polite">
      <span class="giro" />
      <div class="texto">
        <strong>Testando a conexão com {{ oque }}…</strong>
        <small class="muted">Esperamos até 1 minuto. Se não conectar nesse tempo, mostramos o erro.</small>
        <div class="barra"><span :style="{ width: (100 - restante / (TESTE_MS / 1000) * 100) + '%' }" /></div>
      </div>
      <small class="seg">{{ restante }}s</small>
    </div>

    <form v-else-if="conector" class="cartao cartao-in" @submit.prevent="salvar">
      <div class="linha cab-conector">
        <ConectorIcone :titulo="conector.titulo" :categoria="conector.categoria" :tamanho="40" />
        <div><strong>{{ conector.titulo }}</strong><p class="muted pequeno">{{ conector.descricao }}</p></div>
        <span class="espaco" />
        <button v-if="novo" type="button" class="btn btn-p" @click="conector = null">Trocar</button>
      </div>
      <div v-if="item" class="status-teste">
        <span v-if="item.ultimo_teste_ok === true" class="selo ok">Último teste OK</span>
        <span v-else-if="item.ultimo_teste_ok === false" class="selo erro">Último teste falhou</span>
        <small class="muted">{{ item.ultimo_teste_msg }} {{ item.ultimo_teste_em ? '· ' + fmt.data(item.ultimo_teste_em) : '' }}</small>
      </div>

      <label class="campo"><span>Nome</span><input v-model="nome" required :disabled="somenteLeitura" /></label>

      <div v-if="novo && tipo === 'fonte'" class="modos">
        <label :class="{ sel: modo === 'preencher' }"><input v-model="modo" type="radio" value="preencher" /> Eu preencho o acesso agora</label>
        <label :class="{ sel: modo === 'link' }"><input v-model="modo" type="radio" value="link" /> Enviar um link para o cliente preencher</label>
      </div>

      <label v-if="modo === 'link'" class="campo"><span>Mensagem para quem vai preencher <em class="muted">(opcional)</em></span>
        <textarea v-model="mensagem" placeholder="Ex.: use o usuário somente leitura do banco de produção." /></label>
      <fieldset v-else :disabled="somenteLeitura">
        <FormularioCampos v-model="valores" :campos="conector.campos" :preenchidos="item?.segredos_campos || []" />
      </fieldset>

      <p class="muted pequeno seguranca">🔒 Senhas e chaves ficam cifradas no cofre do Hub e nunca voltam para a tela.</p>
      <div v-if="store.podeEditar" class="linha">
        <span class="espaco" />
        <button class="btn btn-primario" :disabled="salvando">
          <span v-if="salvando" class="giro" />{{ salvando ? (testando ? `Testando a conexão… ${restante}s` : 'Salvando…') : modo === 'link' && novo ? 'Gerar link' : 'Salvar e testar' }}
        </button>
      </div>
    </form>

    <div v-if="conexoesUsando.length" class="cartao cartao-in usando">
      <strong>Usado em</strong>
      <router-link v-for="c in conexoesUsando" :key="c.id" :to="`/app/conexoes/${c.id}`" class="selo info">{{ c.nome }}</router-link>
    </div>
  </section>
</template>

<style scoped>
.testando { display: flex; align-items: center; gap: 14px; padding: 14px 16px; border: 1px solid #d9d6ff; background: #f6f5ff; border-radius: 12px; margin: 6px 0 12px; }
.testando .texto { flex: 1; display: flex; flex-direction: column; gap: 4px; }
.testando .barra { height: 6px; background: #e4e2fb; border-radius: 99px; overflow: hidden; margin-top: 4px; }
.testando .barra span { display: block; height: 100%; background: var(--primaria); transition: width .25s linear; }
.testando .seg { font-variant-numeric: tabular-nums; color: var(--texto-2); font-weight: 600; }
.giro { display: inline-block; width: 14px; height: 14px; border: 2px solid currentColor; border-right-color: transparent; border-radius: 50%; animation: giro .7s linear infinite; vertical-align: -2px; margin-right: 8px; }
.testando .giro { width: 22px; height: 22px; color: var(--primaria); margin: 0; }
@keyframes giro { to { transform: rotate(360deg) } }
.estreito { max-width: 980px; }
.cab-conector { padding-bottom: 16px; margin-bottom: 16px; border-bottom: 1px solid var(--linha); }
.status-teste { display: flex; gap: 10px; align-items: center; margin-bottom: 16px; }
fieldset { border: 0; padding: 0; margin: 0; }
.modos { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 18px; }
.modos label { display: flex; gap: 8px; align-items: center; padding: 12px; border: 1px solid var(--linha); border-radius: 8px; cursor: pointer; }
.modos label.sel { border-color: var(--primaria); background: var(--primaria-clara); }
.modos input { width: 16px; height: 16px; accent-color: var(--primaria); }
.seguranca { margin: 8px 0 16px; }
.usando { margin-top: 16px; display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
</style>
