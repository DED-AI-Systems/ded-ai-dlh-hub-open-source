<script setup>
// Baixar os dados de uma execução concluída em CSV, Excel ou Parquet (link vale 1 hora).
import { ref } from 'vue'
import { fmt, tarefa } from '../supabase.js'
import { t as $t } from '../i18n.js'

const props = defineProps({
  execucao: { type: Object, required: true },   // execução com status ok
  stream: { type: String, default: '' },         // vazio = todas as tabelas
  compacto: Boolean,
})
const formato = ref('csv')
const ocupado = ref(false)
const erro = ref('')
const arquivos = ref([])
const FORMATOS = [['csv', 'CSV'], ['xlsx', 'Excel'], ['parquet', 'Parquet']]

async function gerar() {
  erro.value = ''; arquivos.value = []; ocupado.value = true
  try {
    const r = await tarefa('baixar_dados', props.execucao.id, { formato: formato.value, ...(props.stream ? { stream: props.stream } : {}) },
      { timeoutMs: 300000, erroNoPrazo: true })
    arquivos.value = r.arquivos || []
    if (arquivos.value.length === 1) window.open(arquivos.value[0].url, '_blank', 'noopener')
  } catch (e) {
    erro.value = /tempo/i.test(e.message) ? $t('O arquivo está demorando para ficar pronto. Tente de novo em instantes.') : e.message
  } finally { ocupado.value = false }
}
</script>
<template>
  <div class="baixar" :class="{ compacto }">
    <div class="linha">
      <div class="formatos" role="group" :aria-label="$t('Formato do arquivo')">
        <button v-for="[k, t] in FORMATOS" :key="k" type="button" :class="{ ativo: formato === k }" @click="formato = k">{{ t }}</button>
      </div>
      <button class="btn btn-primario" :disabled="ocupado" @click="gerar">
        <span v-if="ocupado" class="giro" />{{ ocupado ? $t('Gerando o arquivo…') : stream ? 'Baixar esta tabela' : $t('Baixar os dados') }}
      </button>
    </div>
    <p v-if="!compacto" class="muted dica">{{ $t('Dados desta execução de {p0}, com os dados pessoais já tratados (LGPD). Excel abre até 1 milhão de linhas; acima disso, o arquivo vem em CSV.', { p0: (fmt.data(execucao.finalizada_em || execucao.criada_em)) }) }}</p>
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <ul v-if="arquivos.length" class="arquivos">
      <li v-for="a in arquivos" :key="a.url">
        <a :href="a.url" target="_blank" rel="noopener" class="btn btn-secundario">⬇ {{ a.nome }}</a>
        <small class="muted">{{ $t('{p0} linhas · {p1}', { p0: (fmt.num(a.linhas)), p1: (fmt.bytes(a.bytes)) }) }}<template v-if="a.aviso"> · {{ a.aviso }}</template></small>
      </li>
      <li class="muted dica">{{ $t('Os links valem 1 hora.') }}</li>
    </ul>
  </div>
</template>
<style scoped>
.baixar .linha { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.formatos { display: inline-flex; border: 1px solid var(--linha); border-radius: 8px; overflow: hidden; }
.formatos button { border: 0; background: #fff; padding: 7px 12px; font: inherit; font-size: 13.5px; cursor: pointer; color: var(--texto-2); }
.formatos button + button { border-left: 1px solid var(--linha); }
.formatos button.ativo { background: var(--primaria); color: #fff; }
.dica { font-size: 12.5px; margin-top: 8px; }
.arquivos { list-style: none; padding: 0; margin: 10px 0 0; display: grid; gap: 8px; }
.arquivos li { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.giro { display: inline-block; width: 12px; height: 12px; border: 2px solid currentColor; border-right-color: transparent;
  border-radius: 50%; margin-right: 8px; vertical-align: -2px; animation: g .8s linear infinite; }
@keyframes g { to { transform: rotate(360deg) } }
</style>
