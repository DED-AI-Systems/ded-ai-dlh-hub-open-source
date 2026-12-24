// Cliente do Supabase no schema "HubDedAI". A anon key é pública; quem protege os dados é o RLS.
import { createClient } from '@supabase/supabase-js'
import { SUPABASE_ANON_KEY, SUPABASE_URL } from './edicao.js'
import { t as $t, LOCALE } from './i18n.js'

export const supabase = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, { db: { schema: 'HubDedAI' } })

export class Erro extends Error {}
// A tarefa não terminou no prazo. status: 'pendente' (ninguém pegou) ou 'executando' (a fonte não respondeu).
export class TempoEsgotado extends Erro {
  constructor(status) { super($t('Tempo esgotado.')); this.status = status }
}

function check({ data, error }) {
  if (error) throw new Erro(traduzir(error.message || String(error)))
  return data
}

export function traduzir(msg) {
  if (/captcha/i.test(msg)) return $t('Confirme que você não é um robô e tente de novo.')
  if (/Invalid login credentials/i.test(msg)) return $t('E-mail ou senha incorretos.')
  if (/Invalid schema|schema must be one of/i.test(msg)) return $t('O Hub está em manutenção: o banco ainda não foi liberado. Tente de novo em instantes.')
  if (/JWT expired/i.test(msg)) return $t('Sessão expirada. Entre de novo.')
  if (/row-level security|permission denied/i.test(msg)) return $t('Sem permissão para esta ação.')
  // mensagens do banco (raise exception) em português: traduz pela mesma tabela, trocando os números
  const nums = []
  const molde = msg.replace(/\d+/g, (n) => { nums.push(n); return `{n${nums.length - 1}}` })
  const tr = $t(molde, Object.fromEntries(nums.map((n, i) => [`n${i}`, n])))
  return tr === molde ? msg : tr
}

export const db = {
  async list(table, { select = '*', eq = {}, order = 'criada_em', asc = false, limit } = {}) {
    let q = supabase.from(table).select(select)
    for (const [k, v] of Object.entries(eq)) q = q.eq(k, v)
    if (order) q = q.order(order, { ascending: asc })
    if (limit) q = q.limit(limit)
    return check(await q)
  },
  async get(table, id, select = '*') {
    return check(await supabase.from(table).select(select).eq('id', id).single())
  },
  async insert(table, row) { return check(await supabase.from(table).insert(row).select().single()) },
  async update(table, id, row) { return check(await supabase.from(table).update(row).eq('id', id).select().single()) },
  async remove(table, id) { return check(await supabase.from(table).delete().eq('id', id)) },
  async rpc(fn, args = {}) { return check(await supabase.rpc(fn, args)) },
}

// Pede uma tarefa ao worker (testar, listar tabelas, IA...) e espera o resultado.
export async function tarefa(tipo, alvo = null, entrada = {}, { timeoutMs = 180000, erroNoPrazo = false } = {}) {
  const id = await db.rpc('pedir_tarefa', { p_tipo: tipo, p_alvo: alvo, p_entrada: entrada })
  return esperarTarefa(id, timeoutMs, { erroNoPrazo })
}

export async function esperarTarefa(id, timeoutMs = 180000, { erroNoPrazo = false } = {}) {
  const fim = Date.now() + timeoutMs
  let status = 'pendente'
  while (Date.now() < fim) {
    const t = check(await supabase.from('tarefas').select('*').eq('id', id).single())
    status = t.status
    if (t.status === 'ok') return t.resultado
    if (t.status === 'falhou') throw new Erro(t.erro || $t('A tarefa falhou.'))
    await new Promise(r => setTimeout(r, Math.min(1500, Math.max(0, fim - Date.now()))))
  }
  if (erroNoPrazo) throw new TempoEsgotado(status)
  throw new Erro($t('O worker não respondeu a tempo. Tente de novo em instantes.'))
}

// Teste de conexão: no máximo 1 minuto. Depois disso, erro de conexão.
export const TESTE_MS = 60000
export function erroDeTeste(e, oque = $t('a fonte')) {
  if (!(e instanceof TempoEsgotado)) return e.message
  return e.status === 'executando'
    ? $t('Erro de conexão: {v0} não respondeu em 1 minuto. Confira endereço, porta, usuário e senha, e se o servidor aceita conexões de fora (firewall/liberação de IP).', { v0: (oque) })
    : $t('Erro de conexão: o teste não começou em 1 minuto (o serviço de testes da DED AI não respondeu). Tente de novo em instantes ou fale com a DED AI.')
}

export const fmt = {
  data(v) {
    if (!v) return '—'
    return new Date(v).toLocaleString(LOCALE, { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Sao_Paulo' })
  },
  relativo(v) {
    if (!v) return $t('nunca')
    const s = Math.round((Date.now() - new Date(v)) / 1000)
    if (s < 60) return $t('agora')
    if (s < 3600) return $t('há {v0} min', { v0: (Math.floor(s / 60)) })
    if (s < 86400) return $t('há {v0} h', { v0: (Math.floor(s / 3600)) })
    return $t('há {v0} d', { v0: (Math.floor(s / 86400)) })
  },
  num(v) { return Number(v ?? 0).toLocaleString(LOCALE) },
  bytes(v) {
    const n = Number(v || 0)
    if (n < 1024) return `${n} B`
    const u = ['KB', 'MB', 'GB', 'TB']; let x = n / 1024, i = 0
    while (x >= 1024 && i < u.length - 1) { x /= 1024; i++ }
    return `${x.toFixed(1).replace('.', ',')} ${u[i]}`
  },
  duracao(a, b) {
    if (!a || !b) return '—'
    const s = Math.round((new Date(b) - new Date(a)) / 1000)
    return s < 60 ? `${s}s` : `${Math.floor(s / 60)}min ${s % 60}s`
  },
}

export const CATEGORIAS = {
  banco: $t('Bancos de dados'), arquivo: $t('Arquivos'), api: 'APIs', saas: $t('SaaS e ERPs'), publico: $t('Dados públicos'), destino: $t('Destinos'),
}

export const POLITICAS = {
  hash: $t('Pseudonimizar (hash): cruza dados sem expor'),
  mask: $t('Mascarar: ***.456.789-**, an***@empresa.com'),
  drop: $t('Remover a coluna'),
  keep: $t('Manter (base legal registrada)'),
}

export const AGENDAS = [
  { label: $t('Manual'), cron: '' },
  { label: $t('A cada hora'), cron: '0 * * * *' },
  { label: $t('A cada 6 horas'), cron: '0 */6 * * *' },
  { label: $t('Todo dia às 6h'), cron: '0 6 * * *' },
  { label: $t('Dias úteis às 7h'), cron: '0 7 * * 1-5' },
  { label: $t('Toda segunda às 6h'), cron: '0 6 * * 1' },
]
