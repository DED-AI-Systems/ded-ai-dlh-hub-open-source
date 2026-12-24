<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Cabecalho from '../../components/Cabecalho.vue'
import ConectorIcone from '../../components/ConectorIcone.vue'
import StatusExecucao from '../../components/StatusExecucao.vue'
import { db, fmt, AGENDAS } from '../../supabase.js'
import { store } from '../../store.js'
import { t as $t } from '../../i18n.js'

const router = useRouter()
const conexoes = ref([])
const ultimas = ref({})
const conectores = ref({})
const busca = ref('')
const erro = ref('')
const carregando = ref(true)
let timer

async function carregar() {
  try {
    const [cx, ex, cn] = await Promise.all([
      db.list('conexoes', { select: '*, fonte:fontes(id,nome,conector), destino:destinos(id,nome,conector)', eq: { organizacao_id: store.orgId }, order: 'nome', asc: true }),
      db.list('execucoes', { select: 'id,conexao_id,status,orquestrador,criada_em,finalizada_em,linhas,execucao_etapas(etapa,status,tentativa,ordem)', eq: { organizacao_id: store.orgId }, limit: 300 }),
      db.list('conectores', { select: 'id,titulo,categoria', order: null }),
    ])
    conexoes.value = cx
    const m = {}
    for (const e of ex) if (!m[e.conexao_id]) m[e.conexao_id] = e
    ultimas.value = m
    conectores.value = Object.fromEntries(cn.map(c => [c.id, c]))
  } catch (e) { erro.value = e.message } finally { carregando.value = false }
}
const lista = computed(() => conexoes.value.filter(c => `${c.nome} ${c.fonte?.nome} ${c.destino?.nome}`.toLowerCase().includes(busca.value.toLowerCase())))
const agendaTxt = (c) => AGENDAS.find(a => a.cron === c.agenda)?.label || c.agenda || $t('Manual')
async function alternar(c) {
  try { const r = await db.update('conexoes', c.id, { ativa: !c.ativa }); c.ativa = r.ativa } catch (e) { erro.value = e.message }
}
onMounted(() => { carregar(); timer = setInterval(carregar, 10000) })
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <section>
    <Cabecalho :titulo="$t('Conexões')" :subtitulo="$t('Cada conexão leva os dados de uma fonte para um destino, no horário que você escolher.')">
      <router-link v-if="store.podeEditar" to="/app/conexoes/nova" class="btn btn-primario">{{ $t('+ Nova conexão') }}</router-link>
    </Cabecalho>
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <div v-if="!carregando && !conexoes.length" class="cartao vazio">
      <h3>{{ $t('Nenhuma conexão ainda') }}</h3>
      <p>{{ $t('Comece ligando uma fonte (banco, planilha, API, ERP ou dado público) a um destino.') }}</p>
      <p style="margin-top:16px"><router-link v-if="store.podeEditar" to="/app/conexoes/nova" class="btn btn-primario">{{ $t('Criar a primeira conexão') }}</router-link></p>
    </div>
    <div v-else-if="conexoes.length" class="cartao">
      <div class="linha topo"><input v-model="busca" :placeholder="$t('Buscar conexão…')" style="max-width:300px" /></div>
      <table class="tabela">
        <thead><tr><th>{{ $t('Nome') }}</th><th>{{ $t('Fonte') }}</th><th>{{ $t('Destino') }}</th><th>{{ $t('Frequência') }}</th><th>{{ $t('Última sincronização') }}</th><th>{{ $t('Ativa') }}</th></tr></thead>
        <tbody>
          <tr v-for="c in lista" :key="c.id" class="clicavel" @click="router.push(`/app/conexoes/${c.id}`)">
            <td><strong>{{ c.nome }}</strong></td>
            <td><span class="linha"><ConectorIcone :titulo="conectores[c.fonte?.conector]?.titulo" :categoria="conectores[c.fonte?.conector]?.categoria" :tamanho="24" />{{ c.fonte?.nome }}</span></td>
            <td><span class="linha"><ConectorIcone :titulo="conectores[c.destino?.conector]?.titulo" categoria="destino" :tamanho="24" />{{ c.destino?.nome }}</span></td>
            <td class="muted">{{ agendaTxt(c) }}</td>
            <td><span class="linha"><StatusExecucao :execucao="ultimas[c.id]" /><small class="muted">{{ fmt.relativo(ultimas[c.id]?.criada_em) }}</small></span></td>
            <td @click.stop><label class="chave"><input type="checkbox" :checked="c.ativa" :disabled="!store.podeOperar" @change="alternar(c)" /><span /></label></td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.topo { padding: 12px 16px; border-bottom: 1px solid var(--linha); }
.chave { position: relative; display: inline-block; width: 36px; height: 20px; }
.chave input { opacity: 0; width: 0; height: 0; }
.chave span { position: absolute; inset: 0; border-radius: 99px; background: #cfcfda; transition: .15s; cursor: pointer; }
.chave span::before { content: ''; position: absolute; width: 16px; height: 16px; left: 2px; top: 2px; border-radius: 50%; background: #fff; transition: .15s; }
.chave input:checked + span { background: var(--primaria); }
.chave input:checked + span::before { transform: translateX(16px); }
</style>
