<script setup>
import { t as $t } from '../i18n.js'
defineProps({ titulo: String, subtitulo: String, voltar: String })
</script>
<template>
  <header class="cab">
    <router-link v-if="voltar" :to="voltar" class="voltar">{{ $t('← Voltar') }}</router-link>
    <div class="linha">
      <div><h1>{{ titulo }}</h1><p v-if="subtitulo" class="muted">{{ subtitulo }}</p></div>
      <span class="espaco" />
      <slot />
    </div>
  </header>
</template>
<style scoped>
.cab { margin-bottom: 24px; }
.cab h1 { font-size: 24px; }
.voltar { display: inline-block; margin-bottom: 8px; font-size: 14px; color: var(--texto-2); }
.linha { align-items: flex-start; flex-wrap: wrap; }
</style>
