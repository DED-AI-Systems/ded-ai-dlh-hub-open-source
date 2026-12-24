<script setup>
// Troca de idioma (português, espanhol, inglês). A escolha fica salva neste navegador.
import { IDIOMAS, idioma, mudarIdioma, t as $t } from '../i18n.js'
defineProps({ escuro: Boolean })
</script>
<template>
  <label class="idioma" :class="{ escuro }" :title="$t('Idioma')">
    <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="1.7" d="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm-8.5 9h17M12 3c2.5 2.6 3.7 5.6 3.7 9S14.5 18.4 12 21c-2.5-2.6-3.7-5.6-3.7-9S9.5 5.6 12 3Z" /></svg>
    <select :value="idioma" :aria-label="$t('Idioma')" @change="mudarIdioma($event.target.value)" @click.stop>
      <option v-for="i in IDIOMAS" :key="i.id" :value="i.id">{{ i.nome }}</option>
    </select>
  </label>
</template>
<style scoped>
.idioma { display: inline-flex; align-items: center; gap: 4px; color: var(--texto-2); font-size: 13.5px; }
.idioma select { border: 0; background: transparent !important; box-shadow: none; font: inherit; color: inherit; padding: 2px 0; height: auto; min-height: 0; cursor: pointer; width: auto; -webkit-appearance: auto; }
.idioma select:focus { outline: 2px solid var(--primaria-clara); border-radius: 4px; }
.idioma.escuro { color: var(--menu-texto); }
.idioma.escuro select option { color: #1b1b2b; }
</style>
