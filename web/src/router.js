import { createRouter, createWebHistory } from 'vue-router'
import { store, carregarSessao } from './store.js'
import { NUVEM } from './edicao.js'

const app = (path, view, meta = {}) => ({ path, component: () => import(`./views/app/${view}.vue`), meta })

const routes = [
  // Instalação própria: sem a página de vendas, abre direto o painel.
  NUVEM ? { path: '/', component: () => import('./views/Landing.vue'), meta: { publico: true } } : { path: '/', redirect: '/app' },
  { path: '/credenciais/:token', component: () => import('./views/Credenciais.vue'), meta: { publico: true } },
  // Termos, privacidade e DPA: só na nuvem (na instalação própria vale o termo do repositório)
  ...(NUVEM ? ['termos', 'privacidade', 'dpa'].map((doc) => ({ path: '/' + doc, component: () => import('./views/Legal.vue'), meta: { publico: true, doc } })) : []),
  { path: '/app/entrar', component: () => import('./views/Entrar.vue'), meta: { publico: true } },
  ...(NUVEM ? [{ path: '/app/criar-conta', component: () => import('./views/CriarConta.vue'), meta: { publico: true } }] : []),
  { path: '/app/definir-senha', component: () => import('./views/DefinirSenha.vue'), meta: { publico: true } },
  {
    path: '/app',
    component: () => import('./layouts/AppLayout.vue'),
    children: [
      { path: '', redirect: '/app/painel' },
      app('painel', 'Painel'),
      app('conexoes', 'Conexoes'),
      app('conexoes/nova', 'ConexaoNova', { gerir: true }),
      app('conexoes/:id', 'Conexao'),
      app('processos', 'Processos'),
      app('creditos', 'Creditos'),
      app('fontes', 'Recursos', { tipo: 'fonte' }),
      app('fontes/nova', 'RecursoForm', { tipo: 'fonte', gerir: true }),
      app('fontes/:id', 'RecursoForm', { tipo: 'fonte' }),
      app('destinos', 'Recursos', { tipo: 'destino' }),
      app('destinos/nova', 'RecursoForm', { tipo: 'destino', gerir: true }),
      app('destinos/:id', 'RecursoForm', { tipo: 'destino' }),
      app('construtor', 'Construtor', { superAdmin: true }),
      app('configuracoes', 'Configuracoes'),
      app('organizacoes', 'Organizacoes', { superAdmin: true }),
      app('auditoria', 'Auditoria'),
    ],
  },
  { path: '/:p(.*)*', redirect: NUVEM ? '/' : '/app' },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: (to) => (to.hash ? { el: to.hash, behavior: 'smooth' } : { top: 0 }),
})

router.beforeEach(async (to) => {
  if (to.meta.publico) return
  if (!store.pronto) await carregarSessao()
  if (!store.user) return { path: '/app/entrar', query: { volta: to.fullPath } }
  if (to.meta.superAdmin && !store.superAdmin) return '/app/conexoes'
  if (to.path === '/app/construtor' && !store.temConstrutor) return '/app/conexoes'
  if (to.path === '/app/creditos' && store.semCreditos) return '/app/conexoes'
})
