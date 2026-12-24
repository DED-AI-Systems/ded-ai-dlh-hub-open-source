<script setup>
// Demonstração interativa da landing: uma integração do início ao fim, com dados fictícios.
// Nada aqui fala com o servidor: é uma simulação fiel ao que o painel faz de verdade.
import { computed, onUnmounted, ref, watch } from 'vue'

const props = defineProps({ linkZap: { type: Function, required: true } })
const emit = defineEmits(['contato'])

const PASSOS = ['Fonte', 'Acesso', 'Tabelas', 'LGPD', 'Destino', 'Execução', 'Resultado']
const passo = ref(0)

// ------------------------------------------------------------------ 1. fonte
const FONTES = [
  { id: 'erp', nome: 'ERP da empresa', tipo: 'Banco de dados', icone: '🗄️', campos: [['Endereço do servidor', 'erp.suaempresa.com.br'], ['Porta', '5432'], ['Usuário (somente leitura)', 'leitura_bi'], ['Senha', '••••••••••']] },
  { id: 'planilha', nome: 'Planilha de vendas', tipo: 'Excel / CSV', icone: '📊', campos: [['Link do arquivo', 'https://drive.suaempresa.com.br/vendas.xlsx'], ['Aba', 'Pedidos']] },
  { id: 'crm', nome: 'CRM comercial', tipo: 'Sistema de vendas', icone: '🤝', campos: [['Token de acesso', '••••••••••••••••'], ['Conta', 'suaempresa']] },
  { id: 'api', nome: 'API do e-commerce', tipo: 'API REST', icone: '🔌', campos: [['URL da API', 'https://api.sualoja.com.br/v2'], ['Chave', '••••••••••••']] },
]
const fonte = ref(null)

// ------------------------------------------------------------------ 2. acesso
const testando = ref(false)
const testado = ref(false)
function testar() {
  testando.value = true; testado.value = false
  setTimeout(() => { testando.value = false; testado.value = true }, 1400)
}
watch(fonte, () => { testado.value = false })

// ------------------------------------------------------------------ 3. tabelas
const TABELAS = ref([
  { nome: 'pedidos', linhas: 184230, colunas: 9, incremental: true, sel: true, cursor: 'atualizado_em' },
  { nome: 'clientes', linhas: 12480, colunas: 7, incremental: true, sel: true, cursor: 'atualizado_em' },
  { nome: 'produtos', linhas: 1530, colunas: 6, incremental: false, sel: true, cursor: '' },
  { nome: 'estoque_movimentos', linhas: 910402, colunas: 8, incremental: true, sel: false, cursor: 'data_movimento' },
])
const selecionadas = computed(() => TABELAS.value.filter(t => t.sel))
const totalLinhas = computed(() => selecionadas.value.reduce((a, t) => a + t.linhas, 0))

// ------------------------------------------------------------------ 4. LGPD
const CLIENTES = [
  { id: 1041, nome: 'Mariana Costa', cpf: '123.456.789-09', email: 'mariana.costa@email.com', telefone: '(31) 99876-5432', cidade: 'Belo Horizonte', total: 1840.5 },
  { id: 1042, nome: 'Rafael Souza', cpf: '987.654.321-00', email: 'rafael.s@email.com', telefone: '(11) 98765-1234', cidade: 'São Paulo', total: 932.1 },
  { id: 1043, nome: 'Juliana Lima', cpf: '456.789.123-45', email: 'ju.lima@email.com', telefone: '(21) 97654-3210', cidade: 'Rio de Janeiro', total: 2410.0 },
]
const PESSOAIS = { nome: 'Nome', cpf: 'CPF', email: 'E-mail', telefone: 'Telefone' }
const POLITICAS = [
  { id: 'hash', nome: 'Pseudonimizar', desc: 'Vira um código: dá para cruzar tabelas sem ver o dado.' },
  { id: 'mask', nome: 'Mascarar', desc: 'Mostra só parte: ***.456.789-**' },
  { id: 'drop', nome: 'Remover', desc: 'A coluna não sai da sua empresa.' },
  { id: 'keep', nome: 'Manter', desc: 'Só com base legal para isso.' },
]
const politica = ref('hash')
const excecoes = ref({})   // coluna -> política
const politicaDe = (col) => excecoes.value[col] || politica.value

function codigo(v) {
  // Pseudônimo estável (na plataforma é SHA-256 com sal por organização).
  let h = 2166136261
  for (const c of String(v)) h = Math.imul(h ^ c.charCodeAt(0), 16777619)
  return ((h >>> 0).toString(16) + (Math.imul(h, 2654435761) >>> 0).toString(16)).padEnd(16, '0').slice(0, 16)
}
function mascarar(col, v) {
  if (col === 'cpf') return `***.${v.slice(4, 11)}-**`
  if (col === 'email') { const [u, d] = v.split('@'); return `${u[0]}***@${d}` }
  if (col === 'telefone') return v.replace(/\d(?=\d{4})/g, '*')
  if (col === 'nome') return v.split(' ').map(p => p[0] + '***').join(' ')
  return v
}
function aplicar(col, v) {
  if (!PESSOAIS[col]) return v
  const p = politicaDe(col)
  if (p === 'hash') return codigo(v)
  if (p === 'mask') return mascarar(col, v)
  return v
}
const colunasSaida = computed(() => ['id', 'nome', 'cpf', 'email', 'telefone', 'cidade', 'total'].filter(c => !(PESSOAIS[c] && politicaDe(c) === 'drop')))

// ------------------------------------------------------------------ 5. destino e agenda
const DESTINOS = [
  { id: 'lake', nome: 'Lakehouse DED AI', desc: 'Organizado por data, com catálogo para consultas e BI. Nada para configurar.' },
  { id: 'banco', nome: 'Banco de dados da sua empresa', desc: 'PostgreSQL, MySQL, SQL Server, Oracle, MongoDB, DynamoDB ou Elasticsearch, sempre atualizado.' },
  { id: 'nuvem', nome: 'Nuvem da sua empresa', desc: 'Arquivos Parquet no seu bucket, por data.' },
]
const destino = ref('lake')
const AGENDAS = [['Todo dia às 6h', 'diária'], ['A cada hora', 'horária'], ['A cada 15 minutos', '15 min'], ['Só quando eu pedir', 'manual']]
const agenda = ref('Todo dia às 6h')

// ------------------------------------------------------------------ 6. execução
const etapas = computed(() => [
  { id: 'ingest', nome: 'Leitura', desc: 'Busca na fonte e aplica a LGPD' },
  { id: 'refine', nome: 'Organização', desc: 'Grava por data, com catálogo' },
  ...(destino.value === 'lake' ? [] : [{ id: 'entrega', nome: 'Entrega', desc: 'Envia ao seu destino' }]),
])
const estado = ref({})       // etapa -> pendente/executando/ok
const progresso = ref({})    // etapa -> 0..1
const log = ref([])
const rodando = ref(false)
const terminou = ref(false)
let timers = []
const agora = () => new Date().toLocaleTimeString('pt-BR', { timeZone: 'America/Sao_Paulo' })
const fmt = (n) => Math.round(n).toLocaleString('pt-BR')

function depois(ms, fn) { timers.push(setTimeout(fn, ms)) }
function rodar() {
  timers.forEach(clearTimeout); timers = []
  rodando.value = true; terminou.value = false; log.value = []
  estado.value = Object.fromEntries(etapas.value.map(e => [e.id, 'pendente']))
  progresso.value = Object.fromEntries(etapas.value.map(e => [e.id, 0]))
  const linha = (t) => log.value.push(`${agora()}  ${t}`)
  let t = 0
  linha(`Conexão "${fonte.value?.nome || 'ERP da empresa'}" → ${DESTINOS.find(d => d.id === destino.value).nome}: ${selecionadas.value.length} tabelas`)
  for (const e of etapas.value) {
    const ini = t
    depois(ini, () => { estado.value[e.id] = 'executando' })
    const passos = 12
    for (let i = 1; i <= passos; i++) depois(ini + i * 140, () => { progresso.value[e.id] = i / passos })
    if (e.id === 'ingest') {
      selecionadas.value.forEach((tb, i) => depois(ini + 300 + i * 420, () => {
        const pess = tb.nome === 'clientes' ? ' · dados pessoais: nome, CPF, e-mail, telefone' : ''
        linha(`[${tb.nome}] ${tb.incremental ? `só o que mudou desde a última vez (${tb.cursor})` : 'leitura completa'}${pess}`)
      }))
      depois(ini + 1600, () => linha(`Leitura concluída: ${fmt(totalLinhas.value)} linhas, LGPD aplicada antes de gravar`))
    }
    if (e.id === 'refine') depois(ini + 900, () => linha(`Organizado por data (${new Date().toLocaleDateString('pt-BR')}) e registrado no catálogo`))
    if (e.id === 'entrega') depois(ini + 900, () => linha(`Entregue em ${DESTINOS.find(d => d.id === destino.value).nome.toLowerCase()}: ${selecionadas.value.length} tabelas atualizadas`))
    t += passos * 140 + 250
    depois(t - 100, () => { estado.value[e.id] = 'ok' })
  }
  depois(t + 200, () => { linha('Execução concluída com sucesso'); rodando.value = false; terminou.value = true })
}
onUnmounted(() => timers.forEach(clearTimeout))

// ------------------------------------------------------------------ 7. resultado
const VENDAS = [['Jul', 312], ['Ago', 348], ['Set', 330], ['Out', 401], ['Nov', 455], ['Dez', 498]]
const maxVenda = Math.max(...VENDAS.map(v => v[1]))

// ------------------------------------------------------------------ navegação
const podeAvancar = computed(() => [
  !!fonte.value, testado.value, selecionadas.value.length > 0, true, true, terminou.value, true,
][passo.value])
function ir(i) {
  if (i <= passo.value || i === passo.value + 1 && podeAvancar.value) passo.value = i
  if (passo.value === 5 && !rodando.value && !terminou.value) depois(400, rodar)
}
function recomecar() { timers.forEach(clearTimeout); passo.value = 0; fonte.value = null; terminou.value = false; testado.value = false }
const dica = computed(() => [
  'Escolha de onde vêm os dados. Na vida real, a lista tem bancos, planilhas, sistemas, APIs e dados públicos.',
  'O acesso fica num cofre cifrado e nunca volta para a tela. Teste a conexão para seguir.',
  'Escolha as tabelas. Com uma coluna de data de alteração, o Hub lê só o que mudou.',
  'O Hub encontrou dados pessoais. Escolha o que fazer com eles e veja o resultado na hora.',
  'Para onde os dados vão e com que frequência.',
  'Tudo roda sozinho no horário escolhido. Aqui você vê cada etapa, como no painel.',
  'Dados prontos para relatório, BI ou IA. E se algo falhar, chega um alerta no celular.',
][passo.value])
</script>

<template>
  <div class="demo cartao">
    <ol class="trilha" aria-label="Etapas da demonstração">
      <li v-for="(p, i) in PASSOS" :key="p">
        <button :class="{ atual: i === passo, feito: i < passo }" :disabled="i > passo && !(i === passo + 1 && podeAvancar)" @click="ir(i)">
          <span class="n">{{ i < passo ? '✓' : i + 1 }}</span><span class="t">{{ p }}</span>
        </button>
      </li>
    </ol>

    <div class="corpo">
      <p class="dica">{{ dica }}</p>

      <!-- 1. FONTE -->
      <div v-if="passo === 0" class="grade-fontes">
        <button v-for="f in FONTES" :key="f.id" class="op" :class="{ sel: fonte?.id === f.id }" @click="fonte = f">
          <span class="ic">{{ f.icone }}</span><strong>{{ f.nome }}</strong><small>{{ f.tipo }}</small>
        </button>
      </div>

      <!-- 2. ACESSO -->
      <div v-else-if="passo === 1" class="acesso">
        <div class="form">
          <label v-for="[r, v] in fonte.campos" :key="r" class="campo"><span>{{ r }}</span><input :value="v" readonly /></label>
          <button class="btn btn-primario" :disabled="testando" @click="testar">{{ testando ? 'Testando a conexão…' : testado ? 'Testar de novo' : 'Testar conexão' }}</button>
        </div>
        <div class="lado">
          <div v-if="testado" class="ok-box">✓ Conectado. Acesso somente leitura confirmado.<br /><small>4 tabelas encontradas.</small></div>
          <div v-else class="cofre"><strong>🔒 Cofre cifrado</strong><p>Senhas e chaves ficam guardadas cifradas e nunca voltam para a tela, nem para quem cadastrou.</p>
            <p>Prefere não digitar? A DED AI manda um <strong>link seguro</strong> e você preenche por lá.</p></div>
        </div>
      </div>

      <!-- 3. TABELAS -->
      <div v-else-if="passo === 2">
        <table class="tabela">
          <thead><tr><th></th><th>Tabela</th><th>Linhas</th><th>Como atualizar</th></tr></thead>
          <tbody>
            <tr v-for="t in TABELAS" :key="t.nome" class="clicavel" @click="t.sel = !t.sel">
              <td><input v-model="t.sel" type="checkbox" @click.stop /></td>
              <td><strong>{{ t.nome }}</strong><small class="muted"> · {{ t.colunas }} colunas</small></td>
              <td>{{ fmt(t.linhas) }}</td>
              <td><span class="selo" :class="t.incremental ? 'ok' : ''">{{ t.incremental ? 'Só o que mudou' : 'Leitura completa' }}</span></td>
            </tr>
          </tbody>
        </table>
        <p class="muted pequeno total">{{ selecionadas.length }} tabelas · {{ fmt(totalLinhas) }} linhas na primeira carga, depois só as novidades.</p>
      </div>

      <!-- 4. LGPD -->
      <div v-else-if="passo === 3" class="lgpd">
        <div class="politicas">
          <button v-for="p in POLITICAS" :key="p.id" class="op pol" :class="{ sel: politica === p.id }" @click="politica = p.id; excecoes = {}">
            <strong>{{ p.nome }}</strong><small>{{ p.desc }}</small>
          </button>
        </div>
        <p class="muted pequeno">Detectado em <strong>clientes</strong>: {{ Object.values(PESSOAIS).join(', ') }}. Ajuste por coluna:
          <template v-for="(rot, col) in PESSOAIS" :key="col">
            <label class="exc">{{ rot }} <select :value="politicaDe(col)" @change="excecoes = { ...excecoes, [col]: $event.target.value }">
              <option v-for="p in POLITICAS" :key="p.id" :value="p.id">{{ p.nome }}</option></select></label>
          </template>
        </p>
        <div class="comparar">
          <div>
            <small class="rot">Na sua empresa</small>
            <table class="tabela mini"><thead><tr><th v-for="c in ['nome','cpf','email','telefone']" :key="c">{{ PESSOAIS[c] }}</th></tr></thead>
              <tbody><tr v-for="r in CLIENTES" :key="r.id"><td v-for="c in ['nome','cpf','email','telefone']" :key="c">{{ r[c] }}</td></tr></tbody></table>
          </div>
          <div>
            <small class="rot">O que chega no destino</small>
            <table class="tabela mini"><thead><tr><th v-for="c in ['nome','cpf','email','telefone'].filter(c => colunasSaida.includes(c))" :key="c">{{ PESSOAIS[c] }}</th><th v-if="!['nome','cpf','email','telefone'].some(c => colunasSaida.includes(c))">—</th></tr></thead>
              <tbody><tr v-for="r in CLIENTES" :key="r.id"><td v-for="c in ['nome','cpf','email','telefone'].filter(c => colunasSaida.includes(c))" :key="c" :class="{ prot: politicaDe(c) !== 'keep' }">{{ aplicar(c, r[c]) }}</td>
                <td v-if="!['nome','cpf','email','telefone'].some(c => colunasSaida.includes(c))" class="muted">colunas removidas</td></tr></tbody></table>
          </div>
        </div>
      </div>

      <!-- 5. DESTINO -->
      <div v-else-if="passo === 4" class="destino">
        <div class="grade-dest">
          <button v-for="d in DESTINOS" :key="d.id" class="op" :class="{ sel: destino === d.id }" @click="destino = d.id"><strong>{{ d.nome }}</strong><small>{{ d.desc }}</small></button>
        </div>
        <div class="agendas">
          <span class="rot">Frequência</span>
          <button v-for="[a] in AGENDAS" :key="a" class="chip" :class="{ sel: agenda === a }" @click="agenda = a">{{ a }}</button>
        </div>
      </div>

      <!-- 6. EXECUÇÃO -->
      <div v-else-if="passo === 5" class="execucao">
        <div class="fluxo">
          <template v-for="(e, i) in etapas" :key="e.id">
            <div class="no" :class="estado[e.id]">
              <div class="linha"><span class="bol" /> <strong>{{ e.nome }}</strong></div>
              <small>{{ e.desc }}</small>
              <div class="barra"><span :style="{ width: (progresso[e.id] || 0) * 100 + '%' }" /></div>
              <small class="st">{{ { pendente: 'Aguardando', executando: 'Rodando…', ok: 'Concluída' }[estado[e.id]] || 'Aguardando' }}</small>
            </div>
            <span v-if="i < etapas.length - 1" class="seta">→</span>
          </template>
        </div>
        <pre class="log" aria-live="polite">{{ log.join('\n') || 'Preparando…' }}</pre>
        <div class="linha">
          <span class="muted pequeno">{{ agenda === 'Só quando eu pedir' ? 'Roda quando você pedir.' : `Próximas execuções: ${agenda.toLowerCase()}, sozinhas.` }}</span>
          <span class="espaco" />
          <button class="btn" :disabled="rodando" @click="rodar">{{ rodando ? 'Rodando…' : 'Rodar de novo' }}</button>
        </div>
      </div>

      <!-- 7. RESULTADO -->
      <div v-else class="resultado">
        <div class="grade-res">
          <div class="cartao cartao-in">
            <small class="rot">Pronto para consultar</small>
            <h4>Faturamento por mês</h4>
            <div class="grafico">
              <div v-for="[m, v] in VENDAS" :key="m" class="col"><span class="valor">{{ v }}k</span><span class="b" :style="{ height: (v / maxVenda) * 100 + '%' }" /><small>{{ m }}</small></div>
            </div>
            <small class="muted">Do ERP para o relatório, sem planilha no meio. Também serve para BI e IA.</small>
          </div>
          <div class="cel">
            <div class="tela">
              <small class="app">DED AI Hub · agora</small>
              <strong>Concluído: {{ fonte?.nome || 'ERP da empresa' }}</strong>
              <span>{{ fmt(totalLinhas) }} linhas atualizadas</span>
            </div>
            <div class="tela alerta-cel">
              <small class="app">DED AI Hub · ontem</small>
              <strong>Falhou: CRM comercial</strong>
              <span>Senha alterada na origem. Atualize o acesso.</span>
            </div>
            <small class="muted">Alertas no celular quando algo falha e quando volta.</small>
          </div>
        </div>
        <div class="fim">
          <div>
            <h4>Isso é o que fazemos todo dia, com os dados da sua empresa.</h4>
            <p class="muted">Você manda o acesso; a DED AI configura, acompanha e resolve. Você acompanha tudo pelo painel.</p>
          </div>
          <div class="linha botoes">
            <button class="btn" @click="recomecar">Ver de novo</button>
            <a :href="props.linkZap('Olá! Vi a demonstração do Hub e quero integrar os dados da minha empresa.')" target="_blank" rel="noopener" class="btn btn-primario" @click="emit('contato', 'demo')">Quero a minha integração</a>
          </div>
        </div>
      </div>

      <div v-if="passo < 6" class="nav">
        <button v-if="passo > 0" class="btn" @click="passo--">Voltar</button>
        <span class="espaco" />
        <button class="btn btn-primario" :disabled="!podeAvancar" @click="ir(passo + 1)">{{ passo === 4 ? 'Rodar a integração' : passo === 5 ? 'Ver os dados prontos' : 'Continuar' }}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.demo { overflow: hidden; box-shadow: 0 20px 60px -30px #2b2770aa; text-align: left; }
.trilha { display: flex; list-style: none; margin: 0; padding: 0; border-bottom: 1px solid var(--linha); background: #fbfbfe; overflow-x: auto; }
.trilha li { flex: 1 0 auto; }
.trilha button { width: 100%; display: flex; align-items: center; gap: 8px; padding: 14px 16px; border: 0; background: none; font: inherit; color: var(--texto-3); cursor: pointer; border-bottom: 3px solid transparent; white-space: nowrap; }
.trilha button:disabled { cursor: default; }
.trilha .n { width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; background: #ececf3; font-size: 12px; font-weight: 600; }
.trilha .atual { color: var(--texto); border-bottom-color: var(--primaria); }
.trilha .atual .n { background: var(--primaria); color: #fff; }
.trilha .feito { color: var(--texto-2); }
.trilha .feito .n { background: var(--ok-claro); color: #117a48; }
.corpo { padding: 22px 26px 24px; min-height: 380px; display: flex; flex-direction: column; }
.dica { color: var(--texto-2); margin: 0 0 18px; }
.op { display: flex; flex-direction: column; gap: 4px; text-align: left; padding: 16px; border: 1px solid var(--linha); border-radius: 12px; background: #fff; font: inherit; cursor: pointer; transition: .15s; }
.op:hover { border-color: #b9b6ff; }
.op.sel { border-color: var(--primaria); box-shadow: 0 0 0 3px var(--primaria-clara); }
.op small { color: var(--texto-3); }
.op .ic { font-size: 26px; }
.grade-fontes { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }
.acesso { display: grid; grid-template-columns: 1.2fr 1fr; gap: 22px; align-items: start; }
.cofre, .ok-box { border-radius: 12px; padding: 16px 18px; }
.cofre { background: #f6f5ff; color: var(--texto-2); }
.cofre p { margin: 8px 0 0; font-size: 14px; }
.ok-box { background: var(--ok-claro); color: #117a48; font-weight: 500; }
.total { margin-top: 10px; }
.politicas { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; margin-bottom: 12px; }
.pol { padding: 12px 14px; }
.exc { display: inline-flex; align-items: center; gap: 6px; margin: 4px 10px 0 0; font-size: 13px; color: var(--texto-2); }
.exc select { height: 30px; width: auto; padding: 0 8px; font-size: 13px; }
.comparar { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 12px; }
.rot { display: block; font-size: 12px; text-transform: uppercase; letter-spacing: .05em; color: var(--texto-3); margin-bottom: 6px; font-weight: 600; }
.mini { font-size: 13px; border: 1px solid var(--linha); border-radius: 8px; overflow: hidden; }
.mini th, .mini td { padding: 8px 10px; }
.mini td { font-family: ui-monospace, monospace; font-size: 12px; word-break: break-all; }
.prot { color: var(--primaria-2); background: #f7f6ff; }
.grade-dest { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
.agendas { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 18px; }
.agendas .rot { margin: 0 6px 0 0; }
.chip { border: 1px solid var(--linha); background: #fff; border-radius: 99px; padding: 7px 14px; font: inherit; font-size: 14px; cursor: pointer; }
.chip.sel { background: var(--primaria); border-color: var(--primaria); color: #fff; }
.fluxo { display: flex; gap: 10px; align-items: stretch; flex-wrap: wrap; }
.no { flex: 1 1 180px; border: 1px solid var(--linha); border-radius: 12px; padding: 12px 14px; display: flex; flex-direction: column; gap: 6px; background: #fff; }
.no small { color: var(--texto-3); }
.no .bol { width: 10px; height: 10px; border-radius: 50%; background: #cfcfda; display: inline-block; }
.no.executando { border-color: var(--primaria); }
.no.executando .bol { background: var(--primaria); animation: pulsa 1s infinite; }
.no.ok { border-color: #9fdcbc; background: #f6fcf9; }
.no.ok .bol { background: var(--ok); }
.no .st { font-weight: 600; color: var(--texto-2); }
.barra { height: 6px; background: #ececf3; border-radius: 99px; overflow: hidden; }
.barra span { display: block; height: 100%; background: var(--primaria); transition: width .14s linear; }
.no.ok .barra span { background: var(--ok); }
.seta { align-self: center; color: var(--texto-3); }
.log { margin: 14px 0; background: #14142b; color: #d6d6f0; padding: 12px 14px; border-radius: 10px; font-size: 12.5px; min-height: 130px; max-height: 190px; overflow: auto; white-space: pre-wrap; }
@keyframes pulsa { 50% { opacity: .35 } }
.grade-res { display: grid; grid-template-columns: 1.4fr 1fr; gap: 16px; }
.grade-res h4 { margin: 2px 0 12px; }
.grafico { display: flex; align-items: flex-end; gap: 10px; height: 150px; margin-bottom: 8px; }
.grafico .col { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; gap: 4px; }
.grafico .b { width: 100%; max-width: 42px; background: linear-gradient(180deg, #7b75ff, var(--primaria)); border-radius: 6px 6px 2px 2px; min-height: 6px; }
.grafico .valor { font-size: 11px; color: var(--texto-3); }
.cel { background: #15152a; border-radius: 22px; padding: 16px; display: flex; flex-direction: column; gap: 10px; }
.cel > small { color: #a9a9c8; text-align: center; }
.tela { background: #ffffffee; border-radius: 14px; padding: 10px 12px; display: flex; flex-direction: column; gap: 2px; font-size: 13px; }
.tela .app { color: var(--texto-3); font-size: 11px; }
.alerta-cel strong { color: var(--erro); }
.fim { display: flex; gap: 16px; align-items: center; justify-content: space-between; margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--linha); flex-wrap: wrap; }
.fim h4 { margin: 0 0 4px; }
.fim p { margin: 0; }
.botoes { gap: 10px; }
.nav { display: flex; gap: 10px; margin-top: auto; padding-top: 20px; }
.pequeno { font-size: 13px; }
.muted { color: var(--texto-3); }
@media (max-width: 760px) {
  .corpo { padding: 18px 16px 20px; }
  .acesso, .comparar, .grade-res { grid-template-columns: 1fr; }
  .trilha .t { display: none; }
  .trilha .atual .t { display: inline; }
  .seta { display: none; }
}
</style>
