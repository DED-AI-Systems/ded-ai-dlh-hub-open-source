import { t as $t } from './i18n.js'
// Status e erros das execuções em linguagem de quem usa o painel.
//   rotulo(execucao)  "Na fila", "Lendo a fonte", "Organizando os dados", "Sincronizando"...
//   erroAmigavel(txt) mensagem curta para o cliente + o texto técnico original (só a equipe DED AI vê)

export const ETAPAS = {
  ingest: { nome: $t('Leitura'), fazendo: $t('Lendo a fonte'), desc: $t('Busca os dados na fonte e aplica a LGPD') },
  refine: { nome: $t('Organização'), fazendo: $t('Organizando os dados'), desc: $t('Grava no lakehouse, por data, com catálogo') },
  entrega: { nome: $t('Entrega'), fazendo: $t('Entregando no destino'), desc: $t('Envia ao destino da conexão') },
  dbt: { nome: $t('Modelagem'), fazendo: $t('Modelando os dados'), desc: $t('Camadas prata e ouro') },
  gravacao: { nome: $t('Gravação'), fazendo: $t('Gravando no destino'), desc: $t('Grava no destino com manifesto e histórico') },
  manutencao: { nome: $t('Manutenção'), fazendo: $t('Fazendo manutenção'), desc: $t('Compactação e limpeza') },
}

// cls: cor do selo (ok, erro, info, aviso). anima: ponto pulsando.
export function rotulo(e) {
  if (!e?.status) return { cls: '', texto: $t('Nunca rodou') }
  const etapas = [...(e.execucao_etapas || [])].sort((a, b) => (a.ordem ?? 0) - (b.ordem ?? 0))
  switch (e.status) {
    case 'ok': return { cls: 'ok', texto: $t('Concluída') }
    case 'cancelada': return { cls: '', texto: $t('Cancelada') }
    case 'falhou': {
      const et = etapas.find(x => x.status === 'falhou')
      return { cls: 'erro', texto: et ? $t('Falhou na {v0}', { v0: ((ETAPAS[et.etapa]?.nome || et.etapa).toLowerCase()) }) : $t('Falhou') }
    }
    case 'pendente':
      return { cls: 'aviso', texto: $t('Na fila'), anima: true, titulo: $t('Aguardando uma máquina livre para começar') }
    case 'executando': {
      const agora = etapas.find(x => x.status === 'executando')
      if (agora) {
        const t = agora.tentativa > 1 ? ` · tentativa ${agora.tentativa}` : ''
        return { cls: 'info', texto: (ETAPAS[agora.etapa]?.fazendo || $t('Executando')) + t, anima: true }
      }
      if (etapas.some(x => x.status === 'ok')) return { cls: 'info', texto: $t('Indo para a próxima etapa'), anima: true }
      if (etapas.length || e.orquestrador === 'airflow') return { cls: 'info', texto: $t('Preparando'), anima: true }
      return { cls: 'info', texto: $t('Sincronizando'), anima: true }   // worker: leitura e entrega num passo só
    }
    default: return { cls: '', texto: e.status }
  }
}

const TECNICO = /AWS Batch job|arn:aws|Traceback|\{'jobArn'|Exception:|exitCode|statusReason|psycopg|sqlalchemy|botocore/i
const REGRAS = [
  [/créditos insuficientes/i, null],   // já é mensagem para o cliente
  [/invalid choice|no such command|ModuleNotFoundError|ImportError|CannotPullContainer|image.*not found/i,
    $t('Falha interna da DED AI ao iniciar esta etapa (não é problema na sua fonte). Fale com a DED AI se continuar.')],
  [/Spot Task was interrupted|Host EC2.*terminated/i,
    'A máquina que rodava a etapa foi desligada pela AWS. Rode de novo; a próxima tentativa costuma passar.'],
  [/attemptDurationSeconds|timed? ?out after|Job attempt duration exceeded|tempo limite/i,
    $t('A etapa passou do tempo limite. Se a fonte é grande, limite as tabelas ou use sincronização incremental.')],
  [/password authentication failed|Access denied for user|Login failed|invalid credentials|\b401\b|Unauthorized/i,
    $t('A fonte recusou o usuário ou a senha. Confira as credenciais da fonte e teste a conexão.')],
  [/permission denied|insufficient privilege|\b403\b|Forbidden/i,
    $t('O usuário da fonte não tem permissão de leitura em alguma tabela ou recurso selecionado.')],
  [/could not connect|connection refused|Connection timed out|Name or service not known|could not translate host|getaddrinfo|ECONNREFUSED|timeout expired/i,
    $t('Não foi possível conectar na fonte. Confira endereço e porta e se o servidor aceita conexões da DED AI.')],
  [/relation .* does not exist|Table .* doesn't exist|no such table|Invalid object name/i,
    $t('Uma tabela selecionada não existe mais na fonte. Atualize a lista de tabelas da conexão.')],
  [/a etapa não terminou|job interrompido|upstream_failed/i,
    $t('Não chegou a rodar porque a etapa anterior falhou.')],
  [/No space left|OutOfMemory|MemoryError|exit code 137|OOMKilled/i,
    $t('A etapa ficou sem memória. A equipe DED AI vai aumentar a máquina desta conexão.')],
]

export function erroAmigavel(texto) {
  const t = (texto || '').trim()
  if (!t) return { mensagem: '', tecnico: '' }
  // "ingest: ..." (uma linha por etapa que falhou): troca o nome da etapa pelo nome que o cliente vê
  const linhas = t.split('\n').map(l => {
    const m = l.match(/^(ingest|refine|entrega|dbt|manutencao):\s*(.*)$/s)
    return m ? { etapa: ETAPAS[m[1]]?.nome || m[1], txt: m[2] } : { etapa: '', txt: l }
  })
  const msgs = linhas.map(({ etapa, txt }) => {
    let m = null
    for (const [re, frase] of REGRAS) if (re.test(txt)) { m = frase ?? txt; break }
    if (!m) m = TECNICO.test(txt) ? 'Falha inesperada ao executar a etapa. Rode de novo; se repetir, fale com a DED AI.' : txt.slice(0, 300)
    return etapa ? `${etapa}: ${m}` : m
  })
  const mensagem = [...new Set(msgs)].join('\n')
  return { mensagem, tecnico: mensagem === t ? '' : t }
}

// O que o cliente vê: só que houve um erro (sem etapa, serviço ou causa técnica). Créditos é exceção,
// porque o cliente resolve sozinho. A equipe DED AI vê a causa em "Detalhes técnicos".
export const MSG_ERRO_CLIENTE = $t('Ocorreu um erro na execução. Se persistir, entre em contato com a DED AI.')
export function mensagemCliente(texto) {
  const t = (texto || '').trim()
  if (!t) return ''
  if (/créditos insuficientes/i.test(t)) return t.replace(/^[a-z]+:\s*/i, '')
  return MSG_ERRO_CLIENTE
}
