import { t as $t } from './i18n.js'
// Máscaras e validação dos campos brasileiros (CPF/CNPJ, telefone, CEP, UF...).
// Uso: <input v-model="org.documento" v-mascara="'cpfcnpj'" />
// A diretiva formata enquanto digita (e o valor que veio do banco) e ajusta teclado e tamanho.

const so = (v) => String(v ?? '').replace(/\D/g, '')
const aplicar = (dig, molde) => {
  let i = 0, out = ''
  for (const c of molde) {
    if (i >= dig.length) break
    out += c === '#' ? dig[i++] : c
  }
  return out
}

export const FORMATOS = {
  cpf: { fmt: (v) => aplicar(so(v).slice(0, 11), '###.###.###-##'), modo: 'numeric', max: 14, ph: '000.000.000-00' },
  cnpj: { fmt: (v) => aplicar(so(v).slice(0, 14), '##.###.###/####-##'), modo: 'numeric', max: 18, ph: '00.000.000/0000-00' },
  cpfcnpj: {
    fmt: (v) => { const d = so(v).slice(0, 14); return d.length <= 11 ? aplicar(d, '###.###.###-##') : aplicar(d, '##.###.###/####-##') },
    modo: 'numeric', max: 18, ph: $t('CPF ou CNPJ'),
  },
  telefone: {
    fmt: (v) => { const d = so(v).slice(0, 11); return d.length <= 10 ? aplicar(d, '(##) ####-####') : aplicar(d, '(##) #####-####') },
    modo: 'tel', max: 15, ph: '(31) 99999-9999',
  },
  cep: { fmt: (v) => aplicar(so(v).slice(0, 8), '#####-###'), modo: 'numeric', max: 9, ph: '00000-000' },
  uf: { fmt: (v) => String(v ?? '').replace(/[^a-z]/gi, '').slice(0, 2).toUpperCase(), modo: 'text', max: 2, ph: 'MG' },
  numero: { fmt: (v) => String(v ?? '').replace(/[^0-9a-zA-Z/ -]/g, '').slice(0, 10).toUpperCase(), modo: 'text', max: 10, ph: '123' },
  inscricao: { fmt: (v) => String(v ?? '').replace(/[^0-9.\-/]/g, '').slice(0, 20), modo: 'numeric', max: 20, ph: $t('só números') },
}

function formatar(el, tipo) {
  const f = FORMATOS[tipo]
  if (!f) return
  const novo = f.fmt(el.value)
  if (novo !== el.value) {
    el.value = novo
    el.dispatchEvent(new Event('input', { bubbles: true }))
  }
}

export const vMascara = {
  mounted(el, { value: tipo }) {
    const f = FORMATOS[tipo]
    if (!f) return
    el.inputMode = f.modo
    el.maxLength = f.max
    if (!el.placeholder) el.placeholder = f.ph
    el.autocomplete = { telefone: 'tel', cep: 'postal-code', uf: 'address-level1' }[tipo] || el.autocomplete || 'off'
    el._mascara = () => formatar(el, tipo)
    el.addEventListener('input', el._mascara)
    formatar(el, tipo)
  },
  updated(el, { value: tipo }) { formatar(el, tipo) },
  unmounted(el) { el.removeEventListener('input', el._mascara) },
}

// ------------------------------------------------------------------ validação
function cpfValido(d) {
  if (d.length !== 11 || /^(\d)\1+$/.test(d)) return false
  const dv = (n) => { let s = 0; for (let i = 0; i < n; i++) s += +d[i] * (n + 1 - i); const r = (s * 10) % 11; return r === 10 ? 0 : r }
  return dv(9) === +d[9] && dv(10) === +d[10]
}
function cnpjValido(d) {
  if (d.length !== 14 || /^(\d)\1+$/.test(d)) return false
  const dv = (n) => { const p = n === 12 ? [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] : [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    const s = p.reduce((a, w, i) => a + +d[i] * w, 0) % 11; return s < 2 ? 0 : 11 - s }
  return dv(12) === +d[12] && dv(13) === +d[13]
}
export const UFS = ['AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG', 'PA', 'PB', 'PR', 'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO']

// Devolve a primeira mensagem de erro, ou '' se estiver tudo certo. Campos vazios são aceitos.
export function validar(campos) {
  for (const [tipo, valor, nome] of campos) {
    const v = String(valor ?? '').trim()
    if (!v) continue
    const d = so(v)
    if (tipo === 'cpfcnpj' && !(d.length === 11 ? cpfValido(d) : d.length === 14 && cnpjValido(d))) return $t('{v0}: CPF ou CNPJ inválido.', { v0: (nome) })
    if (tipo === 'telefone' && !(d.length === 10 || d.length === 11)) return $t('{v0}: informe DDD e número.', { v0: (nome) })
    if (tipo === 'cep' && d.length !== 8) return $t('{v0}: o CEP tem 8 números.', { v0: (nome) })
    if (tipo === 'uf' && !UFS.includes(v.toUpperCase())) return $t('{v0}: UF inválida.', { v0: (nome) })
    if (tipo === 'email' && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v)) return $t('{v0}: e-mail inválido.', { v0: (nome) })
  }
  return ''
}

// Endereço pelo CEP (ViaCEP, serviço público). Sem resposta: devolve null e nada muda.
export async function buscarCep(cep) {
  const d = so(cep)
  if (d.length !== 8) return null
  try {
    const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), 5000)
    const r = await fetch(`https://viacep.com.br/ws/${d}/json/`, { signal: ctl.signal }); clearTimeout(t)
    const j = await r.json()
    return j.erro ? null : { logradouro: j.logradouro, bairro: j.bairro, cidade: j.localidade, uf: j.uf, codigo_ibge: j.ibge }
  } catch { return null }
}
