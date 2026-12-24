<script setup>
// Monta o formulário a partir dos campos do conector (catálogo publicado pelo worker).
import { computed, ref } from 'vue'
import { t as $t } from '../i18n.js'
const props = defineProps({ campos: { type: Array, default: () => [] }, modelValue: Object, avancados: { type: Boolean, default: true },
  preenchidos: { type: Array, default: () => [] } })
const emit = defineEmits(['update:modelValue'])
const mostrarAvancados = ref(false)
const basicos = computed(() => props.campos.filter(c => !c.advanced))
const extras = computed(() => (props.avancados ? props.campos.filter(c => c.advanced) : []))
function set(nome, valor) { emit('update:modelValue', { ...props.modelValue, [nome]: valor }) }
function tipoInput(c) { return { password: 'password', number: 'number', url: 'url' }[c.type] || 'text' }
</script>
<template>
  <div>
    <template v-for="grupo in [basicos, mostrarAvancados ? extras : []]">
      <label v-for="c in grupo" :key="c.name" class="campo">
        <span>{{ $t(c.label) }}<em v-if="!c.required" class="opc"> {{ $t('(opcional)') }}</em></span>
        <select v-if="c.type === 'select'" :value="modelValue[c.name] ?? c.default ?? ''" @change="set(c.name, $event.target.value)">
          <option v-for="o in c.options" :key="o" :value="o">{{ o }}</option>
        </select>
        <label v-else-if="c.type === 'boolean'" class="linha">
          <input type="checkbox" :checked="modelValue[c.name] ?? c.default ?? false" @change="set(c.name, $event.target.checked)" />
          <small>{{ c.help ? $t(c.help) : $t('Ativar') }}</small>
        </label>
        <textarea v-else-if="c.type === 'textarea'" :value="modelValue[c.name] ?? ''" :placeholder="$t(c.placeholder)"
          @input="set(c.name, $event.target.value)" />
        <input v-else :type="tipoInput(c)" :value="modelValue[c.name] ?? ''" autocomplete="off"
          :placeholder="c.secret && preenchidos.includes(c.name) ? $t('•••••••• (guardado; digite para trocar)') : ($t(c.placeholder) || (c.default != null ? String(c.default) : ''))"
          @input="set(c.name, c.type === 'number' ? Number($event.target.value) : $event.target.value)" />
        <small v-if="c.help && c.type !== 'boolean'">{{ $t(c.help) }}</small>
      </label>
    </template>
    <button v-if="extras.length" type="button" class="btn-link btn" @click="mostrarAvancados = !mostrarAvancados">
      {{ mostrarAvancados ? $t('Ocultar opções avançadas') : $t('Opções avançadas ({v0})', { v0: (extras.length) }) }}
    </button>
  </div>
</template>
<style scoped>.opc { font-style: normal; color: var(--texto-3); font-weight: 400; }</style>
