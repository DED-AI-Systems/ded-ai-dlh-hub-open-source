<script setup>
// Erro de execução em linguagem simples. O texto técnico original só aparece para a equipe DED AI.
import { computed } from 'vue'
import { erroAmigavel } from '../execucao.js'
import { store } from '../store.js'

const props = defineProps({ erro: String, titulo: { type: String, default: '' }, pequeno: Boolean })
const e = computed(() => erroAmigavel(props.erro))
</script>
<template>
  <div v-if="e.mensagem" class="alerta erro-exec" :class="{ pequeno }">
    <strong v-if="titulo">{{ titulo }} </strong><span class="msg">{{ e.mensagem }}</span>
    <details v-if="e.tecnico && store.superAdmin" class="tecnico">
      <summary>Detalhes técnicos (só a equipe DED AI vê)</summary>
      <pre>{{ e.tecnico }}</pre>
    </details>
  </div>
</template>
<style scoped>
.msg { white-space: pre-line; }
.tecnico { margin-top: 8px; font-size: 12px; }
.tecnico summary { cursor: pointer; opacity: .8; }
.tecnico pre { white-space: pre-wrap; word-break: break-all; max-height: 260px; overflow: auto; margin-top: 6px;
  background: rgba(0,0,0,.04); padding: 8px; border-radius: 6px; font-size: 11.5px; }
</style>
