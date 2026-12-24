<script setup>
// Logotipo do Hub (produto da DED AI): "hub e raios", o centro que liga os sistemas; o ponto dourado é o
// destino. O nome do produto, Hub, vem em destaque; DED AI (a empresa) fica em cima, menor.
// tema "claro" (fundo claro) ou "escuro" (fundo escuro); nome=false mostra só o símbolo.
defineProps({ tema: { type: String, default: 'claro' }, altura: { type: Number, default: 28 }, nome: { type: Boolean, default: true } })
const C = {
  claro: { cor: '#5B55F0', ouro: '#E0A92E', texto: '#1F2A6B', hub: '#5B55F0' },
  escuro: { cor: '#FFFFFF', ouro: '#E8B84A', texto: '#FFFFFF', hub: '#A9A5FF' },
}
</script>

<template>
  <span class="logo" :style="{ gap: altura * 0.34 + 'px' }">
    <svg :width="altura" :height="altura" viewBox="0 0 120 120" role="img" :aria-hidden="nome ? 'true' : undefined" :aria-label="nome ? undefined : 'Hub · DED AI'">
      <path d="M60.00 41.00 L60.00 20.00 M76.45 50.50 L94.64 40.00 M76.45 69.50 L94.64 80.00 M60.00 79.00 L60.00 100.00 M43.55 69.50 L25.36 80.00 M43.55 50.50 L25.36 40.00" :stroke="C[tema].cor" stroke-width="7" stroke-linecap="round" fill="none"/>
      <circle cx="60.00" cy="20.00" r="10" :fill="C[tema].cor"/>
      <circle cx="94.64" cy="40.00" r="10" :fill="C[tema].ouro"/>
      <circle cx="94.64" cy="80.00" r="10" :fill="C[tema].cor"/>
      <circle cx="60.00" cy="100.00" r="10" :fill="C[tema].cor"/>
      <circle cx="25.36" cy="80.00" r="10" :fill="C[tema].cor"/>
      <circle cx="25.36" cy="40.00" r="10" :fill="C[tema].cor"/>
      <path d="M60 40 a20 20 0 1 0 0.001 0 Z M60 52 a8 8 0 1 1 -0.001 0 Z" :fill="C[tema].cor" fill-rule="evenodd"/>
    </svg>
    <span v-if="nome" class="nome" :aria-label="'Hub · DED AI'">
      <small class="ded" :style="{ fontSize: Math.max(8.5, altura * 0.3) + 'px', color: C[tema].texto }">DED AI</small>
      <strong :style="{ fontSize: altura * 0.86 + 'px', color: C[tema].hub }">Hub</strong>
    </span>
  </span>
</template>

<style scoped>
.logo { display: inline-flex; align-items: center; line-height: 1; }
.nome { display: inline-flex; flex-direction: column; justify-content: center; white-space: nowrap; line-height: 1; }
.ded { font-weight: 600; letter-spacing: .16em; text-transform: uppercase; opacity: .8; margin-bottom: 1px; }
strong { font-weight: 700; letter-spacing: -0.03em; }
</style>
