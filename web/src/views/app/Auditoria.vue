<script setup>
import { onMounted, ref } from 'vue'
import Cabecalho from '../../components/Cabecalho.vue'
import { db, fmt } from '../../supabase.js'
import { store } from '../../store.js'
import { t as $t } from '../../i18n.js'

const itens = ref([])
const todas = ref(!store.orgId)
const aberto = ref(null)
const erro = ref('')
const orgs = Object.fromEntries(store.orgs.map(o => [o.id, o.nome]))
async function carregar() {
  try { itens.value = await db.list('auditoria', { eq: todas.value ? {} : { organizacao_id: store.orgId }, order: 'em', limit: 300 }) } catch (e) { erro.value = e.message }
}
onMounted(carregar)
</script>
<template>
  <section>
    <Cabecalho :titulo="$t('Auditoria')" :subtitulo="$t('Quem fez o quê: criações, alterações e exclusões (as senhas nunca entram aqui).')">
      <label v-if="store.superAdmin" class="linha pequeno"><input v-model="todas" type="checkbox" @change="carregar" /> {{ $t('Todas as organizações') }}</label>
    </Cabecalho>
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <div class="cartao">
      <table class="tabela">
        <thead><tr><th>{{ $t('Quando') }}</th><th v-if="todas">{{ $t('Organização') }}</th><th>{{ $t('Quem') }}</th><th>{{ $t('Ação') }}</th><th>{{ $t('Alvo') }}</th></tr></thead>
        <tbody>
          <template v-for="a in itens" :key="a.id">
            <tr class="clicavel" @click="aberto = aberto === a.id ? null : a.id">
              <td>{{ fmt.data(a.em) }}</td><td v-if="todas">{{ orgs[a.organizacao_id] || '—' }}</td>
              <td>{{ a.ator_email || 'sistema' }}</td><td><span class="selo">{{ a.acao }}</span></td><td class="mono pequeno">{{ a.alvo }}</td>
            </tr>
            <tr v-if="aberto === a.id"><td :colspan="todas ? 5 : 4"><pre class="mono">{{ JSON.stringify(a.detalhe, null, 2) }}</pre></td></tr>
          </template>
        </tbody>
      </table>
      <p v-if="!itens.length" class="vazio">{{ $t('Nada registrado ainda.') }}</p>
    </div>
  </section>
</template>
<style scoped>pre { margin: 0; white-space: pre-wrap; max-height: 300px; overflow: auto; }</style>
