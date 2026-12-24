<script setup>
// Créditos: saldo, consumo e extrato da organização. A equipe DED AI também lança créditos e
// ajusta os créditos dos planos e o preço de cada tipo de execução.
import { computed, onMounted, ref } from 'vue'
import Cabecalho from '../../components/Cabecalho.vue'
import { db, fmt, supabase } from '../../supabase.js'
import { store } from '../../store.js'

const resumo = ref(null)
const extrato = ref([])
const custos = ref([])
const conexoes = ref({})
const planos = ref([])
const precos = ref([])
const lancamento = ref({ creditos: null, tipo: 'compra', descricao: '' })
const erro = ref('')
const ok = ref('')
const carregando = ref(true)

const TIPOS = {
  plano: 'Créditos do plano', compra: 'Compra', bonus: 'Bônus', ajuste: 'Ajuste',
  execucao: 'Execução', estorno: 'Estorno', expiracao: 'Expiração',
}
async function carregar() {
  erro.value = ''
  try {
    resumo.value = await db.rpc('creditos_resumo', { p_org: store.orgId })
    const cs = await db.rpc('custos_conexoes', { p_org: store.orgId })
    const cx = await db.list('conexoes', { select: 'id,nome', eq: { organizacao_id: store.orgId }, order: 'nome', asc: true })
    conexoes.value = Object.fromEntries(cx.map(c => [c.id, c.nome]))
    custos.value = (cs || []).map(c => ({ ...c, nome: conexoes.value[c.conexao_id] })).sort((a, b) => (a.nome || '').localeCompare(b.nome || ''))
    if (store.podeOperar) extrato.value = await db.list('creditos_movimentos', { eq: { organizacao_id: store.orgId }, order: 'em', limit: 200 })
    if (store.superAdmin) {
      planos.value = await db.list('planos', { order: 'ordem', asc: true })
      const { data } = await supabase.from('precos').select('*').order('chave')
      precos.value = data || []
    }
  } catch (e) { erro.value = e.message } finally { carregando.value = false }
}
const usoPct = computed(() => {
  const r = resumo.value
  if (!r || !Number(r.creditos_mensais)) return 0
  return Math.min(100, Math.round((Number(r.consumo_mes) / Number(r.creditos_mensais)) * 100))
})
const estimativa = computed(() => {
  // Quantas execuções o saldo ainda paga, pela média do preço das conexões.
  const vals = custos.value.map(c => Number(c.creditos)).filter(v => v > 0)
  if (!resumo.value || !vals.length) return null
  const media = vals.reduce((a, b) => a + b, 0) / vals.length
  return Math.floor(Number(resumo.value.saldo) / media)
})

async function lancar() {
  erro.value = ''; ok.value = ''
  try {
    const saldo = await db.rpc('adicionar_creditos', {
      p_org: store.orgId, p_creditos: Number(lancamento.value.creditos), p_tipo: lancamento.value.tipo, p_descricao: lancamento.value.descricao,
    })
    ok.value = `Lançado. Saldo agora: ${fmt.num(saldo)} créditos.`
    lancamento.value = { creditos: null, tipo: 'compra', descricao: '' }
    await carregar()
  } catch (e) { erro.value = e.message }
}
async function salvarPlano(p) {
  erro.value = ''; ok.value = ''
  const { error } = await supabase.from('planos').update({ creditos_mensais: Number(p.creditos_mensais), preco_credito: Number(p.preco_credito) }).eq('id', p.id)
  if (error) erro.value = error.message; else ok.value = `Plano ${p.nome} salvo. Vale a partir da próxima renovação.`
}
async function salvarPreco(p) {
  erro.value = ''; ok.value = ''
  const { error } = await supabase.from('precos').update({ creditos: Number(p.creditos), atualizado_em: new Date().toISOString() }).eq('chave', p.chave)
  if (error) erro.value = error.message; else { ok.value = 'Preço salvo: vale para as próximas execuções.'; carregar() }
}
const novoPreco = ref({ chave: '', creditos: null, descricao: '' })
async function adicionarPreco() {
  erro.value = ''; ok.value = ''
  const { error } = await supabase.from('precos').insert({ ...novoPreco.value, creditos: Number(novoPreco.value.creditos) })
  if (error) erro.value = error.message; else { novoPreco.value = { chave: '', creditos: null, descricao: '' }; carregar() }
}
onMounted(carregar)
</script>

<template>
  <section>
    <Cabecalho titulo="Créditos" subtitulo="Cada execução de uma conexão consome créditos do plano. Execução que falha devolve os créditos." />
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <p v-if="ok" class="alerta ok">{{ ok }}</p>

    <div v-if="resumo" class="grade">
      <div class="cartao cartao-in destaque">
        <small class="muted">Saldo</small>
        <div class="saldo" :class="{ baixo: Number(resumo.saldo) <= 0 }">{{ fmt.num(resumo.saldo) }}</div>
        <small class="muted">créditos<template v-if="estimativa !== null"> · ~{{ fmt.num(estimativa) }} execuções</template></small>
      </div>
      <div class="cartao cartao-in">
        <small class="muted">Plano</small>
        <strong class="grande">{{ resumo.plano }}</strong>
        <small class="muted">{{ fmt.num(resumo.creditos_mensais) }} créditos por mês · renova em {{ new Date(resumo.renova_em + 'T12:00').toLocaleDateString('pt-BR') }}</small>
      </div>
      <div class="cartao cartao-in">
        <small class="muted">Consumo do mês</small>
        <strong class="grande">{{ fmt.num(resumo.consumo_mes) }}</strong>
        <div class="barra"><span :style="{ width: usoPct + '%' }" :class="{ alto: usoPct >= 80 }" /></div>
        <small class="muted">{{ usoPct }}% do plano · {{ fmt.num(resumo.execucoes_mes) }} execuções</small>
      </div>
    </div>
    <p v-if="resumo && Number(resumo.saldo) <= 0" class="alerta">Sem créditos: as conexões não rodam até a recarga. <a href="https://wa.me/5531983265605" target="_blank" rel="noopener">Falar com a DED AI</a></p>

    <div class="cartao" style="margin-top:16px">
      <div class="cartao-in"><h3>Preço por execução de cada conexão</h3><p class="muted pequeno">Depende do tipo de fonte (arquivo, banco, API ou sistema) e de entregar num destino seu.</p></div>
      <table v-if="custos.length" class="tabela">
        <thead><tr><th>Conexão</th><th>Créditos por execução</th></tr></thead>
        <tbody><tr v-for="c in custos" :key="c.conexao_id"><td>{{ c.nome }}</td><td>{{ fmt.num(c.creditos) }}</td></tr></tbody>
      </table>
      <p v-else class="cartao-in muted">Nenhuma conexão ainda.</p>
    </div>

    <div v-if="store.podeOperar" class="cartao" style="margin-top:16px">
      <div class="cartao-in"><h3>Extrato</h3></div>
      <table v-if="extrato.length" class="tabela">
        <thead><tr><th>Quando</th><th>Movimento</th><th>Descrição</th><th class="dir">Créditos</th></tr></thead>
        <tbody>
          <tr v-for="m in extrato" :key="m.id">
            <td class="muted">{{ fmt.data(m.em) }}</td>
            <td><span class="selo" :class="{ ok: Number(m.creditos) > 0, erro: m.tipo === 'expiracao' }">{{ TIPOS[m.tipo] || m.tipo }}</span></td>
            <td>{{ m.descricao }}</td>
            <td class="dir" :class="Number(m.creditos) > 0 ? 'pos' : 'neg'">{{ Number(m.creditos) > 0 ? '+' : '' }}{{ fmt.num(m.creditos) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="cartao-in muted">Sem movimentos.</p>
    </div>

    <template v-if="store.superAdmin">
      <h2 class="secao">Equipe DED AI</h2>
      <form class="cartao cartao-in lancar" @submit.prevent="lancar">
        <h3>Lançar créditos em {{ store.org?.nome }}</h3>
        <div class="linha campos">
          <label class="campo"><span>Créditos</span><input v-model="lancamento.creditos" type="number" step="0.01" required /></label>
          <label class="campo"><span>Tipo</span><select v-model="lancamento.tipo"><option value="compra">Compra</option><option value="bonus">Bônus</option><option value="ajuste">Ajuste (+/-)</option></select></label>
          <label class="campo cresce"><span>Descrição</span><input v-model="lancamento.descricao" placeholder="Pacote extra dezembro" /></label>
          <button class="btn btn-primario">Lançar</button>
        </div>
      </form>

      <div class="cartao" style="margin-top:16px">
        <div class="cartao-in"><h3>Planos</h3><p class="muted pequeno">Créditos dados todo dia 1º e valor do crédito avulso.</p></div>
        <table class="tabela">
          <thead><tr><th>Plano</th><th>Créditos por mês</th><th>R$ por crédito avulso</th><th></th></tr></thead>
          <tbody>
            <tr v-for="p in planos" :key="p.id">
              <td><strong>{{ p.nome }}</strong></td>
              <td><input v-model="p.creditos_mensais" type="number" step="1" style="width:130px" /></td>
              <td><input v-model="p.preco_credito" type="number" step="0.0001" style="width:130px" /></td>
              <td><button class="btn btn-p" @click="salvarPlano(p)">Salvar</button></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="cartao" style="margin-top:16px">
        <div class="cartao-in"><h3>Preço por execução</h3><p class="muted pequeno">Vale o mais específico: conector:&lt;id&gt;, depois categoria:&lt;banco|arquivo|api|saas|publico&gt;, depois padrao. etapa:entrega soma quando o destino é do cliente.</p></div>
        <table class="tabela">
          <thead><tr><th>Chave</th><th>Descrição</th><th>Créditos</th><th></th></tr></thead>
          <tbody>
            <tr v-for="p in precos" :key="p.chave">
              <td><code>{{ p.chave }}</code></td><td class="muted">{{ p.descricao }}</td>
              <td><input v-model="p.creditos" type="number" step="0.01" style="width:100px" /></td>
              <td><button class="btn btn-p" @click="salvarPreco(p)">Salvar</button></td>
            </tr>
            <tr>
              <td><input v-model="novoPreco.chave" placeholder="conector:hubspot" /></td>
              <td><input v-model="novoPreco.descricao" placeholder="Descrição" /></td>
              <td><input v-model="novoPreco.creditos" type="number" step="0.01" style="width:100px" /></td>
              <td><button class="btn btn-p" :disabled="!novoPreco.chave || novoPreco.creditos === null" @click="adicionarPreco">Adicionar</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </section>
</template>

<style scoped>
.grade { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; }
.grade .cartao-in { display: flex; flex-direction: column; gap: 6px; }
.destaque { background: linear-gradient(135deg, #5b55f0, #7b61ff); color: #fff; }
.destaque .muted { color: #e2e0ff; }
.saldo { font-size: 40px; font-weight: 700; line-height: 1.1; }
.saldo.baixo { color: #ffd4d6; }
.grande { font-size: 22px; }
.barra { height: 8px; background: #ececf4; border-radius: 99px; overflow: hidden; }
.barra span { display: block; height: 100%; background: var(--primaria); }
.barra span.alto { background: #e0a100; }
.dir { text-align: right; }
.pos { color: #146c3c; font-weight: 600; }
.neg { color: #b3262d; }
.secao { margin: 28px 0 12px; font-size: 18px; }
.campos { gap: 12px; align-items: flex-end; flex-wrap: wrap; }
.cresce { flex: 1 1 220px; }
.alerta.ok { background: #e8f7ee; color: #146c3c; border-color: #bfe6cf; }
</style>
