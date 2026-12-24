// Sessão e organização atual (como o "workspace" do Airbyte).
import { reactive } from 'vue'
import { supabase, db } from './supabase.js'
import { NUVEM } from './edicao.js'
import { t as $t } from './i18n.js'

const KEY = 'hub.org'

export const store = reactive({
  pronto: false,
  user: null,
  bloqueio: '',
  superAdmin: false,
  orgs: [],
  orgId: null,
  // Instalação: { edicao: 'cloud' | 'community' | 'autogerida', licenca: { plano, cliente, expira_em, recursos } }
  instancia: { edicao: NUVEM ? 'cloud' : 'community', licenca: null },
  get org() { return this.orgs.find(o => o.id === this.orgId) || null },
  get papel() {
    if (this.superAdmin) return 'super'
    return this.org?.membros?.find(m => m.user_id === this.user?.id)?.papel || null
  },
  // Hierarquia (as mesmas regras estão no banco: RLS e funções pode_*).
  get podeGerir() { return ['super', 'admin'].includes(this.papel) },                              // pessoas, empresa, faturas
  get podeOperar() { return ['super', 'admin', 'tech_lead'].includes(this.papel) },               // apagar, pausar, zerar
  get podeEditar() { return ['super', 'admin', 'tech_lead', 'desenvolvedor'].includes(this.papel) }, // criar e editar
  get podeExecutar() { return !!this.papel },
  // Recurso do plano da organização (a organização pode ter liberação própria, como no banco).
  recurso(chave) {
    const o = this.org
    if (!o) return undefined
    return o.recursos?.[chave] ?? o.planos?.recursos?.[chave]
  },
  get semCreditos() { return !!this.recurso('sem_creditos') },
  get papeisAvancados() { return !!this.recurso('papeis_avancados') },
  get nuvem() { return this.instancia.edicao === 'cloud' },
  get temConstrutor() { return this.superAdmin && (this.nuvem || !!this.instancia.licenca?.recursos?.construtor_ia) },
  get nomeEdicao() {
    if (this.nuvem) return ''
    const l = this.instancia.licenca
    return l ? $t('{v0} · instalação própria', { v0: (({ essencial: 'Essencial', profissional: 'Premium', empresa: 'Enterprise' })[l.plano] || l.plano) }) : 'Community'
  },                                                     // rodar e cancelar
  get podeConvidar() { return ['super', 'admin', 'tech_lead'].includes(this.papel) },
  // Papéis que eu posso dar ou tirar: admin dá todos; tech lead, desenvolvedor e QA.
  papeisQuePossoDar() {
    if (['super', 'admin'].includes(this.papel)) return PAPEIS.map(p => p.id)
    if (this.papel === 'tech_lead') return ['desenvolvedor', 'qa']
    return []
  },
  // Papéis que o plano permite (Tech lead: Premium e Enterprise).
  papeisDoPlano() {
    return this.papeisQuePossoDar().filter(p => p !== 'tech_lead' || this.papeisAvancados)
  },
})

export const PAPEIS = [
  { id: 'admin', nome: 'Admin', desc: $t('Tudo na organização: pessoas, dados da empresa, créditos e exclusões.') },
  { id: 'tech_lead', nome: $t('Tech lead'), desc: $t('Cria, edita, apaga, pausa e roda integrações. Convida desenvolvedores e QAs.') },
  { id: 'desenvolvedor', nome: $t('Desenvolvedor'), desc: $t('Cria e edita fontes, destinos e conexões e roda execuções.') },
  { id: 'qa', nome: 'QA', desc: $t('Vê tudo, inclusive logs e erros, e roda execuções para testar. Não edita.') },
]
export const nomePapel = (id) => (id === 'super' ? $t('Super admin') : PAPEIS.find(p => p.id === id)?.nome || id)

const SEM_ACESSO = $t('Esta conta não tem acesso ao DED AI Hub. Se ela é do Obras, use outro e-mail ou fale com a DED AI.')

export async function carregarInstancia() {
  try {
    const { data } = await supabase.rpc('instancia')
    if (data) store.instancia = data
  } catch { /* banco antigo: fica o padrão */ }
}

export async function carregarSessao() {
  await carregarInstancia()
  const { data } = await supabase.auth.getSession()
  store.user = data.session?.user || null
  if (store.user) {
    // Mesmo login do Supabase do Obras: só entra quem é do Hub (ou da equipe DED AI)
    const { data: ok, error } = await supabase.rpc('tem_acesso_hub')
    if (error || !ok) {
      store.bloqueio = error ? $t('Não foi possível conferir o seu acesso. Tente de novo.') : SEM_ACESSO
      await supabase.auth.signOut()
      store.user = null
    } else {
      store.bloqueio = ''
      await carregarOrgs()
    }
  }
  store.pronto = true
}

export async function carregarOrgs() {
  const sup = await supabase.from('super_admins').select('user_id').eq('user_id', store.user.id)
  store.superAdmin = (sup.data || []).length > 0
  store.orgs = await db.list('organizacoes', { select: '*, membros(user_id, papel), planos(nome, recursos)', order: 'nome', asc: true })
  let salvo = null
  try { salvo = localStorage.getItem(KEY) } catch { /* sem storage */ }
  store.orgId = store.orgs.some(o => o.id === salvo) ? salvo : store.orgs[0]?.id || null
}

export function trocarOrg(id) {
  store.orgId = id
  try { localStorage.setItem(KEY, id) } catch { /* sem storage */ }
}

supabase.auth.onAuthStateChange((_evento, sessao) => {
  const antes = store.user?.id
  store.user = sessao?.user || null
  if (store.user && store.user.id !== antes && store.pronto) carregarSessao()
})
