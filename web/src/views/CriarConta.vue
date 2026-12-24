<script setup>
// Cadastro self-service (só na nuvem): cria o login com os dados da empresa no metadado;
// o banco (schema_cadastro.sql) cria a organização no plano Teste de 14 dias e registra o aceite.
import SeletorIdioma from '../components/SeletorIdioma.vue'
import Copyright from '../components/Copyright.vue'
import Logo from '../components/Logo.vue'
import Captcha from '../components/Captcha.vue'
import { ref } from 'vue'
import { supabase, traduzir } from '../supabase.js'
import { TURNSTILE_SITE_KEY } from '../edicao.js'
import { t as $t } from '../i18n.js'

const VERSAO_TERMOS = '1.0'
const nome = ref('')
const empresa = ref('')
const email = ref('')
const senha = ref('')
const aceite = ref(false)
const erro = ref('')
const enviado = ref(false)
const ocupado = ref(false)
const captcha = ref(null)
const token = ref(null)
const comCaptcha = TURNSTILE_SITE_KEY.length > 0

async function criar() {
  erro.value = ''
  if (!aceite.value) { erro.value = $t('Para criar a conta, aceite os termos.'); return }
  if (senha.value.length < 8) { erro.value = $t('A senha precisa ter pelo menos 8 caracteres.'); return }
  if (comCaptcha && !token.value) { erro.value = $t('Aguarde a verificação de segurança terminar.'); return }
  ocupado.value = true
  const { data, error } = await supabase.auth.signUp({
    email: email.value.trim(), password: senha.value,
    options: {
      emailRedirectTo: `${location.origin}/app/entrar`,
      captchaToken: token.value ?? undefined,
      data: { sistema: 'hub', nome: nome.value.trim(), empresa: empresa.value.trim(), termos: VERSAO_TERMOS },
    },
  })
  ocupado.value = false
  captcha.value?.reset()
  if (error) { erro.value = traduzir(error.message); return }
  // Com a confirmação por e-mail ligada não vem sessão: a pessoa confirma e depois entra.
  if (data.session) await supabase.auth.signOut()
  enviado.value = true
}
</script>
<template>
  <main class="tela">
    <div class="cartao caixa">
      <router-link to="/" class="marca" :aria-label="$t('DED AI Hub, página inicial')"><Logo :altura="30" /></router-link>
      <SeletorIdioma class="idioma-entrar" />
      <template v-if="enviado">
        <h1>{{ $t('Confira o seu e-mail') }}</h1>
        <p>{{ $t('Mandamos um link para {email}. Confirme o endereço e depois entre: a sua organização já estará pronta, com 14 dias de teste grátis.', { email: email.trim() }) }}</p>
        <router-link to="/app/entrar" class="btn btn-primario cheio volta">{{ $t('Ir para o login') }}</router-link>
      </template>
      <form v-else @submit.prevent="criar">
        <h1>{{ $t('Criar conta grátis') }}</h1>
        <p class="muted sub">{{ $t('14 dias de teste, sem cartão de crédito.') }}</p>
        <p v-if="erro" class="alerta">{{ erro }}</p>
        <label class="campo"><span>{{ $t('Seu nome') }}</span><input v-model="nome" autocomplete="name" required maxlength="120" /></label>
        <label class="campo"><span>{{ $t('Empresa') }}</span><input v-model="empresa" autocomplete="organization" required maxlength="120" /></label>
        <label class="campo"><span>{{ $t('E-mail de trabalho') }}</span><input v-model="email" type="email" autocomplete="email" required /></label>
        <label class="campo"><span>{{ $t('Senha') }}</span><input v-model="senha" type="password" autocomplete="new-password" minlength="8" required /></label>
        <label class="aceite">
          <input v-model="aceite" type="checkbox" />
          <span>{{ $t('Li e aceito:') }} <router-link to="/termos" target="_blank">{{ $t('Termos de uso') }}</router-link> ·
            <router-link to="/privacidade" target="_blank">{{ $t('Política de privacidade') }}</router-link> ·
            <router-link to="/dpa" target="_blank">{{ $t('Acordo de tratamento de dados') }}</router-link></span>
        </label>
        <Captcha ref="captcha" acao="cadastro" @token="token = $event" />
        <button class="btn btn-primario cheio" :disabled="ocupado">{{ ocupado ? $t('Criando…') : $t('Criar conta') }}</button>
        <p class="muted pequeno rodape">{{ $t('Já tem conta?') }} <router-link to="/app/entrar">{{ $t('Entrar') }}</router-link></p>
      </form>
    </div>
    <Copyright />
  </main>
</template>
<style scoped>
.tela { min-height: 100vh; display: grid; place-items: center; align-content: center; gap: 18px; padding: 20px; background: radial-gradient(circle at 30% 20%, #e9e8ff, var(--fundo) 60%); }
.caixa { width: min(440px, 100%); padding: 32px; position: relative; }
.marca { display: flex; align-items: center; gap: 10px; color: var(--texto); margin-bottom: 22px; }
h1 { font-size: 22px; margin-bottom: 6px; }
.sub { margin-bottom: 16px; }
.cheio { width: 100%; justify-content: center; }
.volta { margin-top: 18px; }
.aceite { display: flex; gap: 10px; align-items: flex-start; font-size: 14px; line-height: 1.5; margin: 6px 0 14px; }
.aceite input { margin-top: 4px; }
.rodape { margin-top: 18px; }
.idioma-entrar { position: absolute; top: 18px; right: 20px; }
</style>
