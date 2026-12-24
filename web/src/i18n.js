// Idiomas do Hub: português (padrão), espanhol e inglês, sem biblioteca.
// O texto em português é a chave: t('Conexões') devolve a tradução do idioma escolhido ou o
// próprio texto. Variáveis entre chaves: t('{n} de {total} usuários', { n: 3, total: 5 }).
// Trocar o idioma grava a escolha e recarrega a página (assim até os textos fixos mudam).
import es from './locales/es.json'
import en from './locales/en.json'

export const IDIOMAS = [
  { id: 'pt', nome: 'Português', curto: 'PT' },
  { id: 'es', nome: 'Español', curto: 'ES' },
  { id: 'en', nome: 'English', curto: 'EN' },
]
const IDS = IDIOMAS.map(i => i.id)
const CHAVE = 'hub_idioma'

function detectar() {
  try {
    const q = new URLSearchParams(window.location.search).get('lang')
    if (IDS.includes(q)) { localStorage.setItem(CHAVE, q); return q }
    const salvo = localStorage.getItem(CHAVE)
    if (IDS.includes(salvo)) return salvo
  } catch { /* sem localStorage */ }
  for (const l of navigator.languages || [navigator.language || 'pt']) {
    const c = String(l).slice(0, 2).toLowerCase()
    if (IDS.includes(c)) return c
  }
  return 'pt'
}

export const idioma = typeof window === 'undefined' ? 'pt' : detectar()
export const LOCALE = { pt: 'pt-BR', es: 'es-ES', en: 'en-US' }[idioma]
const DIC = { pt: {}, es, en }[idioma]
if (typeof document !== 'undefined') document.documentElement.lang = LOCALE

export function t(texto, vars) {
  if (texto == null) return ''
  let r = DIC[texto] ?? texto
  if (vars) r = r.replace(/\{(\w+)\}/g, (m, k) => (vars[k] ?? m))
  return r
}

export function mudarIdioma(id) {
  if (!IDS.includes(id) || id === idioma) return
  try { localStorage.setItem(CHAVE, id) } catch { /* sem localStorage */ }
  const u = new URL(window.location.href)
  u.searchParams.delete('lang')
  window.location.replace(u.toString())
}
