<script setup>
// Escolha de streams e modo de sincronização, como a aba "Schema" do Airbyte.
import { computed, ref } from 'vue'
import { t as $t } from '../i18n.js'
const props = defineProps({ catalogo: { type: Array, default: () => [] }, modelValue: { type: Array, default: () => [] },
  somenteLeitura: Boolean })
const emit = defineEmits(['update:modelValue'])
const busca = ref('')
const aberto = ref('')

const porNome = computed(() => Object.fromEntries(props.modelValue.map(s => [s.name, s])))
const linhas = computed(() => props.catalogo
  .filter(s => s.name.toLowerCase().includes(busca.value.toLowerCase()))
  .map(info => ({ info, cfg: porNome.value[info.name] || { name: info.name, selected: false, sync_mode: 'full_refresh',
    cursor: null, primary_key: info.primary_key } })))
const selecionados = computed(() => props.modelValue.filter(s => s.selected).length)

function atualizar(nome, mudanca) {
  const info = props.catalogo.find(s => s.name === nome)
  const atual = porNome.value[nome] || { name: nome, selected: false, sync_mode: 'full_refresh', cursor: null,
    primary_key: info?.primary_key || [] }
  const novo = { ...atual, ...mudanca }
  if (novo.sync_mode === 'incremental' && !novo.cursor) novo.cursor = info?.cursor_candidates?.[0] || null
  const resto = props.modelValue.filter(s => s.name !== nome)
  emit('update:modelValue', [...resto, novo].sort((a, b) => a.name.localeCompare(b.name)))
}
function todos(sel) {
  const lista = props.catalogo.map(i => ({ ...(porNome.value[i.name] || { name: i.name, sync_mode: 'full_refresh', cursor: null,
    primary_key: i.primary_key }), selected: sel }))
  emit('update:modelValue', lista)
}
</script>

<template>
  <div class="cartao">
    <div class="linha topo">
      <input v-model="busca" :placeholder="$t('Buscar stream…')" class="busca" />
      <span class="muted pequeno">{{ $t('{p0} de {p1} selecionados', { p0: (selecionados), p1: (catalogo.length) }) }}</span>
      <span class="espaco" />
      <template v-if="!somenteLeitura">
        <button class="btn btn-p" @click="todos(true)">{{ $t('Marcar todos') }}</button>
        <button class="btn btn-p" @click="todos(false)">{{ $t('Desmarcar') }}</button>
      </template>
    </div>
    <table class="tabela">
      <thead><tr><th style="width:44px"></th><th>{{ $t('Stream') }}</th><th>{{ $t('Modo de sincronização') }}</th><th>{{ $t('Cursor') }}</th><th>{{ $t('Chave primária') }}</th><th></th></tr></thead>
      <tbody>
        <template v-for="{ info, cfg } in linhas" :key="info.name">
          <tr>
            <td><input type="checkbox" :checked="cfg.selected" :disabled="somenteLeitura" @change="atualizar(info.name, { selected: $event.target.checked })" /></td>
            <td><strong class="mono">{{ info.name }}</strong><small v-if="info.description" class="muted d">{{ info.description }}</small></td>
            <td>
              <select :value="cfg.sync_mode" :disabled="somenteLeitura || !cfg.selected" @change="atualizar(info.name, { sync_mode: $event.target.value })">
                <option value="full_refresh">{{ $t('Completa (substitui)') }}</option>
                <option value="incremental" :disabled="!info.supports_incremental && !info.cursor_candidates?.length">{{ $t('Incremental (só o novo)') }}</option>
              </select>
            </td>
            <td>
              <select v-if="cfg.sync_mode === 'incremental'" :value="cfg.cursor" :disabled="somenteLeitura" @change="atualizar(info.name, { cursor: $event.target.value })">
                <option v-for="c in (info.cursor_candidates?.length ? info.cursor_candidates : info.columns.map(c => c.name))" :key="c" :value="c">{{ c }}</option>
              </select>
              <span v-else class="muted">—</span>
            </td>
            <td class="mono pequeno">{{ (cfg.primary_key || []).join(', ') || '—' }}</td>
            <td><button class="btn-link btn pequeno" @click="aberto = aberto === info.name ? '' : info.name">{{ $t('{p0} colunas', { p0: (info.columns.length) }) }}</button></td>
          </tr>
          <tr v-if="aberto === info.name" class="colunas">
            <td></td>
            <td colspan="5">
              <span v-for="c in info.columns" :key="c.name" class="col mono">{{ c.name }} <em>{{ c.type }}</em></span>
            </td>
          </tr>
        </template>
      </tbody>
    </table>
    <p v-if="!catalogo.length" class="vazio">{{ $t('Nenhum stream encontrado. Atualize a lista de tabelas da fonte.') }}</p>
  </div>
</template>

<style scoped>
.topo { padding: 12px 16px; border-bottom: 1px solid var(--linha); }
.busca { max-width: 260px; height: 34px; }
.d { display: block; font-size: 12.5px; }
select { height: 32px; font-size: 13.5px; max-width: 220px; }
.colunas td { background: #fbfbfd; }
.col { display: inline-block; margin: 2px 6px 2px 0; padding: 2px 8px; border-radius: 6px; background: #efeff4; }
.col em { color: var(--texto-3); font-style: normal; }
</style>
