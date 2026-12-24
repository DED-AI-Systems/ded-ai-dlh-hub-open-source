<script setup>
defineProps({ status: String })
const MAP = {
  ok: ['ok', 'Sucesso'], falhou: ['erro', 'Falhou'], executando: ['info', 'Sincronizando'],
  pendente: ['aviso', 'Na fila'], cancelada: ['', 'Cancelada'],
}
</script>
<template>
  <span v-if="status" class="selo" :class="MAP[status]?.[0]">
    <span class="ponto" :class="MAP[status]?.[0]" />{{ MAP[status]?.[1] || status }}
  </span>
  <span v-else class="selo">Nunca sincronizou</span>
</template>
<style scoped>
.ponto { width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
.ponto.info { animation: pulsa 1.2s infinite; }
@keyframes pulsa { 50% { opacity: .3 } }
</style>
