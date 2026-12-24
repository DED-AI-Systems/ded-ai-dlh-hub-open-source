<script setup>
// Selo de status de uma execução. Com a execução inteira (com execucao_etapas), mostra a etapa
// em andamento: "Lendo a fonte", "Organizando os dados"... Só com o status, o básico.
import { computed } from 'vue'
import { rotulo } from '../execucao.js'

const props = defineProps({ status: String, execucao: Object })
const r = computed(() => rotulo(props.execucao || (props.status ? { status: props.status } : null)))
</script>
<template>
  <span class="selo" :class="r.cls" :title="r.titulo">
    <span v-if="r.cls" class="ponto" :class="[r.cls, { anima: r.anima }]" />{{ r.texto }}
  </span>
</template>
<style scoped>
.ponto { width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
.ponto.anima { animation: pulsa 1.2s infinite; }
@keyframes pulsa { 50% { opacity: .3 } }
</style>
