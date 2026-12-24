<script setup>
import SeletorIdioma from '../components/SeletorIdioma.vue'
import Copyright from '../components/Copyright.vue'
import Logo from '../components/Logo.vue'
// Página pública: o cliente abre o link e informa endereço, usuário e senha — sem precisar de conta.
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import FormularioCampos from '../components/FormularioCampos.vue'
import { db } from '../supabase.js'
import { t as $t } from '../i18n.js'

const token = useRoute().params.token
const pedido = ref(null)
const valores = ref({})
const erro = ref('')
const enviado = ref(false)
const ocupado = ref(false)
onMounted(async () => {
  try { pedido.value = await db.rpc('ver_pedido_credenciais', { p_token: token }) } catch (e) { erro.value = e.message }
})
async function enviar() {
  erro.value = ''; ocupado.value = true
  try { await db.rpc('enviar_credenciais', { p_token: token, p_valores: valores.value }); enviado.value = true }
  catch (e) { erro.value = e.message.replace(/^.*?Preencha/, $t('Preencha')) } finally { ocupado.value = false }
}
</script>
<template>
  <main class="tela">
    <div class="cartao caixa">
      <div class="marca linha"><Logo :altura="28" /><span class="espaco" /><SeletorIdioma /></div>
      <p v-if="!pedido && !erro" class="muted">{{ $t('Carregando…') }}</p>
      <p v-else-if="pedido?.erro" class="alerta">{{ pedido.erro }}</p>
      <div v-else-if="enviado" class="fim">
        <h1>{{ $t('Recebido, obrigado!') }}</h1>
        <p class="muted">{{ $t('As informações foram guardadas cifradas. A equipe de {p0} já pode usar o acesso. Pode fechar esta página.', { p0: (pedido.organizacao) }) }}</p>
      </div>
      <form v-else-if="pedido" @submit.prevent="enviar">
        <h1>{{ $t('Acesso a {p0}', { p0: (pedido.conector.titulo) }) }}</h1>
        <p class="muted intro"><strong>{{ pedido.organizacao }}</strong> {{ $t('pediu o acesso para') }} <strong>{{ pedido.nome_fonte }}</strong>.</p>
        <p v-if="pedido.mensagem" class="alerta info">{{ pedido.mensagem }}</p>
        <p v-if="erro" class="alerta">{{ erro }}</p>
        <FormularioCampos v-model="valores" :campos="pedido.campos" :avancados="false" />
        <p class="muted pequeno seg">{{ $t('🔒 Os dados vão direto para um cofre cifrado e não aparecem mais em nenhuma tela; só o motor de sincronização usa. O link vale uma única vez.') }}</p>
        <button class="btn btn-primario cheio" :disabled="ocupado">{{ ocupado ? $t('Enviando…') : $t('Enviar com segurança') }}</button>
      </form>
      <p v-else class="alerta">{{ erro }}</p>
    </div>
    <Copyright />
  </main>
</template>
<style scoped>
.tela { min-height: 100vh; display: grid; place-items: center; align-content: center; gap: 18px; padding: 20px; background: radial-gradient(circle at 70% 10%, #e9e8ff, var(--fundo) 60%); }
.caixa { width: min(560px, 100%); padding: 32px; }
.marca { display: flex; align-items: center; gap: 10px; margin-bottom: 22px; }
h1 { font-size: 22px; margin-bottom: 8px; }
.intro { margin-bottom: 18px; }
.seg { margin: 6px 0 16px; }
.cheio { width: 100%; justify-content: center; }
</style>
