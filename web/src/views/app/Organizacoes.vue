<script setup>
// Equipe DED AI: organizações clientes, plano, situação, liberações e faturas.
import { onMounted, ref } from 'vue'
import Cabecalho from '../../components/Cabecalho.vue'
import { db, fmt } from '../../supabase.js'
import { carregarOrgs } from '../../store.js'
import { t as $t, LOCALE } from '../../i18n.js'

const orgs = ref([])
const planos = ref([])
const editando = ref(null)
const nova = ref({ nome: '', plano_id: 'teste', admin_email: '', admin_nome: '' })
const fatura = ref({ descricao: '', valor: '', competencia: '', vencimento: '' })
const faturas = ref([])
const erro = ref('')
const ok = ref('')
const ocupado = ref(false)

async function carregar() {
  const [o, p] = await Promise.all([
    db.list('organizacoes', { select: '*, membros(user_id), conexoes(id)', order: 'nome', asc: true }),
    db.list('planos', { order: 'ordem', asc: true }),
  ])
  orgs.value = o; planos.value = p
}
onMounted(() => carregar().catch(e => { erro.value = e.message }))

async function criar() {
  erro.value = ''; ok.value = ''; ocupado.value = true
  try {
    const o = await db.insert('organizacoes', { nome: nova.value.nome, plano_id: nova.value.plano_id })
    ok.value = $t('Organização {v0} criada.', { v0: (o.nome) })
    if (nova.value.admin_email) {
      // O e-mail do convite sai pelo worker: aqui só entra na fila, sem esperar.
      try {
        await db.rpc('convidar', { p_organizacao: o.id, p_email: nova.value.admin_email, p_papel: 'admin', p_nome: nova.value.admin_nome })
        ok.value += $t(' O convite para {v0} sai assim que o serviço de sincronização estiver ligado.', { v0: (nova.value.admin_email) })
      } catch (e) {
        erro.value = $t('Organização criada, mas o convite não foi aceito: {v0}', { v0: (e.message) })
      }
    }
    nova.value = { nome: '', plano_id: 'teste', admin_email: '', admin_nome: '' }
    await Promise.all([carregar(), carregarOrgs()])
  } catch (e) { erro.value = e.message } finally { ocupado.value = false }
}
async function abrir(o) {
  editando.value = { ...o, recursos_txt: JSON.stringify(o.recursos || {}, null, 2) }
  faturas.value = await db.list('faturas', { eq: { organizacao_id: o.id }, order: 'competencia' })
}
async function salvar() {
  erro.value = ''; ok.value = ''
  try {
    const e = editando.value
    await db.update('organizacoes', e.id, { plano_id: e.plano_id, status: e.status, teste_ate: e.teste_ate, recursos: JSON.parse(e.recursos_txt || '{}'), observacoes: e.observacoes })
    ok.value = $t('Organização atualizada.'); editando.value = null
    await Promise.all([carregar(), carregarOrgs()])
  } catch (e) { erro.value = e.message }
}
async function lancarFatura() {
  try {
    await db.insert('faturas', { organizacao_id: editando.value.id, ...fatura.value, valor: Number(fatura.value.valor) })
    fatura.value = { descricao: '', valor: '', competencia: '', vencimento: '' }
    faturas.value = await db.list('faturas', { eq: { organizacao_id: editando.value.id }, order: 'competencia' })
  } catch (e) { erro.value = e.message }
}
async function statusFatura(f, campo, valor) {
  try { Object.assign(f, await db.update('faturas', f.id, { [campo]: valor })) } catch (e) { erro.value = e.message }
}
const CLS = { ativa: 'ok', teste: 'aviso', suspensa: 'erro', cancelada: '' }
</script>

<template>
  <section>
    <Cabecalho :titulo="$t('Organizações')" :subtitulo="$t('Clientes do Hub: plano, situação e cobrança.')" />
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <p v-if="ok" class="alerta ok">{{ ok }}</p>

    <form class="cartao cartao-in nova" @submit.prevent="criar">
      <label class="campo"><span>{{ $t('Nova organização') }}</span><input v-model="nova.nome" required :placeholder="$t('Nome do cliente')" /></label>
      <label class="campo"><span>{{ $t('Plano') }}</span><select v-model="nova.plano_id"><option v-for="p in planos" :key="p.id" :value="p.id">{{ p.nome }}</option></select></label>
      <label class="campo"><span>{{ $t('E-mail do admin') }}</span><input v-model="nova.admin_email" type="email" :placeholder="$t('opcional')" /></label>
      <label class="campo"><span>{{ $t('Nome do admin') }}</span><input v-model="nova.admin_nome" /></label>
      <button class="btn btn-primario" :disabled="ocupado">{{ ocupado ? $t('Criando…') : $t('Criar') }}</button>
    </form>

    <div class="cartao">
      <table class="tabela">
        <thead><tr><th>{{ $t('Organização') }}</th><th>{{ $t('Plano') }}</th><th>{{ $t('Situação') }}</th><th>{{ $t('Membros') }}</th><th>{{ $t('Conexões') }}</th><th>{{ $t('Desde') }}</th></tr></thead>
        <tbody>
          <tr v-for="o in orgs" :key="o.id" class="clicavel" @click="abrir(o)">
            <td><strong>{{ o.nome }}</strong><small class="muted" style="display:block">{{ o.documento }}</small></td>
            <td>{{ planos.find(p => p.id === o.plano_id)?.nome }}</td>
            <td><span class="selo" :class="CLS[o.status]">{{ o.status }}</span>
              <small v-if="o.status === 'teste'" class="muted"> {{ $t('até {p0}', { p0: (new Date(o.teste_ate + 'T12:00').toLocaleDateString(LOCALE)) }) }}</small></td>
            <td>{{ o.membros.length }}</td><td>{{ o.conexoes.length }}</td><td class="muted">{{ fmt.data(o.criada_em) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="editando" class="painel" @click.self="editando = null">
      <div class="cartao cartao-in janela">
        <div class="linha"><h3>{{ editando.nome }}</h3><span class="espaco" /><button class="btn btn-p" @click="editando = null">{{ $t('Fechar') }}</button></div>
        <div class="grade-2" style="margin-top:14px">
          <label class="campo"><span>{{ $t('Plano') }}</span><select v-model="editando.plano_id"><option v-for="p in planos" :key="p.id" :value="p.id">{{ p.nome }}</option></select></label>
          <label class="campo"><span>{{ $t('Situação') }}</span><select v-model="editando.status"><option v-for="s in ['teste', 'ativa', 'suspensa', 'cancelada']" :key="s">{{ s }}</option></select></label>
          <label class="campo"><span>{{ $t('Teste até') }}</span><input v-model="editando.teste_ate" type="date" /></label>
          <label class="campo"><span>{{ $t('Observações internas') }}</span><input v-model="editando.observacoes" /></label>
        </div>
        <label class="campo"><span>{{ $t('Liberações (sobrepõem o plano)') }}</span><textarea v-model="editando.recursos_txt" class="mono" rows="4" />
          <small>{{ $t('Ex.: {"construtor_ia": true, "limite_conexoes": 50}') }}</small></label>
        <div class="linha"><span class="espaco" /><button class="btn btn-primario" @click="salvar">{{ $t('Salvar') }}</button></div>

        <h3 style="margin:22px 0 10px">{{ $t('Faturas') }}</h3>
        <form class="fat" @submit.prevent="lancarFatura">
          <input v-model="fatura.descricao" :placeholder="$t('Descrição')" required />
          <input v-model="fatura.valor" type="number" step="0.01" :placeholder="$t('Valor')" required />
          <input v-model="fatura.competencia" type="date" :title="$t('Competência')" required />
          <input v-model="fatura.vencimento" type="date" :title="$t('Vencimento')" required />
          <button class="btn">{{ $t('Lançar') }}</button>
        </form>
        <table class="tabela">
          <tbody>
            <tr v-for="f in faturas" :key="f.id">
              <td>{{ f.competencia }}</td><td>{{ f.descricao }}</td><td>{{ Number(f.valor).toLocaleString(LOCALE, { style: 'currency', currency: 'BRL' }) }}</td>
              <td><select :value="f.status" @change="statusFatura(f, 'status', $event.target.value)"><option v-for="s in ['aberta', 'paga', 'vencida', 'cancelada']" :key="s">{{ s }}</option></select></td>
              <td><input :value="f.nfse_numero" :placeholder="$t('Nº NFS-e')" @change="statusFatura(f, 'nfse_numero', $event.target.value)" /></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>

<style scoped>
.nova { display: grid; grid-template-columns: 2fr 1fr 1.5fr 1.3fr auto; gap: 12px; align-items: end; margin-bottom: 16px; }
.nova .campo { margin: 0; }
.painel { position: fixed; inset: 0; background: rgba(20, 20, 40, .35); display: flex; justify-content: flex-end; z-index: 10; }
.janela { width: min(720px, 100%); height: 100%; overflow: auto; border-radius: 0; }
.fat { display: grid; grid-template-columns: 2fr 1fr 1fr 1fr auto; gap: 8px; margin-bottom: 10px; }
@media (max-width: 900px) { .nova, .fat { grid-template-columns: 1fr; } }
</style>
