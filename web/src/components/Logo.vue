<script setup>
// Logotipo DED AI Hub: os dois D da DED AI com o nó do Hub no centro.
// tema "claro" (fundo claro) ou "escuro" (fundo escuro); nome=false mostra só o símbolo.
defineProps({ tema: { type: String, default: 'claro' }, altura: { type: Number, default: 28 }, nome: { type: Boolean, default: true } })
const C = {
  claro: { d: '#1F2A6B', eixo: '#5B55F0', ouro: '#D9A62E', bronze: '#B4723A', no: '#5B55F0', furo: '#FFFFFF', texto: '#1F2A6B', hub: '#5B55F0' },
  escuro: { d: '#FFFFFF', eixo: '#8B86FF', ouro: '#E8B84A', bronze: '#C98550', no: '#7B75FF', furo: '#15152A', texto: '#FFFFFF', hub: '#A9A5FF' },
}
</script>

<template>
  <span class="logo" :style="{ gap: altura * 0.36 + 'px' }">
    <svg :width="altura * 240 / 140" :height="altura" viewBox="0 0 240 140" role="img" :aria-hidden="nome ? 'true' : undefined" :aria-label="nome ? undefined : 'DED AI Hub'">
      <path d="M90 0 H70 A70 70 0 0 0 70 140 H90 Z M70 20 V120 A50 50 0 0 1 70 20 Z" :fill="C[tema].d" fill-rule="evenodd" />
      <path d="M150 0 H170 A70 70 0 0 1 170 140 H150 Z M170 20 V120 A50 50 0 0 0 170 20 Z" :fill="C[tema].d" fill-rule="evenodd" />
      <rect x="116" y="18" width="8" height="104" rx="4" :fill="C[tema].eixo" />
      <rect x="104" y="0" width="32" height="20" rx="4" :fill="C[tema].ouro" />
      <rect x="104" y="120" width="32" height="20" rx="4" :fill="C[tema].bronze" />
      <circle cx="120" cy="70" r="24" :fill="C[tema].no" />
      <circle cx="120" cy="70" r="9" :fill="C[tema].furo" />
    </svg>
    <span v-if="nome" class="nome" :style="{ fontSize: altura * 0.72 + 'px', color: C[tema].texto }">
      <span class="ded">DED AI</span> <strong :style="{ color: C[tema].hub }">Hub</strong>
    </span>
  </span>
</template>

<style scoped>
.logo { display: inline-flex; align-items: center; line-height: 1; }
.nome { letter-spacing: -0.02em; white-space: nowrap; }
.ded { font-weight: 500; }
strong { font-weight: 700; }
</style>
