<script setup>
// Aviso de erro de execução. O cliente vê só que houve um erro e como pedir ajuda; a equipe DED AI
// vê a causa traduzida e o texto técnico. Dá para fechar (fica fechado neste navegador).
import { computed, ref } from 'vue'
import { NUVEM, SITE_PRECOS } from '../edicao.js'
import { erroAmigavel, mensagemCliente } from '../execucao.js'
import { store } from '../store.js'
import { t as $t } from '../i18n.js'

const props = defineProps({
  erro: String,
  chave: { type: String, default: '' },      // id da execução: lembra que o aviso foi fechado
  pequeno: Boolean,
  fechavel: { type: Boolean, default: true },
})
const CHAVE = 'hub.erros-fechados'
const lidos = () => { try { return JSON.parse(localStorage.getItem(CHAVE) || '[]') } catch { return [] } }
const fechado = ref(!!props.chave && lidos().includes(props.chave))
function fechar() {
  fechado.value = true
  if (!props.chave) return
  try { localStorage.setItem(CHAVE, JSON.stringify([props.chave, ...lidos()].slice(0, 200))) } catch { /* sem storage */ }
}
// Instalação própria: quem vê é o dono da máquina, então mostra a causa (não há suporte da DED AI).
const msg = computed(() => (NUVEM ? mensagemCliente(props.erro) : props.erro ? erroAmigavel(props.erro).mensagem : ''))
const equipe = computed(() => (store.superAdmin && (NUVEM || erroAmigavel(props.erro).tecnico) ? erroAmigavel(props.erro) : null))
const contato = NUVEM
  ? 'https://wa.me/5531983265605?text=' + encodeURIComponent($t('Olá! Uma execução do DED AI Hub está dando erro.'))
  : ''
</script>
<template>
  <div v-if="msg && !fechado" class="alerta erro-exec" :class="{ pequeno }" role="alert">
    <span class="msg">{{ msg }}
      <a v-if="NUVEM && msg !== erro" :href="contato" target="_blank" rel="noopener" class="contato">{{ $t('Falar com a DED AI') }}</a></span>
    <small v-if="!NUVEM" class="sem-suporte">{{ $t('Veja o log da execução para a causa completa. A edição Community não tem suporte da DED AI; para ajuda com prazo,') }} <a :href="SITE_PRECOS" target="_blank" rel="noopener">{{ $t('conheça os planos pagos') }}</a>.</small>
    <button v-if="fechavel" class="fechar" type="button" :aria-label="$t('Fechar aviso')" :title="$t('Fechar')" @click.stop="fechar">{{ $t('×') }}</button>
    <details v-if="equipe" class="tecnico" @click.stop>
      <summary>{{ NUVEM ? $t('Detalhes (só a equipe DED AI vê)') : $t('Detalhes técnicos') }}</summary>
      <p>{{ equipe.mensagem }}</p>
      <pre v-if="equipe.tecnico">{{ equipe.tecnico }}</pre>
    </details>
  </div>
</template>
<style scoped>
.erro-exec { position: relative; padding-right: 40px; }
.msg { white-space: pre-line; }
.sem-suporte { display: block; margin-top: 6px; opacity: .85 }
.contato { margin-left: 6px; font-weight: 600; white-space: nowrap; }
.fechar { position: absolute; top: 6px; right: 8px; border: 0; background: none; font-size: 20px; line-height: 1;
  cursor: pointer; color: inherit; opacity: .6; padding: 4px 6px; border-radius: 6px; }
.fechar:hover { opacity: 1; background: rgba(0,0,0,.06); }
.tecnico { margin-top: 8px; font-size: 12px; }
.tecnico summary { cursor: pointer; opacity: .8; }
.tecnico p { margin: 6px 0 0; white-space: pre-line; }
.tecnico pre { white-space: pre-wrap; word-break: break-all; max-height: 260px; overflow: auto; margin-top: 6px;
  background: rgba(0,0,0,.04); padding: 8px; border-radius: 6px; font-size: 11.5px; }
</style>
