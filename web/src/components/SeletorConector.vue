<script setup>
// Grade de conectores com busca e categorias, como no Airbyte.
import { computed, ref } from 'vue'
import ConectorIcone from './ConectorIcone.vue'
import { CATEGORIAS } from '../supabase.js'
import { t as $t } from '../i18n.js'
const props = defineProps({ conectores: Array })
const emit = defineEmits(['escolher'])
const busca = ref('')
const categoria = ref('')
// Destinos vêm todos com categoria "destino": o filtro separa por tipo de banco.
const GRUPO_DESTINO = {
  dedai_lakehouse: 'lakehouse', lakehouse: 'lakehouse',
  postgres_destino: 'relacional', mysql_destino: 'relacional', sqlserver_destino: 'relacional',
  oracle_destino: 'relacional', sqlite_destino: 'relacional',
  mongodb_destino: 'nosql', dynamodb_destino: 'nosql', elasticsearch_destino: 'nosql',
}
const NOME_GRUPO = { lakehouse: $t('Lakehouse e arquivos'), relacional: $t('Bancos relacionais'), nosql: $t('Não relacionais') }
const grupo = (c) => (c.categoria === 'destino' ? GRUPO_DESTINO[c.id] || 'outros' : c.categoria)
const cats = computed(() => [...new Set(props.conectores.map(grupo))])
const lista = computed(() => props.conectores.filter(c =>
  (!categoria.value || grupo(c) === categoria.value) &&
  (`${c.titulo} ${c.descricao} ${$t(c.titulo)} ${$t(c.descricao)}`).toLowerCase().includes(busca.value.toLowerCase())))
</script>
<template>
  <div>
    <div class="linha filtros">
      <input v-model="busca" :placeholder="$t('Buscar conector…')" class="busca" />
      <button class="btn btn-p" :class="{ ativo: !categoria }" @click="categoria = ''">{{ $t('Todos') }}</button>
      <button v-for="c in cats" :key="c" class="btn btn-p" :class="{ ativo: categoria === c }" @click="categoria = c">
        {{ NOME_GRUPO[c] || CATEGORIAS[c] || (c === 'outros' ? $t('Outros') : c) }}
      </button>
    </div>
    <div class="grade">
      <button v-for="c in lista" :key="c.id" class="item" @click="emit('escolher', c)">
        <ConectorIcone :titulo="c.titulo" :categoria="c.categoria" :tamanho="40" />
        <span><strong>{{ $t(c.titulo) }}</strong><small>{{ $t(c.descricao) }}</small></span>
        <span v-if="c.personalizado" class="selo info">{{ c.criado_por_ia ? 'IA' : $t('Próprio') }}</span>
      </button>
    </div>
    <p v-if="!lista.length" class="muted">{{ $t('Nenhum conector encontrado.') }}</p>
  </div>
</template>
<style scoped>
.filtros { flex-wrap: wrap; margin-bottom: 16px; }
.busca { max-width: 320px; }
.ativo { border-color: var(--primaria); color: var(--primaria); background: var(--primaria-clara); }
.grade { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }
.item { display: flex; gap: 12px; align-items: flex-start; text-align: left; padding: 14px; background: #fff; border: 1px solid var(--linha);
  border-radius: 10px; cursor: pointer; font: inherit; color: inherit; }
.item:hover { border-color: var(--primaria); box-shadow: 0 2px 10px rgba(91, 85, 240, .08); }
.item strong { display: block; font-weight: 600; }
.item small { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; color: var(--texto-2); font-size: 13px; }
.item .selo { margin-left: auto; }
</style>
