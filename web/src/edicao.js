// Onde o painel está rodando.
//   Nuvem DED AI (hub.dedai.com.br): configuração no build (variáveis VITE_* do Netlify).
//   Instalação própria (docker compose, Community ou com licença): o contêiner "web" escreve o
//   /config.js na subida com o endereço e a chave pública da instalação — a mesma imagem serve a todos.
const cfg = (typeof window !== 'undefined' && window.__HUB_CONFIG__) || {}

export const NUVEM = !cfg.propria && import.meta.env.VITE_EDICAO !== 'propria'
export const SUPABASE_URL = cfg.supabaseUrl || import.meta.env.VITE_SUPABASE_URL || 'http://localhost:54321'
export const SUPABASE_ANON_KEY = cfg.anonKey || import.meta.env.VITE_SUPABASE_ANON_KEY || 'anon'
// Verificação anti-robô (Cloudflare Turnstile) só na nuvem.
export const TURNSTILE_SITE_KEY = NUVEM ? (import.meta.env.VITE_TURNSTILE_SITE_KEY || '0x4AAAAAAGxabDPqvWLU_ro0').trim() : ''
export const SITE_PRECOS = 'https://hub.dedai.com.br/#precos'
// Versão da imagem da instalação própria (vem do /config.js); vazio na nuvem.
export const VERSAO = cfg.versao && cfg.versao !== 'dev' ? cfg.versao : ''
