<script setup>
import { POLITICAS } from '../supabase.js'
import { t as $t } from '../i18n.js'
defineProps({ politica: String, excecoes: Object, somenteLeitura: Boolean })
const emit = defineEmits(['update:politica', 'update:excecoes'])
</script>
<template>
  <div>
    <p class="muted pequeno intro">{{ $t('O Hub detecta CPF, CNPJ, e-mail, telefone, nome, endereço e data de nascimento em cada sincronização e aplica a regra abaixo antes de gravar no destino (LGPD).') }}</p>
    <label v-for="(txt, k) in POLITICAS" :key="k" class="opcao" :class="{ sel: politica === k }">
      <input type="radio" :value="k" :checked="politica === k" :disabled="somenteLeitura" @change="emit('update:politica', k)" />
      <span>{{ txt }}</span>
    </label>
    <label class="campo exc">
      <span>{{ $t('Exceções por coluna') }} <em class="muted">{{ $t('(opcional)') }}</em></span>
      <textarea :value="Object.entries(excecoes || {}).map(([c, p]) => `${c}=${p}`).join('\n')" :disabled="somenteLeitura"
        placeholder="vendas.clientes.email=keep&#10;vendas.clientes.cpf=drop"
        @change="emit('update:excecoes', Object.fromEntries($event.target.value.split('\n').map(l => l.split('=').map(x => x.trim())).filter(([c, p]) => c && POLITICAS[p])))" />
      <small>{{ $t('Uma por linha: stream.coluna=keep|mask|hash|drop') }}</small>
    </label>
  </div>
</template>
<style scoped>
.intro { margin-bottom: 12px; }
.opcao { display: flex; gap: 10px; align-items: center; padding: 10px 12px; border: 1px solid var(--linha); border-radius: 8px; margin-bottom: 8px; cursor: pointer; }
.opcao.sel { border-color: var(--primaria); background: var(--primaria-clara); }
.opcao input { width: 16px; height: 16px; accent-color: var(--primaria); }
.exc { margin-top: 16px; }
</style>
