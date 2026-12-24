<script setup>
// Aviso de direitos autorais do DED AI Hub (rodapé do painel, login e páginas públicas).
defineProps({ claro: { type: Boolean, default: false } })
import { NUVEM } from '../edicao.js'
const ano = new Date().getFullYear()
</script>

<template>
  <p class="copyright" :class="{ claro }">
    © {{ ano }} DED AI Systems. <template v-if="NUVEM">Todos os direitos reservados.</template>
    <template v-else>Licença <a href="https://www.elastic.co/licensing/elastic-license" target="_blank" rel="noopener">Elastic 2.0</a>.</template><br />
    DED AI Hub é um produto da <a href="https://dedai.com.br" target="_blank" rel="noopener">DED AI Systems</a>.
  </p>
</template>

<style scoped>
.copyright { margin: 0; font-size: 12px; line-height: 1.5; color: var(--texto-3, #8a8aa3); text-align: center; }
.copyright a { color: inherit; text-decoration: underline; }
.copyright.claro { color: #9a9ab8; text-align: left; font-size: 11px; }
</style>
