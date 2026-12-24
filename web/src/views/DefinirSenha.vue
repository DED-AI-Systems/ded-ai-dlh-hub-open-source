<script setup>
import Copyright from '../components/Copyright.vue'
// Destino do convite e do "esqueci a senha": o link já traz a sessão; aqui a pessoa cria a senha.
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { supabase, traduzir } from '../supabase.js'
import { carregarSessao, store } from '../store.js'
import { t as $t } from '../i18n.js'

const router = useRouter()
const senha = ref('')
const confirmacao = ref('')
const erro = ref('')
const temSessao = ref(null)
onMounted(async () => {
  await new Promise(r => setTimeout(r, 400)) // o cliente lê o token da URL
  const { data } = await supabase.auth.getSession()
  temSessao.value = !!data.session
})
async function salvar() {
  erro.value = ''
  if (senha.value.length < 8) { erro.value = $t('Use pelo menos 8 caracteres.'); return }
  if (senha.value !== confirmacao.value) { erro.value = $t('As senhas não conferem.'); return }
  const { error } = await supabase.auth.updateUser({ password: senha.value })
  if (error) { erro.value = traduzir(error.message); return }
  store.pronto = false
  await carregarSessao()
  router.push('/app/painel')
}
</script>
<template>
  <main class="tela">
    <form class="cartao caixa" @submit.prevent="salvar">
      <h1>{{ $t('Crie a sua senha') }}</h1>
      <p v-if="temSessao === false" class="alerta">{{ $t('Este link expirou ou já foi usado. Peça um novo em') }} <router-link to="/app/entrar">{{ $t('Esqueci a senha') }}</router-link>.</p>
      <template v-else>
        <p v-if="erro" class="alerta">{{ erro }}</p>
        <label class="campo"><span>{{ $t('Nova senha') }}</span><input v-model="senha" type="password" autocomplete="new-password" required /></label>
        <label class="campo"><span>{{ $t('Repita a senha') }}</span><input v-model="confirmacao" type="password" autocomplete="new-password" required /></label>
        <button class="btn btn-primario cheio">{{ $t('Salvar e entrar') }}</button>
      </template>
    </form>
    <Copyright />
  </main>
</template>
<style scoped>
.tela { min-height: 100vh; display: grid; place-items: center; align-content: center; gap: 18px; padding: 20px; }
.caixa { width: min(400px, 100%); padding: 32px; }
h1 { font-size: 22px; margin-bottom: 18px; }
.cheio { width: 100%; justify-content: center; }
</style>
