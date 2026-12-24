<script setup>
// Símbolo da DED AI Systems (a empresa), o mesmo do site dedai.com.br. tema "claro" ou "escuro".
defineProps({ tema: { type: String, default: 'claro' }, altura: { type: Number, default: 14 } })
</script>
<template>
  <svg class="ded-marca" :height="altura" :width="altura * 240 / 140" viewBox="0 0 240 140" role="img" aria-label="DED AI Systems">
    <path d="M90 0 H70 A70 70 0 0 0 70 140 H90 Z M70 20 V120 A50 50 0 0 1 70 20 Z" :fill="tema === 'escuro' ? '#FFFFFF' : '#1F2A6B'" fill-rule="evenodd" />
    <path d="M150 0 H170 A70 70 0 0 1 170 140 H150 Z M170 20 V120 A50 50 0 0 0 170 20 Z" :fill="tema === 'escuro' ? '#FFFFFF' : '#1F2A6B'" fill-rule="evenodd" />
    <rect x="104" y="0" width="32" height="20" rx="3" fill="#D9A62E" />
    <rect x="104" y="60" width="32" height="20" rx="3" :fill="tema === 'escuro' ? '#C9D0DA' : '#A3ADBA'" />
    <rect x="104" y="120" width="32" height="20" rx="3" fill="#B4723A" />
  </svg>
</template>
<style scoped>
.ded-marca { display: inline-block; vertical-align: middle; flex: none; }
</style>
