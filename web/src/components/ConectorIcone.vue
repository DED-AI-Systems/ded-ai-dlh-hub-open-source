<script setup>
// Ícone do conector: iniciais numa cor por categoria (sem logos de terceiros).
import { computed } from 'vue'
const props = defineProps({ titulo: String, categoria: String, tamanho: { type: Number, default: 32 } })
const CORES = { banco: '#2f6fed', arquivo: '#0f9d8a', api: '#7a4ff0', saas: '#e2662b', publico: '#178a3e', destino: '#1b1b2b' }
const iniciais = computed(() => (props.titulo || '?').replace(/[^\p{L}\p{N} ]/gu, ' ').split(/\s+/).filter(Boolean)
  .slice(0, 2).map(p => p[0]).join('').toUpperCase())
</script>
<template>
  <span class="icone" :style="{ background: CORES[categoria] || '#5a5a6e', width: tamanho + 'px', height: tamanho + 'px',
    fontSize: tamanho * 0.38 + 'px' }" aria-hidden="true">{{ iniciais }}</span>
</template>
<style scoped>
.icone { display: inline-flex; align-items: center; justify-content: center; border-radius: 8px; color: #fff; font-weight: 600; flex: none; }
</style>
