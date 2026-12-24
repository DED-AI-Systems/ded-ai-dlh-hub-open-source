<script setup>
import SeletorIdioma from '../components/SeletorIdioma.vue'
import Copyright from '../components/Copyright.vue'
import Logo from '../components/Logo.vue'
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { supabase, traduzir } from '../supabase.js'
import Captcha from '../components/Captcha.vue'
import { NUVEM, TURNSTILE_SITE_KEY } from '../edicao.js'
import { carregarSessao, store } from '../store.js'
import { t as $t } from '../i18n.js'

const route = useRoute()
const router = useRouter()
const email = ref('')
const senha = ref('')
const erro = ref('')
const ok = ref('')
const ocupado = ref(false)
if (store.bloqueio) erro.value = store.bloqueio
const captcha = ref(null)
const token = ref(null)
const comCaptcha = TURNSTILE_SITE_KEY.length > 0

async function entrar() {
  erro.value = ''
  if (comCaptcha && !token.value) { erro.value = $t('Aguarde a verificação de segurança terminar.'); return }
  ocupado.value = true
  const { error } = await supabase.auth.signInWithPassword({ email: email.value.trim(), password: senha.value,
    options: { captchaToken: token.value ?? undefined } })
  ocupado.value = false
  captcha.value?.reset()
  if (error) { erro.value = traduzir(error.message); return }
  store.pronto = false
  await carregarSessao()
  if (!store.user) { erro.value = store.bloqueio || $t('Não foi possível entrar.'); return }
  router.push(route.query.volta || '/app/painel')
}
async function esqueci() {
  erro.value = ''; ok.value = ''
  if (!email.value) { erro.value = $t('Digite o seu e-mail primeiro.'); return }
  if (comCaptcha && !token.value) { erro.value = $t('Aguarde a verificação de segurança terminar.'); return }
  const { error } = await supabase.auth.resetPasswordForEmail(email.value.trim(),
    { redirectTo: `${location.origin}/app/definir-senha`, captchaToken: token.value ?? undefined })
  captcha.value?.reset()
  if (error) erro.value = traduzir(error.message); else ok.value = $t('Se o e-mail estiver cadastrado, chega um link para criar uma nova senha.')
}
</script>
<template>
  <main class="tela">
    <form class="cartao caixa" @submit.prevent="entrar">
      <router-link to="/" class="marca" :aria-label="$t('DED AI Hub, página inicial')"><Logo :altura="30" /></router-link>
      <h1>{{ $t('Entrar') }}</h1>
      <SeletorIdioma class="idioma-entrar" />
      <p v-if="erro" class="alerta">{{ erro }}</p>
      <p v-if="ok" class="alerta ok">{{ ok }}</p>
      <label class="campo"><span>{{ $t('E-mail') }}</span><input v-model="email" type="email" autocomplete="email" required /></label>
      <label class="campo"><span>{{ $t('Senha') }}</span><input v-model="senha" type="password" autocomplete="current-password" required /></label>
      <Captcha ref="captcha" acao="login" @token="token = $event" />
      <button class="btn btn-primario cheio" :disabled="ocupado">{{ ocupado ? $t('Entrando…') : $t('Entrar') }}</button>
      <button type="button" class="btn btn-link esq" @click="esqueci">{{ $t('Esqueci a senha') }}</button>
      <p class="muted pequeno rodape">{{ $t('Ainda não é cliente?') }}
        <router-link v-if="NUVEM" to="/app/criar-conta">{{ $t('Criar conta grátis') }}</router-link>
        <router-link v-else to="/#contato">{{ $t('Fale com a DED AI') }}</router-link></p>
    </form>
    <Copyright />
  </main>
</template>
<style scoped>
.tela { min-height: 100vh; display: grid; place-items: center; align-content: center; gap: 18px; padding: 20px; background: radial-gradient(circle at 30% 20%, #e9e8ff, var(--fundo) 60%); }
.caixa { width: min(400px, 100%); padding: 32px; position: relative; }
.marca { display: flex; align-items: center; gap: 10px; color: var(--texto); margin-bottom: 22px; }
h1 { font-size: 22px; margin-bottom: 18px; }
.cheio { width: 100%; justify-content: center; }
.esq { margin-top: 12px; }
.rodape { margin-top: 18px; }
.idioma-entrar { position: absolute; top: 18px; right: 20px; }
</style>
