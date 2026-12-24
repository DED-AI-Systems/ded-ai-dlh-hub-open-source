// Cliente do Supabase no schema "HubDedAI". A anon key é pública; quem protege os dados é o RLS.
import { createClient } from '@supabase/supabase-js'
import { SUPABASE_ANON_KEY, SUPABASE_URL } from './edicao.js'

export const supabase = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, { db: { schema: 'HubDedAI' } })

export class Erro extends Error {}
// A tarefa não terminou no prazo. status: 'pendente' (ninguém pegou) ou 'executando' (a fonte não respondeu).
export class TempoEsgotado extends Erro {
  constructor(status) { super('Tempo esgotado.'); this.status = status }
}

function check({ data, error }) {
  if (error) throw new Erro(traduzir(error.message || String(error)))
  return data
}

export function traduzir(msg) {
  if (/captcha/i.test(msg)) return 'Confirme que você não é um robô e tente de novo.'
  if (/Invalid login credentials/i.test(msg)) return 'E-mail ou senha incorretos.'
  if (/Invalid schema|schema must be one of/i.test(msg)) return 'O Hub está em manutenção: o banco ainda não foi liberado. Tente de novo em instantes.'
  if (/JWT expired/i.test(msg)) return 'Sessão expirada. Entre de novo.'
  if (/row-level security|permission denied/i.test(msg)) return 'Sem permissão para esta ação.'
  return msg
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
    if (t.status === 'falhou') throw new Erro(t.erro || 'A tarefa falhou.')
    await new Promise(r => setTimeout(r, Math.min(1500, Math.max(0, fim - Date.now()))))
  }
  if (erroNoPrazo) throw new TempoEsgotado(status)
  throw new Erro('O worker não respondeu a tempo. Tente de novo em instantes.')
}

// Teste de conexão: no máximo 1 minuto. Depois disso, erro de conexão.
export const TESTE_MS = 60000
export function erroDeTeste(e, oque = 'a fonte') {
  if (!(e instanceof TempoEsgotado)) return e.message
  return e.status === 'executando'
    ? `Erro de conexão: ${oque} não respondeu em 1 minuto. Confira endereço, porta, usuário e senha, e se o servidor aceita conexões de fora (firewall/liberação de IP).`
    : 'Erro de conexão: o teste não começou em 1 minuto (o serviço de testes da DED AI não respondeu). Tente de novo em instantes ou fale com a DED AI.'
}

export const fmt = {
  data(v) {
    if (!v) return '—'
    return new Date(v).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Sao_Paulo' })
  },
  relativo(v) {
    if (!v) return 'nunca'
    const s = Math.round((Date.now() - new Date(v)) / 1000)
    if (s < 60) return 'agora'
    if (s < 3600) return `há ${Math.floor(s / 60)} min`
    if (s < 86400) return `há ${Math.floor(s / 3600)} h`
    return `há ${Math.floor(s / 86400)} d`
  },
  num(v) { return Number(v ?? 0).toLocaleString('pt-BR') },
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
  banco: 'Bancos de dados', arquivo: 'Arquivos', api: 'APIs', saas: 'SaaS e ERPs', publico: 'Dados públicos', destino: 'Destinos',
}

export const POLITICAS = {
  hash: 'Pseudonimizar (hash): cruza dados sem expor',
  mask: 'Mascarar: ***.456.789-**, an***@empresa.com',
  drop: 'Remover a coluna',
  keep: 'Manter (base legal registrada)',
}

export const AGENDAS = [
  { label: 'Manual', cron: '' },
  { label: 'A cada hora', cron: '0 * * * *' },
  { label: 'A cada 6 horas', cron: '0 */6 * * *' },
  { label: 'Todo dia às 6h', cron: '0 6 * * *' },
  { label: 'Dias úteis às 7h', cron: '0 7 * * 1-5' },
  { label: 'Toda segunda às 6h', cron: '0 6 * * 1' },
]
