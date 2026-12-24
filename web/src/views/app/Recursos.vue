<script setup>
// Lista de fontes ou destinos.
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Cabecalho from '../../components/Cabecalho.vue'
import ConectorIcone from '../../components/ConectorIcone.vue'
import { db, fmt } from '../../supabase.js'
import { store } from '../../store.js'
import { t as $t } from '../../i18n.js'

const route = useRoute()
const router = useRouter()
const tipo = route.meta.tipo
const tabela = tipo === 'fonte' ? 'fontes' : 'destinos'
const base = `/app/${tabela}`
const itens = ref([])
const conectores = ref({})
const uso = ref({})
const pedidos = ref([])
const erro = ref('')
const carregando = ref(true)

onMounted(async () => {
  try {
    const [it, cn, cx] = await Promise.all([
      db.list(tabela, { eq: { organizacao_id: store.orgId }, order: 'nome', asc: true }),
      db.list('conectores', { select: 'id,titulo,categoria', order: null }),
      db.list('conexoes', { select: 'id,fonte_id,destino_id', eq: { organizacao_id: store.orgId }, order: null }),
    ])
    itens.value = it
    conectores.value = Object.fromEntries(cn.map(c => [c.id, c]))
    const u = {}
    for (const c of cx) { const k = tipo === 'fonte' ? c.fonte_id : c.destino_id; u[k] = (u[k] || 0) + 1 }
    uso.value = u
    if (tipo === 'fonte' && store.podeEditar) {
      pedidos.value = await db.list('pedidos_credenciais', { eq: { organizacao_id: store.orgId, status: 'pendente' }, order: 'criado_em' })
    }
  } catch (e) { erro.value = e.message } finally { carregando.value = false }
})
const titulo = computed(() => (tipo === 'fonte' ? $t('Fontes') : $t('Destinos')))
async function revogar(p) {
  try { await db.rpc('revogar_pedido_credenciais', { p_pedido: p.id }); pedidos.value = pedidos.value.filter(x => x.id !== p.id) } catch (e) { erro.value = e.message }
}
</script>

<template>
  <section>
    <Cabecalho :titulo="titulo" :subtitulo="tipo === 'fonte' ? $t('De onde os dados vêm: bancos, planilhas, APIs, ERPs e dados públicos.') : $t('Para onde os dados vão: lakehouse na AWS ou banco Postgres.')">
      <router-link v-if="store.podeEditar" :to="`${base}/nova`" class="btn btn-primario">{{ tipo === 'fonte' ? $t('+ Nova fonte') : $t('+ Novo destino') }}</router-link>
    </Cabecalho>
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <div v-if="pedidos.length" class="cartao cartao-in pedidos">
      <strong>{{ $t('Aguardando o cliente enviar acesso') }}</strong>
      <div v-for="p in pedidos" :key="p.id" class="linha pedido">
        <ConectorIcone :titulo="conectores[p.conector]?.titulo" :categoria="conectores[p.conector]?.categoria" :tamanho="24" />
        <span>{{ p.nome_fonte }} <small class="muted">{{ $t('· {p0} · expira {p1}', { p0: (conectores[p.conector]?.titulo), p1: (fmt.data(p.expira_em)) }) }}</small></span>
        <span class="espaco" />
        <button class="btn btn-p btn-perigo" @click="revogar(p)">{{ $t('Cancelar link') }}</button>
      </div>
    </div>
    <div v-if="!carregando && !itens.length" class="cartao vazio">
      <h3>{{ tipo === 'fonte' ? $t('Nenhuma fonte cadastrada') : $t('Nenhum destino cadastrado') }}</h3>
      <p v-if="tipo === 'fonte'">{{ $t('Cadastre você mesmo ou envie um link para quem tem o acesso preencher.') }}</p>
    </div>
    <div v-else-if="itens.length" class="cartao">
      <table class="tabela">
        <thead><tr><th>{{ $t('Nome') }}</th><th>{{ $t('Conector') }}</th><th>{{ $t('Teste') }}</th><th>{{ $t('Conexões') }}</th><th>{{ $t('Atualizado') }}</th></tr></thead>
        <tbody>
          <tr v-for="i in itens" :key="i.id" class="clicavel" @click="router.push(`${base}/${i.id}`)">
            <td><span class="linha"><ConectorIcone :titulo="conectores[i.conector]?.titulo" :categoria="conectores[i.conector]?.categoria" /><strong>{{ i.nome }}</strong></span></td>
            <td class="muted">{{ conectores[i.conector]?.titulo || i.conector }}</td>
            <td>
              <span v-if="i.ultimo_teste_ok === true" class="selo ok">OK</span>
              <span v-else-if="i.ultimo_teste_ok === false" class="selo erro" :title="i.ultimo_teste_msg">{{ $t('Falhou') }}</span>
              <span v-else class="selo">{{ $t('Não testado') }}</span>
            </td>
            <td>{{ uso[i.id] || 0 }}</td>
            <td class="muted">{{ fmt.relativo(i.atualizada_em) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
<style scoped>
.pedidos { margin-bottom: 16px; background: var(--aviso-claro); border-color: #f1dfaa; }
.pedido { padding-top: 10px; }
</style>
