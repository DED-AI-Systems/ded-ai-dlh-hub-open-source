<script setup>
// Aviso de direitos autorais do DED AI Hub (rodapé do painel, login e páginas públicas).
defineProps({ claro: { type: Boolean, default: false } })
import { NUVEM } from '../edicao.js'
import { t as $t } from '../i18n.js'
import DedAiMarca from './DedAiMarca.vue'
const ano = new Date().getFullYear()
</script>

<template>
  <p class="copyright" :class="{ claro }">
    {{ $t('© {p0} DED AI Systems.', { p0: (ano) }) }} <template v-if="NUVEM">{{ $t('Todos os direitos reservados.') }}</template>
    <template v-else>{{ $t('Licença') }} <a href="https://www.elastic.co/licensing/elastic-license" target="_blank" rel="noopener">{{ $t('Elastic 2.0') }}</a>.</template><br />
    <a class="empresa" href="https://dedai.com.br" target="_blank" rel="noopener" :title="$t('Hub é um produto da DED AI Systems')">
      <DedAiMarca :tema="claro ? 'escuro' : 'claro'" :altura="13" /><span>{{ $t('Hub é um produto da') }} <u>DED AI Systems</u></span></a>
  </p>
</template>

<style scoped>
.copyright { margin: 0; font-size: 12px; line-height: 1.5; color: var(--texto-3, #8a8aa3); text-align: center; }
.copyright a { color: inherit; text-decoration: underline; }
.copyright a.empresa { display: inline-flex; align-items: center; gap: 7px; margin-top: 6px; text-decoration: none; }
.copyright a.empresa:hover u { color: var(--texto-2, #5a5a6e); }
.copyright.claro a.empresa:hover u { color: #fff; }
.copyright.claro { color: #9a9ab8; text-align: left; font-size: 11px; }
</style>
