<script setup>
import SeletorIdioma from '../components/SeletorIdioma.vue'
import Copyright from '../components/Copyright.vue'
import Logo from '../components/Logo.vue'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { nomePapel, store, trocarOrg } from '../store.js'
import { supabase } from '../supabase.js'
import { SITE_PRECOS, VERSAO } from '../edicao.js'
import { t as $t, LOCALE } from '../i18n.js'

const router = useRouter()
const route = useRoute()
// Sem organização ainda: só as páginas da equipe DED AI abrem (para criar a primeira)
const semOrg = computed(() => !store.orgs.length && !(store.superAdmin && ['/app/organizacoes', '/app/construtor', '/app/auditoria'].includes(route.path)))
const nav = computed(() => [
  { to: '/app/painel', label: $t('Painel'), icone: 'M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z' },
  { to: '/app/conexoes', label: $t('Conexões'), icone: 'M4 12h6m4 0h6M10 12a2 2 0 1 0 4 0 2 2 0 1 0-4 0' },
  { to: '/app/processos', label: $t('Processos'), icone: 'M4 6h4v4H4zM16 14h4v4h-4zM10 6h10M4 14h6M8 8h6a2 2 0 0 1 2 2v4' },
  { to: '/app/fontes', label: $t('Fontes'), icone: 'M5 6c0-1.7 3.1-3 7-3s7 1.3 7 3-3.1 3-7 3-7-1.3-7-3Zm0 0v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3' },
  { to: '/app/destinos', label: $t('Destinos'), icone: 'M12 3v12m0 0-4-4m4 4 4-4M5 21h14' },
  ...(store.temConstrutor ? [{ to: '/app/construtor', label: $t('Construtor'), icone: 'm14 7 3-3 3 3-3 3m-3-3L4 17v3h3L17 10' }] : []),
  ...(store.semCreditos ? [] : [{ to: '/app/creditos', label: $t('Créditos'), icone: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 4v10m-3-7.5c0-1 1.3-1.8 3-1.8s3 .8 3 1.8-1.3 1.7-3 1.7-3 .8-3 1.8 1.3 1.8 3 1.8 3-.8 3-1.8' }]),
  { to: '/app/configuracoes', label: $t('Configurações'), icone: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm7.4-3a7.4 7.4 0 0 0-.1-1.3l2-1.6-2-3.4-2.4 1a7.4 7.4 0 0 0-2.2-1.3L14.3 3h-4l-.4 2.4a7.4 7.4 0 0 0-2.2 1.3l-2.4-1-2 3.4 2 1.6a7.4 7.4 0 0 0 0 2.6l-2 1.6 2 3.4 2.4-1a7.4 7.4 0 0 0 2.2 1.3l.4 2.4h4l.4-2.4a7.4 7.4 0 0 0 2.2-1.3l2.4 1 2-3.4-2-1.6c.1-.4.1-.9.1-1.3Z' },
])
const navSuper = [
  { to: '/app/organizacoes', label: $t('Organizações'), icone: 'M4 21V7l8-4 8 4v14M9 21v-6h6v6' },
  { to: '/app/auditoria', label: $t('Auditoria'), icone: 'M9 12h6M9 16h6M7 3h10l2 3v15H5V6Z' },
]
const statusOrg = computed(() => {
  const o = store.org
  if (!o) return null
  if (!store.nuvem) return null
  if (o.status === 'teste') return { cls: 'aviso', txt: $t('Teste até {v0}', { v0: (new Date(o.teste_ate + 'T12:00').toLocaleDateString(LOCALE)) }) }
  if (o.status === 'suspensa' || o.status === 'cancelada') return { cls: 'erro', txt: o.status === 'suspensa' ? $t('Suspensa') : $t('Cancelada') }
  return null
})
function mudarOrg(e) { trocarOrg(e.target.value); router.push('/app/painel') }
async function sair() { await supabase.auth.signOut(); router.push('/app/entrar') }
</script>

<template>
  <div class="app">
    <aside class="menu">
      <router-link to="/app" class="marca" :aria-label="$t('DED AI Hub')"><Logo tema="escuro" :altura="26" /></router-link>
      <label class="workspace" v-if="store.orgs.length">
        <span>{{ $t('Organização') }}</span>
        <select :value="store.orgId" @change="mudarOrg">
          <option v-for="o in store.orgs" :key="o.id" :value="o.id">{{ o.nome }}</option>
        </select>
      </label>
      <nav>
        <router-link v-for="i in nav" :key="i.to" :to="i.to">
          <svg viewBox="0 0 24 24" width="18" height="18"><path :d="i.icone" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" /></svg>
          {{ i.label }}
        </router-link>
      </nav>
      <template v-if="store.superAdmin">
        <p class="secao">{{ $t('DED AI') }}</p>
        <nav>
          <router-link v-for="i in navSuper" :key="i.to" :to="i.to">
            <svg viewBox="0 0 24 24" width="18" height="18"><path :d="i.icone" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" /></svg>
            {{ i.label }}
          </router-link>
        </nav>
      </template>
      <div class="rodape">
        <span class="email">{{ store.user?.email }}</span>
        <small v-if="store.papel" class="papel">{{ nomePapel(store.papel) }}</small>
        <span class="linha acoes-rodape"><button class="btn-link btn sair" @click="sair">{{ $t('Sair') }}</button><SeletorIdioma escuro /></span>
        <a v-if="store.nomeEdicao" class="edicao" :href="SITE_PRECOS" target="_blank" rel="noopener"
           :title="store.instancia.licenca ? $t('Licença de {v0}', { v0: (store.instancia.licenca.cliente) }) : $t('Licença Elastic 2.0 — conheça os planos')">{{ store.nomeEdicao }}<template v-if="VERSAO"> · v{{ VERSAO }}</template></a>
        <Copyright claro />
      </div>
    </aside>
    <main class="conteudo">
      <div v-if="statusOrg" class="faixa" :class="statusOrg.cls">{{ store.org.nome }}: {{ statusOrg.txt }}.
        <a href="https://wa.me/5531983265605" target="_blank" rel="noopener">{{ $t('Falar com a DED AI') }}</a></div>
      <div v-if="semOrg" class="vazio cartao">
        <h3>{{ $t('Nenhuma organização liberada') }}</h3>
        <p v-if="store.superAdmin">{{ $t('Crie a primeira em') }} <router-link to="/app/organizacoes">{{ $t('Organizações') }}</router-link>.</p>
        <p v-else>{{ $t('Peça à DED AI para incluir o seu usuário na organização da sua empresa.') }}</p>
      </div>
      <router-view v-else :key="store.orgId + $route.fullPath" />
    </main>
  </div>
</template>

<style scoped>
.app { display: grid; grid-template-columns: 232px 1fr; min-height: 100vh; }
.menu { background: var(--menu); color: var(--menu-texto); padding: 18px 12px; display: flex; flex-direction: column; position: sticky; top: 0; height: 100vh; }
.marca { display: flex; align-items: center; gap: 10px; color: #fff; font-size: 16px; padding: 4px 8px 18px; }
.marca strong { font-weight: 600; }
.workspace { display: flex; flex-direction: column; gap: 4px; padding: 0 6px 16px; font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: #8d8db0; }
.workspace select { background: var(--menu-2); border-color: #34345a; color: #fff; height: 36px; text-transform: none; letter-spacing: 0; font-size: 14px; }
nav { display: flex; flex-direction: column; gap: 2px; }
nav a { display: flex; align-items: center; gap: 10px; padding: 9px 10px; border-radius: 7px; color: var(--menu-texto); font-weight: 500; }
nav a:hover { background: var(--menu-2); color: #fff; }
nav a.router-link-active { background: var(--menu-2); color: #fff; box-shadow: inset 3px 0 0 var(--primaria); }
.secao { margin: 20px 10px 6px; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: #7c7ca0; }
.acoes-rodape { justify-content: space-between; }
.rodape { margin-top: auto; padding: 12px 8px 0; border-top: 1px solid #2c2c4a; display: flex; flex-direction: column; gap: 4px; }
.email { font-size: 13px; overflow: hidden; text-overflow: ellipsis; }
.papel { color: #a9a9ff; font-size: 11px; text-transform: uppercase; letter-spacing: .04em; }
.sair { color: #a9a9ff; justify-content: flex-start; }
.conteudo { padding: 28px 36px 60px; min-width: 0; }
.faixa { margin: -8px 0 20px; padding: 10px 14px; border-radius: 8px; background: var(--aviso-claro); color: #6f4c00; font-size: 14px; }
.faixa.erro { background: var(--erro-claro); color: #8f1f25; }
@media (max-width: 860px) { .app { grid-template-columns: 1fr; } .menu { position: static; height: auto; } .conteudo { padding: 20px; } }
.edicao { display: inline-block; font-size: .72rem; letter-spacing: .02em; padding: .15rem .5rem; border-radius: 999px; background: rgba(255,255,255,.1); color: inherit; text-decoration: none; margin: .25rem 0 }
.edicao:hover { background: rgba(255,255,255,.18) }
</style>
