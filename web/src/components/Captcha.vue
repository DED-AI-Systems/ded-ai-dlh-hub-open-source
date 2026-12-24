<script setup>
import { TURNSTILE_SITE_KEY } from '../edicao.js'
// Cloudflare Turnstile, o mesmo CAPTCHA do Obras (o Supabase Auth exige o token no login e no
// "esqueci a senha"). A chave do site é pública; a secreta fica só no Supabase
// (Authentication → Attack Protection). Cada token vale uma vez: chame reset() após cada tentativa.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { t as $t } from '../i18n.js'

const props = defineProps({ acao: { type: String, default: 'login' } })
const emit = defineEmits(['token'])
const caixa = ref(null)
const falhou = ref(false)
let id = null

const SITE_KEY = TURNSTILE_SITE_KEY

let carregando = null
function carregar() {
  if (window.turnstile) return Promise.resolve(window.turnstile)
  if (!carregando) {
    carregando = new Promise((ok, falha) => {
      const s = document.createElement('script')
      s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
      s.async = true
      s.onload = () => (window.turnstile ? ok(window.turnstile) : falha(new Error('turnstile')))
      s.onerror = () => { carregando = null; s.remove(); falha(new Error('turnstile')) }
      document.head.appendChild(s)
    })
  }
  return carregando
}

async function montar() {
  falhou.value = false
  try {
    const ts = await carregar()
    if (id) { ts.remove(id); id = null }
    id = ts.render(caixa.value, {
      sitekey: SITE_KEY, action: props.acao, language: 'pt-br', size: 'flexible', 'refresh-expired': 'auto',
      callback: (t) => { falhou.value = false; emit('token', t) },
      'expired-callback': () => emit('token', null),
      'error-callback': () => { emit('token', null); falhou.value = true; return true },
    })
  } catch {
    emit('token', null)
    falhou.value = true
  }
}

defineExpose({ reset() { emit('token', null); if (id && window.turnstile) window.turnstile.reset(id) } })
onMounted(() => { if (SITE_KEY) montar() })
onBeforeUnmount(() => { if (id && window.turnstile) window.turnstile.remove(id) })
</script>

<template>
  <div v-if="SITE_KEY" class="captcha">
    <div ref="caixa" />
    <p v-if="falhou" class="erro">{{ $t('Não foi possível carregar a verificação.') }} <button type="button" class="btn-link btn" @click="montar">{{ $t('Tentar de novo') }}</button></p>
  </div>
</template>

<style scoped>
.captcha { margin: 4px 0 16px; min-height: 65px; }
.erro { font-size: 13px; color: var(--erro); }
</style>
