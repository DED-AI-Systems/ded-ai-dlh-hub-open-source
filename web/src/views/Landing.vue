<script setup>
import SeletorIdioma from '../components/SeletorIdioma.vue'
import DemoIntegracao from '../components/DemoIntegracao.vue'
import Precos from '../components/Precos.vue'
import CommunitySecao from '../components/CommunitySecao.vue'
import Logo from '../components/Logo.vue'
import ConectorIcone from '../components/ConectorIcone.vue'
import DedAiMarca from '../components/DedAiMarca.vue'
// Página de vendas do hub.dedai.com.br: hero com o produto, fatos, capacidades, conectores, implantação,
// demonstração, open source, preços, dúvidas e rodapé. Números e listas vêm do catálogo real.
import { computed, onMounted, ref } from 'vue'
import { t as $t } from '../i18n.js'
const zap = import.meta.env.VITE_WHATSAPP || '5531983265605'
const linkZap = (t) => `https://wa.me/${zap}?text=${encodeURIComponent(t)}`
const REPO = 'https://github.com/DED-AI-Systems/ded-ai-dlh-hub-open-source'
const DOCKER = 'https://hub.docker.com/u/dedaisystems'
const menuAberto = ref(false)

const FONTES = [
  { t: $t('Bancos de dados'), d: $t('Postgres, MySQL, SQL Server, Oracle e SQLite. Só leitura, sem mexer no seu sistema.') },
  { t: $t('Planilhas e arquivos'), d: $t('CSV, Excel, JSON, Parquet e ZIP, por link, FTP ou nuvem.') },
  { t: $t('Sistemas e ERPs'), d: $t('CRMs, ERPs e ferramentas de venda. Se não tiver na lista, a gente cria.') },
  { t: 'APIs', d: $t('Qualquer API REST com token, usuário e senha ou chave. Paginação e incremental prontos.') },
  { t: $t('Dados públicos do Brasil'), d: $t('Banco Central, Receita Federal, PGFN, ANEEL e portais de dados abertos.') },
]
const PASSOS = [
  { n: '1', t: $t('Você manda o acesso'), d: $t('Endereço, usuário e senha num link seguro. Sem reunião, sem formulário de 10 páginas.') },
  { n: '2', t: $t('A gente liga tudo'), d: $t('Escolhemos as tabelas, o horário e o destino com você. Integração nova sai em dias.') },
  { n: '3', t: $t('Os dados chegam sozinhos'), d: $t('Todo dia, no horário combinado, prontos para relatório, BI ou IA. Você acompanha pelo painel.') },
]
const DIFERENCIAIS = [
  { t: $t('Conector novo em dias'), d: $t('Nossa IA lê a documentação do sistema e escreve a integração. A equipe revisa, testa e publica.') },
  { t: $t('Lakehouse pronto'), d: $t('Dados organizados por data na sua nuvem, no formato que as ferramentas de análise leem direto.') },
  { t: $t('LGPD de verdade'), d: $t('CPF, e-mail, telefone e nome são detectados e pseudonimizados antes de chegar ao destino.') },
  { t: $t('Só o que mudou'), d: $t('Sincronização incremental: lê apenas o novo, sem pesar no seu banco.') },
  { t: $t('Na nossa nuvem ou na sua'), d: $t('Use o serviço pronto ou rode o motor dentro da conta da sua empresa.') },
  { t: $t('Tudo registrado'), d: $t('Histórico de cada execução, quantas linhas, quanto tempo e quem alterou o quê.') },
]
// Dúvidas comuns, por assunto. As respostas descrevem o que o produto faz hoje.
const DUVIDAS = [
  {
    tema: $t('Começando'),
    itens: [
      { p: $t('O que exatamente o DED AI Hub faz?'), r: $t('Ele busca os dados nos sistemas da sua empresa (bancos de dados, planilhas, ERPs, CRMs, APIs e dados públicos), organiza, protege os dados pessoais e entrega tudo pronto para relatório, BI ou IA, no horário que você escolher. Você acompanha cada execução pelo painel e recebe alerta no celular se algo falhar.') },
      { p: $t('Preciso de equipe técnica?'), r: $t('Não. Você informa o acesso num link seguro e a DED AI configura, testa e acompanha. Se a sua empresa tiver time de dados, ele pode usar o painel com autonomia: criar conexões, escolher tabelas, agendar e ver os logs.') },
      { p: $t('Quanto tempo leva para a primeira integração funcionar?'), r: $t('Com um conector que já existe (bancos, arquivos, APIs comuns), costuma ser no mesmo dia em que recebemos o acesso. Sistema que ainda não está na lista leva alguns dias, porque criamos o conector, testamos com você e publicamos.') },
      { p: $t('O sistema que usamos não aparece na lista. E agora?'), r: $t('A gente cria o conector. Nossa IA lê a documentação do sistema e escreve a integração; a equipe revisa, testa com os seus dados e publica. Depois disso ele fica disponível como qualquer outro.') },
      { p: $t('Dá para testar antes de contratar?'), r: $t('Sim. Liberamos um período de teste com a sua primeira integração rodando de verdade, com os seus dados, para você ver o resultado antes de decidir.') },
    ],
  },
  {
    tema: $t('Segurança e LGPD'),
    itens: [
      { p: $t('Como vocês guardam senhas e chaves de acesso?'), r: $t('Num cofre cifrado. Depois de salvas, elas nunca voltam para a tela, nem para quem cadastrou: só o motor de sincronização abre o cofre, na hora de ler os dados. Recomendamos sempre um usuário somente leitura.') },
      { p: $t('A integração pode alterar ou apagar algo no meu sistema?'), r: $t('Não. O Hub só lê. Com um usuário somente leitura no banco ou na API, nem por engano existe como gravar no seu sistema.') },
      { p: $t('Como funciona a proteção de dados pessoais (LGPD)?'), r: $t('Em cada leitura o Hub detecta CPF, CNPJ, e-mail, telefone, nome e outros dados pessoais e aplica a política da conexão antes de gravar qualquer coisa: manter, mascarar (***.456.789-**), pseudonimizar (um código que permite cruzar tabelas sem revelar o dado) ou remover a coluna. O dado pessoal original não chega ao destino.') },
      { p: $t('Os dados de uma empresa podem aparecer para outra?'), r: $t('Não. Cada organização tem os seus dados, pastas e catálogo separados, e o controle de acesso é feito no próprio banco: mesmo um erro na tela não mostraria dados de outra empresa.') },
      { p: $t('Quem da minha empresa pode ver e mexer em quê?'), r: $t('Há papéis: admin (tudo, inclusive pessoas e créditos), tech lead (cria e opera as integrações e convida o time), desenvolvedor (cria e edita integrações), e QA (vê tudo, inclusive logs, e roda testes sem editar). Toda alteração fica registrada com quem fez e quando.') },
    ],
  },
  {
    tema: $t('Dados e destinos'),
    itens: [
      { p: $t('Para onde vão os dados?'), r: $t('Você escolhe: para o lakehouse da DED AI (organizado por data, pronto para consultas SQL e para qualquer BI), para um bucket na nuvem da sua empresa, para um banco relacional seu (PostgreSQL, Supabase, MySQL, MariaDB, SQL Server, Oracle ou SQLite) ou para um não relacional (MongoDB, DynamoDB, Elasticsearch ou OpenSearch). Também dá para usar os dois: fica no lakehouse e é entregue no seu banco.') },
      { p: $t('Com que frequência os dados são atualizados?'), r: $t('No horário que você definir, de uma vez por dia até a cada poucos minutos, conforme o plano. E quando precisar, é só clicar em "Rodar agora" no painel.') },
      { p: $t('Vai pesar no meu banco de dados?'), r: $t('Não. Quando a tabela tem uma coluna de data de alteração ou um código crescente, o Hub lê só o que mudou desde a última vez (sincronização incremental). As leituras são em blocos e podem ser agendadas para fora do horário de pico.') },
      { p: $t('E se uma tabela mudar de estrutura (coluna nova, tipo diferente)?'), r: $t('O Hub acompanha: colunas novas entram sozinhas e o contrato de cada tabela (colunas, tipos, dados pessoais) fica registrado em cada carga. Se algo incompatível aparecer, a execução avisa com a mensagem do problema em vez de gravar dado errado.') },
      { p: $t('Consigo ver o que aconteceu em cada execução?'), r: $t('Sim. Em Processos você vê cada execução etapa por etapa (leitura, organização e entrega), com horário, duração, linhas, o log completo e o erro quando houver. O histórico fica guardado.') },
    ],
  },
  {
    tema: $t('Planos e créditos'),
    itens: [
      { p: $t('Como funciona a cobrança?'), r: $t('Cada plano traz um número de créditos por mês e cada execução de uma integração consome alguns créditos, conforme o tipo de fonte (arquivo, banco, API ou sistema) e se há entrega num destino seu. O painel mostra o saldo, o consumo do mês e o extrato de cada execução.') },
      { p: $t('Pago por execução que falhou?'), r: $t('Não. Execução que falha ou é cancelada devolve os créditos automaticamente, e o estorno aparece no extrato.') },
      { p: $t('O que acontece se os créditos acabarem?'), r: $t('As integrações não são apagadas nem desconfiguradas: só deixam de rodar até a recarga, e o painel avisa antes de começar. É possível comprar créditos avulsos, que não expiram, ou mudar de plano.') },
      { p: $t('Os créditos do mês acumulam?'), r: $t('Os créditos do plano renovam todo dia 1º e não acumulam. Os créditos avulsos que você comprar não expiram.') },
      { p: $t('Quanto custa cada plano?'), r: $t('Community é grátis, na sua máquina. Na nuvem DED AI: Essencial R$ 249 por mês (R$ 212 no anual) com 1.000 créditos e até 10 conexões; Premium R$ 990 por mês (R$ 842 no anual) com 5.000 créditos, até 50 conexões, Construtor com IA e o papel Tech lead; Enterprise a partir de R$ 3.900 por mês, sob contrato, com várias organizações, SLA em contrato e a opção de rodar na sua nuvem.') },
      { p: $t('O Community é grátis mesmo? Qual é a pegadinha?'), r: $t('É grátis, sem limite de tempo e de linhas, com até 10 conexões e 5 usuários por instalação. Ele traz o núcleo completo: painel, todos os conectores, LGPD, agenda, logs e alertas, para uma organização. Para mais conexões, mais pessoas ou várias equipes, o caminho é um plano pago, numa instalação só (veja o termo de uso no GitHub). Você cuida do servidor, e a edição Community não tem suporte da DED AI: dúvidas e problemas ficam com você (documentação e GitHub). Ficam só nos planos pagos o Construtor com IA, várias organizações, o papel Tech lead, o Lakehouse DED AI e o suporte.') },
      { p: $t('Qual é a licença do Community?'), r: $t('Elastic License 2.0 (ELv2), a mesma do Airbyte. Você pode usar, alterar e rodar na sua empresa à vontade. Só não pode vender o Hub como serviço gerenciado para terceiros nem remover ou contornar a chave de licença dos recursos pagos.') },
      { p: $t('Do que preciso para instalar na minha AWS?'), r: $t('Uma máquina Linux com Docker (2 vCPU e 2 GB de memória dão conta, como uma t3.small). Clone o repositório público, rode ./configurar.sh, que gera as senhas e chaves, e docker compose up -d. Banco, login, painel e worker sobem juntos; o painel abre na porta 8080.') },
      { p: $t('Comecei no Community. Dá para mudar de plano depois?'), r: $t('Sim. Para continuar na sua máquina com recursos pagos, a DED AI envia uma chave de licença Premium ou Enterprise: basta colocar no .env e subir de novo. Para ir para a nuvem DED AI, a equipe migra as suas conexões.') },
    ],
  },
  {
    tema: $t('Acompanhamento e suporte'),
    itens: [
      { p: $t('Como fico sabendo se algo deu errado?'), r: $t('Pelo app DED AI Hub no celular: chega um alerta quando uma integração falha e outro quando ela volta a funcionar, com o motivo. No painel, cada falha mostra a etapa e a mensagem do erro.') },
      { p: $t('Quem resolve quando uma integração falha?'), r: $t('A DED AI acompanha todas as execuções. Quando o problema é do lado da fonte (senha trocada, servidor fora do ar), avisamos você com o que precisa ser feito; o que é do nosso lado, a gente corrige.') },
      { p: $t('Posso rodar o Hub dentro da nuvem da minha empresa?'), r: $t('Sim. Para quem precisa que os dados nunca saiam da própria conta de nuvem, o motor de sincronização pode rodar lá, com o mesmo painel e o mesmo acompanhamento.') },
      { p: $t('Como falo com a DED AI?'), r: $t('Pelo WhatsApp, no botão desta página. Você fala direto com quem configura as suas integrações.') },
    ],
  },
]
const temaAtivo = ref($t('Começando'))
const buscaDuvida = ref('')
const normalizar = (t) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
const duvidasVisiveis = computed(() => {
  const q = normalizar(buscaDuvida.value.trim())
  if (!q) return DUVIDAS.find((g) => g.tema === temaAtivo.value)?.itens || []
  return DUVIDAS.flatMap((g) => g.itens.filter((i) => normalizar(i.p + ' ' + i.r).includes(q)))
})
// Dados estruturados (FAQPage): o Google pode mostrar as respostas direto na busca.
const faqJsonLd = JSON.stringify({
  '@context': 'https://schema.org',
  '@type': 'FAQPage',
  mainEntity: DUVIDAS.flatMap((g) => g.itens).map((i) => ({
    '@type': 'Question', name: i.p, acceptedAnswer: { '@type': 'Answer', text: i.r },
  })),
})

onMounted(() => {
  const ld = document.createElement('script'); ld.type = 'application/ld+json'; ld.id = 'faq-jsonld'; ld.textContent = faqJsonLd
  if (!document.getElementById('faq-jsonld')) document.head.appendChild(ld)
  // Medição opcional: só carrega se configurada no ambiente.
  const ga = import.meta.env.VITE_GA4_ID
  if (ga) {
    const s = document.createElement('script'); s.async = true; s.src = `https://www.googletagmanager.com/gtag/js?id=${ga}`
    document.head.appendChild(s)
    window.dataLayer = window.dataLayer || []
    window.gtag = function () { window.dataLayer.push(arguments) }
    window.gtag('js', new Date()); window.gtag('config', ga)
  }
})
function contato(origem) { window.gtag?.('event', 'contato', { origem }) }

// Fatos do produto (sem números inventados): saem do catálogo e dos planos.
const FATOS = [
  { n: '14', t: $t('conectores prontos'), d: $t('bancos, arquivos, APIs, sistemas e dados públicos') },
  { n: '10', t: $t('destinos'), d: $t('lakehouse, bancos relacionais e não relacionais') },
  { n: '100%', t: $t('das leituras com LGPD'), d: $t('dado pessoal tratado antes de gravar') },
  { n: '3', t: $t('formas de implantar'), d: $t('nossa nuvem, a sua ou o Community') },
]
const CAPACIDADES = [
  { k: 'rep', t: $t('Replicação de dados'), d: $t('Leitura incremental, agenda de 5 minutos a uma vez por dia, frescor de cada tabela e histórico de cada execução.'),
    itens: [$t('Só o que mudou desde a última vez'), $t('Colunas novas entram sozinhas'), $t('Alerta no celular quando falha')] },
  { k: 'lgpd', t: $t('LGPD de fábrica'), d: $t('Em toda leitura o Hub detecta CPF, CNPJ, e-mail, telefone e nome e aplica a regra da conexão antes de gravar.'),
    itens: [$t('Pseudonimizar, mascarar ou remover'), $t('Credenciais num cofre cifrado'), $t('Auditoria de quem mudou o quê')] },
  { k: 'ia', t: $t('Construtor com IA'), d: $t('Sistema fora do catálogo? A IA lê a documentação da API e escreve o conector; a equipe testa e publica.'),
    itens: [$t('Conector novo em dias, não meses'), $t('Teste com credencial real'), $t('Fica disponível para a sua equipe')] },
]
// Catálogo real (backend/src/hub/connectors): fontes por grupo e destinos
const GRUPOS = [
  { t: $t('Bancos de dados'), cat: 'banco', itens: ['PostgreSQL', 'MySQL / MariaDB', 'SQL Server', 'Oracle', 'SQLite'] },
  { t: $t('Sistemas e ERPs'), cat: 'saas', itens: ['HubSpot', 'Omie (ERP)', 'Pipedrive'] },
  { t: $t('Arquivos e APIs'), cat: 'arquivo', itens: ['CSV', 'Excel', 'JSON', 'Parquet', 'ZIP', $t('API REST')] },
  { t: $t('Dados públicos do Brasil'), cat: 'publico', itens: ['Banco Central (SGS)', 'PGFN', 'ANEEL', $t('Portais CKAN')] },
  { t: $t('Destinos'), cat: 'destino', itens: [$t('Lakehouse DED AI'), $t('Lakehouse S3 (Parquet)'), 'PostgreSQL', 'MySQL / MariaDB', 'SQL Server', 'Oracle', 'SQLite', 'MongoDB', 'Amazon DynamoDB', 'Elasticsearch / OpenSearch'] },
]
const IMPLANTACAO = [
  { t: $t('Nuvem DED AI'), selo: $t('Mais rápido'), d: $t('Totalmente gerenciado: a DED AI cuida de servidor, atualização, monitoramento e suporte. Comece com 14 dias grátis.'),
    itens: [$t('Lakehouse DED AI incluído'), $t('Suporte com prazo'), $t('Sem servidor para cuidar')], cta: $t('Começar teste grátis'), para: '/app/criar-conta' },
  { t: $t('Na sua nuvem'), selo: $t('Premium e Enterprise'), d: $t('O Hub inteiro roda na conta AWS da sua empresa, com chave de licença. Dados e credenciais nunca saem do seu ambiente.'),
    itens: [$t('Banco PostgreSQL seu ou o que vem junto'), $t('Mesmo painel e mesmos conectores'), $t('Suporte da DED AI e SLA em contrato')], cta: $t('Falar com vendas'), msg: $t('Olá! Quero rodar o Hub na nuvem da minha empresa.') },
  { t: 'Community', selo: $t('Código aberto'), d: $t('O núcleo do Hub, grátis, no seu servidor, com um docker compose. Ideal para uma equipe começar e avaliar.'),
    itens: [$t('Até 10 conexões e 5 usuários'), $t('Licença Elastic 2.0'), $t('Sem suporte da DED AI')], cta: $t('Ver no GitHub'), href: REPO },
]
</script>

<template>
  <div class="lp">
    <a href="#conectores" class="anuncio">
      <span class="anuncio-selo">{{ $t('Novo') }}</span>
      {{ $t('10 destinos: PostgreSQL, MySQL, SQL Server, Oracle, MongoDB, DynamoDB e Elasticsearch') }} <b>→</b>
    </a>

    <header class="topo">
      <div class="conteiner linha">
        <a href="/" class="marca" :aria-label="$t('DED AI Hub, página inicial')"><Logo tema="escuro" :altura="30" /></a>
        <nav :class="{ aberto: menuAberto }" @click="menuAberto = false">
          <a href="#produto">{{ $t('Produto') }}</a>
          <a href="#conectores">{{ $t('Conectores') }}</a>
          <a href="#implantacao">{{ $t('Implantação') }}</a>
          <a href="#community">{{ $t('Open source') }}</a>
          <a href="#precos">{{ $t('Preços') }}</a>
          <a href="#perguntas">{{ $t('Dúvidas') }}</a>
          <span class="nav-acoes">
            <SeletorIdioma escuro />
            <router-link to="/app/entrar" class="entrar">{{ $t('Entrar') }}</router-link>
            <a :href="linkZap($t('Olá! Quero falar com vendas sobre o Hub.'))" target="_blank" rel="noopener" class="btn btn-contorno" @click="contato('topo-vendas')">{{ $t('Falar com vendas') }}</a>
            <router-link to="/app/criar-conta" class="btn btn-primario" @click="contato('topo-teste')">{{ $t('Começar grátis') }}</router-link>
          </span>
        </nav>
        <button class="hamb" :aria-label="$t('Menu')" @click="menuAberto = !menuAberto">☰</button>
      </div>
    </header>

    <!-- Hero -->
    <section class="hero">
      <div class="grade-fundo" aria-hidden="true" />
      <div class="conteiner hero-conteudo">
        <span class="etiqueta">{{ $t('Integração de dados sem burocracia') }}</span>
        <h1>{{ $t('Os dados de todos os seus sistemas,') }}<br />{{ $t('num lugar só.') }} <em>{{ $t('Todo dia.') }}</em></h1>
        <p class="lead">{{ $t('Você passa o link, o usuário e a senha. A DED AI conecta bancos, planilhas, ERPs, APIs e dados públicos e entrega tudo organizado para relatório, BI e IA, com LGPD cuidada desde o primeiro dia.') }}</p>
        <div class="ctas">
          <router-link to="/app/criar-conta" class="btn btn-primario grande" @click="contato('hero')">{{ $t('Começar teste grátis') }}</router-link>
          <a :href="linkZap($t('Olá! Quero falar com vendas sobre o Hub.'))" target="_blank" rel="noopener" class="btn btn-claro grande" @click="contato('hero-vendas')">{{ $t('Falar com vendas') }}</a>
          <a :href="REPO" target="_blank" rel="noopener" class="github" @click="contato('hero-github')">
            <svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z" /></svg>
            {{ $t('Código aberto no GitHub') }}
          </a>
        </div>

        <!-- Produto: janela do painel -->
        <div class="janela" role="img" :aria-label="$t('Painel do Hub com conexões sincronizando')">
          <div class="janela-barra"><i /><i /><i /><span>hub.dedai.com.br/app/painel</span></div>
          <div class="janela-corpo">
            <aside class="janela-menu">
              <Logo tema="escuro" :altura="20" />
              <span class="ativo">{{ $t('Painel') }}</span><span>{{ $t('Conexões') }}</span><span>{{ $t('Processos') }}</span><span>{{ $t('Fontes') }}</span><span>{{ $t('Destinos') }}</span>
            </aside>
            <div class="janela-conteudo">
              <div class="mini-kpis">
                <div><small>{{ $t('Conexões ativas') }}</small><b>12</b></div>
                <div><small>{{ $t('Execuções hoje') }}</small><b>48</b></div>
                <div><small>{{ $t('Sucesso em 7 dias') }}</small><b class="t-ok">99%</b></div>
                <div><small>{{ $t('Frescor') }}</small><b>{{ $t('há 1 h') }}</b></div>
              </div>
              <div class="mock">
                <div class="mock-linha cab"><span>{{ $t('Conexão') }}</span><span>{{ $t('Frequência') }}</span><span>{{ $t('Última') }}</span></div>
                <div class="mock-linha"><span><i class="q b" />{{ $t('ERP → Lakehouse') }}</span><span>{{ $t('Todo dia às 6h') }}</span><span class="selo ok">{{ $t('Sucesso · 182.430 linhas') }}</span></div>
                <div class="mock-linha"><span><i class="q s" />{{ $t('CRM → Lakehouse') }}</span><span>{{ $t('A cada hora') }}</span><span class="selo ok">{{ $t('Sucesso · 3.112 linhas') }}</span></div>
                <div class="mock-linha"><span><i class="q p" />{{ $t('Planilha de metas → Postgres') }}</span><span>{{ $t('Dias úteis às 7h') }}</span><span class="selo info"><i class="pulso" />{{ $t('Sincronizando') }}</span></div>
                <div class="mock-linha"><span><i class="q g" />{{ $t('Dados públicos → Lakehouse') }}</span><span>{{ $t('Toda segunda') }}</span><span class="selo ok">{{ $t('Sucesso · 336.175 linhas') }}</span></div>
              </div>
            </div>
          </div>
          <p class="ilustracao">{{ $t('Ilustração do painel com dados fictícios.') }}</p>
        </div>
      </div>
    </section>

    <!-- Fatos -->
    <section class="fatos">
      <div class="conteiner fatos-grade">
        <div v-for="f in FATOS" :key="f.t" class="fato"><strong>{{ f.n }}</strong><span>{{ f.t }}</span><small>{{ f.d }}</small></div>
      </div>
    </section>

    <!-- Capacidades -->
    <section id="produto" class="bloco">
      <div class="conteiner">
        <span class="sobretitulo">{{ $t('Produto') }}</span>
        <h2>{{ $t('Tudo o que uma integração de dados precisa, sem montar nada') }}</h2>
        <p class="sub">{{ $t('Conectar, proteger, acompanhar e entregar: o Hub faz as quatro coisas, para a equipe de dados ou para quem nunca escreveu uma linha de código.') }}</p>
        <div class="caps">
          <article v-for="c in CAPACIDADES" :key="c.k" class="cap" :class="'cap-' + c.k">
            <div class="cap-ilustra" aria-hidden="true">
              <template v-if="c.k === 'rep'">
                <div class="fluxo"><span>ERP</span><i /><span>Hub</span><i /><span>BI</span></div>
                <div class="barras"><b style="height:40%" /><b style="height:65%" /><b style="height:52%" /><b style="height:80%" /><b style="height:72%" /><b style="height:95%" /></div>
              </template>
              <template v-else-if="c.k === 'lgpd'">
                <code><s>123.456.789-09</s> → <b>a91f…c2</b></code>
                <code><s>ana@empresa.com</s> → <b>an***@empresa.com</b></code>
                <code><s>(31) 99876-5432</s> → <b>{{ $t('removido') }}</b></code>
              </template>
              <template v-else>
                <code class="yaml">streams:<br />&nbsp;&nbsp;- name: pedidos<br />&nbsp;&nbsp;&nbsp;&nbsp;cursor: updated_at<br />&nbsp;&nbsp;&nbsp;&nbsp;paginate: page</code>
              </template>
            </div>
            <h3>{{ c.t }}</h3>
            <p>{{ c.d }}</p>
            <ul><li v-for="i in c.itens" :key="i">{{ i }}</li></ul>
          </article>
        </div>
      </div>
    </section>

    <!-- Como funciona -->
    <section id="como" class="bloco cinza">
      <div class="conteiner">
        <span class="sobretitulo">{{ $t('Como funciona') }}</span>
        <h2>{{ $t('Simples assim') }}</h2>
        <div class="tres">
          <div v-for="p in PASSOS" :key="p.n" class="passo"><span class="num">{{ p.n }}</span><h3>{{ p.t }}</h3><p>{{ p.d }}</p></div>
        </div>
      </div>
    </section>

    <!-- Conectores -->
    <section id="conectores" class="bloco">
      <div class="conteiner">
        <span class="sobretitulo">{{ $t('Conectores') }}</span>
        <h2>{{ $t('O Hub se encaixa no que a sua empresa já usa') }}</h2>
        <p class="sub">{{ $t('Fontes prontas, qualquer API REST e 10 destinos. Não achou o seu sistema? O Construtor com IA cria o conector em dias.') }}</p>
        <div class="grupos">
          <div v-for="g in GRUPOS" :key="g.t" class="grupo" :class="{ largo: g.cat === 'destino' }">
            <h3>{{ g.t }}</h3>
            <div class="chips">
              <span v-for="i in g.itens" :key="i" class="chip"><ConectorIcone :titulo="i" :categoria="g.cat" :tamanho="22" />{{ i }}</span>
            </div>
          </div>
        </div>
        <p class="nao-achou">{{ $t('Usa outro sistema?') }} <a :href="linkZap($t('Olá! Quero integrar um sistema que não está na lista do Hub.'))" target="_blank" rel="noopener" @click="contato('conectores')">{{ $t('A gente cria o conector →') }}</a></p>
      </div>
    </section>

    <!-- Implantação -->
    <section id="implantacao" class="bloco escuro">
      <div class="conteiner">
        <span class="sobretitulo claro">{{ $t('Implantação') }}</span>
        <h2>{{ $t('Na nossa nuvem ou na sua. Você escolhe onde os dados ficam.') }}</h2>
        <p class="sub claro">{{ $t('O mesmo Hub em três formatos. Dá para começar num e mudar para outro sem refazer as integrações.') }}</p>
        <div class="impl">
          <article v-for="i in IMPLANTACAO" :key="i.t" class="impl-card">
            <span class="impl-selo">{{ i.selo }}</span>
            <h3>{{ i.t }}</h3>
            <p>{{ i.d }}</p>
            <ul><li v-for="x in i.itens" :key="x">{{ x }}</li></ul>
            <router-link v-if="i.para" :to="i.para" class="btn btn-primario" @click="contato('impl-' + i.t)">{{ i.cta }}</router-link>
            <a v-else :href="i.href || linkZap(i.msg)" target="_blank" rel="noopener" class="btn" :class="i.href ? 'btn-claro' : 'btn-primario'" @click="contato('impl-' + i.t)">{{ i.cta }}</a>
          </article>
        </div>
        <div class="fronteira">
          <div class="fronteira-texto">
            <h3>{{ $t('Seus dados, sua fronteira') }}</h3>
            <p>{{ $t('Na instalação própria, tudo roda na conta da sua empresa: a leitura das fontes, a proteção LGPD, o banco do Hub e a entrega. A DED AI não vê dados nem credenciais.') }}</p>
          </div>
          <div class="fronteira-diagrama" aria-hidden="true">
            <div class="caixa-empresa">
              <small>{{ $t('Conta da sua empresa') }}</small>
              <div class="trilha"><span>{{ $t('Fontes') }}</span><i /><span class="hub-no"><Logo tema="escuro" :altura="18" :nome="false" /> Hub</span><i /><span>{{ $t('Destino') }}</span></div>
              <div class="trilha-baixo"><span>🔒 {{ $t('Cofre de credenciais') }}</span><span>{{ $t('Banco do Hub') }}</span></div>
            </div>
            <div class="caixa-ded"><small>DED AI</small><span>{{ $t('Licença e suporte') }}</span><em>{{ $t('sem acesso aos dados') }}</em></div>
          </div>
        </div>
      </div>
    </section>

    <!-- Demonstração -->
    <section id="demo" class="bloco demo-bloco">
      <div class="conteiner">
        <span class="sobretitulo">{{ $t('Demonstração') }}</span>
        <h2>{{ $t('Veja uma integração do começo ao fim') }}</h2>
        <p class="sub">{{ $t('Uma simulação com dados fictícios, igual ao que acontece com os dados da sua empresa: escolha a fonte, as tabelas, a proteção de dados pessoais e o destino, e rode.') }}</p>
        <DemoIntegracao :link-zap="linkZap" @contato="contato" />
      </div>
    </section>

    <!-- Diferenciais -->
    <section id="diferenciais" class="bloco cinza">
      <div class="conteiner">
        <span class="sobretitulo">{{ $t('Diferenciais') }}</span>
        <h2>{{ $t('Feito para empresas brasileiras') }}</h2>
        <div class="seis">
          <div v-for="d in DIFERENCIAIS" :key="d.t" class="dif"><h3>{{ d.t }}</h3><p>{{ d.d }}</p></div>
        </div>
      </div>
    </section>

    <CommunitySecao @contato="contato" />

    <section id="precos" class="bloco cinza">
      <div class="conteiner">
        <span class="sobretitulo">{{ $t('Preços') }}</span>
        <h2>{{ $t('Planos para cada tamanho de operação') }}</h2>
        <p class="sub">{{ $t('Comece grátis no seu servidor ou deixe tudo com a DED AI. Mesmo painel, mesmos conectores, sem surpresa na fatura.') }}</p>
        <Precos :link-zap="linkZap" @contato="contato" />
      </div>
    </section>

    <section id="perguntas" class="bloco">
      <div class="conteiner estreito">
        <span class="sobretitulo">{{ $t('Dúvidas') }}</span>
        <h2>{{ $t('Dúvidas comuns') }}</h2>
        <p class="sub-duvidas">{{ $t('Tudo o que costumam perguntar antes de começar. Não achou?') }} <a :href="linkZap($t('Olá! Tenho uma dúvida sobre o DED AI Hub.'))" target="_blank" rel="noopener" @click="contato('duvidas')">{{ $t('Pergunte direto para a equipe') }}</a>.</p>
        <input v-model="buscaDuvida" class="busca-duvida" type="search" :placeholder="$t('Buscar: LGPD, créditos, incremental, Postgres…')" :aria-label="$t('Buscar nas dúvidas')" />
        <div v-if="!buscaDuvida.trim()" class="temas" role="tablist">
          <button v-for="g in DUVIDAS" :key="g.tema" role="tab" :aria-selected="temaAtivo === g.tema"
                  :class="{ ativo: temaAtivo === g.tema }" @click="temaAtivo = g.tema">{{ g.tema }} <small>{{ g.itens.length }}</small></button>
        </div>
        <details v-for="q in duvidasVisiveis" :key="q.p" class="pergunta"><summary>{{ q.p }}</summary><p>{{ q.r }}</p></details>
        <p v-if="!duvidasVisiveis.length" class="nada-duvida">{{ $t('Nada encontrado para “{p0}”.', { p0: (buscaDuvida) }) }} <a :href="linkZap($t('Olá! Tenho uma dúvida: ') + buscaDuvida)" target="_blank" rel="noopener">{{ $t('Pergunte para a equipe') }}</a>.</p>
      </div>
    </section>

    <section id="contato" class="cta">
      <div class="conteiner cta-caixa">
        <div>
          <h2>{{ $t('Qual sistema você quer integrar primeiro?') }}</h2>
          <p>{{ $t('Conte para a gente. A primeira integração funcionando sai rápido.') }}</p>
        </div>
        <div class="cta-botoes">
          <router-link to="/app/criar-conta" class="btn grande branco" @click="contato('rodape')">{{ $t('Começar teste grátis') }}</router-link>
          <a :href="linkZap($t('Olá! Quero falar com vendas sobre o Hub.'))" target="_blank" rel="noopener" class="btn grande btn-contorno-claro" @click="contato('rodape-vendas')">{{ $t('Falar com vendas') }}</a>
        </div>
      </div>
    </section>

    <footer class="rodape">
      <div class="conteiner rodape-grade">
        <div class="rodape-marca">
          <Logo tema="escuro" :altura="30" />
          <p>{{ $t('Integração de dados sem burocracia') }}.</p>
          <SeletorIdioma escuro />
        </div>
        <div><h4>{{ $t('Produto') }}</h4>
          <a href="#produto">{{ $t('Como funciona') }}</a><a href="#conectores">{{ $t('Conectores') }}</a><a href="#implantacao">{{ $t('Implantação') }}</a><a href="#demo">{{ $t('Demonstração') }}</a><a href="#precos">{{ $t('Preços') }}</a></div>
        <div><h4>{{ $t('Open source') }}</h4>
          <a :href="REPO" target="_blank" rel="noopener">GitHub</a><a :href="DOCKER" target="_blank" rel="noopener">Docker Hub</a>
          <a :href="REPO + '/blob/main/TERMOS-DE-USO.md'" target="_blank" rel="noopener">{{ $t('Termo de uso') }}</a>
          <a href="https://www.elastic.co/licensing/elastic-license" target="_blank" rel="noopener">{{ $t('Licença Elastic 2.0') }}</a></div>
        <div><h4>{{ $t('Empresa') }}</h4>
          <a href="https://dedai.com.br" target="_blank" rel="noopener">DED AI Systems</a>
          <a :href="linkZap($t('Olá! Tenho uma dúvida sobre o DED AI Hub.'))" target="_blank" rel="noopener">{{ $t('Contato') }}</a>
          <router-link to="/app/entrar">{{ $t('Área do cliente') }}</router-link></div>
        <div><h4>{{ $t('Legal') }}</h4>
          <router-link to="/termos">{{ $t('Termos de uso') }}</router-link>
          <router-link to="/privacidade">{{ $t('Política de privacidade') }}</router-link>
          <router-link to="/dpa">{{ $t('Acordo de tratamento de dados') }}</router-link></div>
      </div>
      <div class="conteiner rodape-base">
        <a href="https://dedai.com.br" target="_blank" rel="noopener" class="empresa"><DedAiMarca tema="escuro" :altura="16" /><span>{{ $t('Hub é um produto da DED AI Systems') }}</span></a>
        <span>{{ $t('© {p0} DED AI Systems. Todos os direitos reservados.', { p0: (new Date().getFullYear()) }) }}</span>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.lp { background: #fff; --noite: #0c0b1d; --noite-2: #15142e; --borda-noite: rgba(255, 255, 255, .1); }
.conteiner { width: min(1180px, 100% - 40px); margin: 0 auto; }
.estreito { width: min(780px, 100% - 40px); }

/* anúncio e topo */
.anuncio { display: block; text-align: center; padding: 9px 16px; background: #1b1840; color: #d9d7ff; font-size: 13.5px; }
.anuncio:hover { color: #fff; }
.anuncio b { color: #a9a5ff; margin-left: 4px; }
.anuncio-selo { display: inline-block; margin-right: 8px; padding: 1px 8px; border-radius: 99px; background: var(--primaria); color: #fff; font-size: 11.5px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; }
.topo { position: sticky; top: 0; z-index: 10; background: rgba(12, 11, 29, .97); backdrop-filter: blur(12px); border-bottom: 1px solid var(--borda-noite); }
.topo .linha { height: 66px; gap: 28px; }
.marca { display: flex; align-items: center; }
.topo nav { display: flex; flex: 1; gap: 24px; align-items: center; }
.topo nav > a { color: #c9c8e6; font-weight: 500; font-size: 14.5px; }
.topo nav > a:hover { color: #fff; }
.nav-acoes { margin-left: auto; display: flex; align-items: center; gap: 14px; }
.entrar { color: #fff; font-weight: 500; font-size: 14.5px; }
.btn-contorno { background: transparent; border: 1px solid rgba(255, 255, 255, .28); color: #fff; }
.btn-contorno:hover { border-color: #fff; }
.hamb { display: none; border: 0; background: none; font-size: 22px; color: #fff; margin-left: auto; }

/* hero */
.hero { position: relative; overflow: hidden; background: radial-gradient(1000px 520px at 75% -10%, rgba(91, 85, 240, .45), transparent 60%), radial-gradient(700px 400px at 0% 30%, rgba(224, 169, 46, .12), transparent 60%), var(--noite); color: #fff; padding: 84px 0 0; }
.grade-fundo { position: absolute; inset: 0; background-image: linear-gradient(rgba(255, 255, 255, .04) 1px, transparent 1px), linear-gradient(90deg, rgba(255, 255, 255, .04) 1px, transparent 1px); background-size: 48px 48px; mask-image: radial-gradient(ellipse at 50% 0%, #000 30%, transparent 75%); }
.hero-conteudo { position: relative; text-align: center; }
.etiqueta { display: inline-block; padding: 5px 14px; border-radius: 99px; background: rgba(91, 85, 240, .18); border: 1px solid rgba(169, 165, 255, .35); color: #cfccff; font-weight: 500; font-size: 13.5px; }
.hero h1 { font-size: clamp(34px, 5.2vw, 60px); line-height: 1.06; margin: 22px auto 20px; letter-spacing: -.03em; max-width: 1080px; color: #fff; text-wrap: balance; }
.hero h1 em { font-style: normal; background: linear-gradient(90deg, #a9a5ff, #e8b84a); -webkit-background-clip: text; background-clip: text; color: transparent; }
.lead { font-size: 19px; color: #bdbbe0; max-width: 720px; margin: 0 auto; }
.ctas { display: flex; gap: 12px; flex-wrap: wrap; justify-content: center; align-items: center; margin: 32px 0 56px; }
.grande { height: 50px; padding: 0 24px; font-size: 16px; }
.btn-claro { background: rgba(255, 255, 255, .08); border: 1px solid rgba(255, 255, 255, .22); color: #fff; }
.btn-claro:hover { background: rgba(255, 255, 255, .14); }
.github { display: inline-flex; align-items: center; gap: 8px; color: #cfccff; font-weight: 500; padding: 0 6px; }
.github:hover { color: #fff; }

.janela { position: relative; max-width: 1040px; margin: 0 auto; border-radius: 14px 14px 0 0; border: 1px solid var(--borda-noite); border-bottom: 0; background: #f6f6f9; box-shadow: 0 -10px 80px rgba(91, 85, 240, .35); overflow: hidden; text-align: left; }
.janela-barra { display: flex; align-items: center; gap: 7px; padding: 10px 14px; background: #1c1b36; }
.janela-barra i { width: 10px; height: 10px; border-radius: 50%; background: #3a3960; }
.janela-barra span { margin-left: 12px; font-size: 12px; color: #8d8bb8; font-family: 'IBM Plex Mono', monospace; }
.janela-corpo { display: grid; grid-template-columns: 170px 1fr; min-height: 300px; }
.janela-menu { background: var(--menu); padding: 16px 12px; display: flex; flex-direction: column; gap: 4px; }
.janela-menu :deep(.logo) { margin-bottom: 14px; }
.janela-menu span { color: #a8a7c8; font-size: 13px; padding: 7px 10px; border-radius: 6px; }
.janela-menu span.ativo { background: var(--menu-2); color: #fff; box-shadow: inset 3px 0 0 var(--primaria); }
.janela-conteudo { padding: 18px; color: var(--texto); }
.mini-kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 14px; }
.mini-kpis div { background: #fff; border: 1px solid var(--linha); border-radius: 8px; padding: 10px 12px; display: flex; flex-direction: column; gap: 2px; }
.mini-kpis small { color: var(--texto-2); font-size: 11.5px; }
.mini-kpis b { font-size: 20px; letter-spacing: -.02em; }
.t-ok { color: var(--ok); }
.mock { background: #fff; border: 1px solid var(--linha); border-radius: 8px; }
.mock-linha { display: grid; grid-template-columns: 2fr 1.2fr 1.4fr; gap: 12px; padding: 11px 16px; border-bottom: 1px solid var(--linha); align-items: center; font-size: 13.5px; }
.mock-linha:last-child { border: 0; }
.mock-linha.cab { font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--texto-3); font-weight: 600; }
.mock-linha .selo { justify-self: start; display: inline-flex; align-items: center; gap: 6px; }
.mock-linha span:first-child { display: flex; align-items: center; gap: 10px; font-weight: 500; }
.q { width: 20px; height: 20px; border-radius: 6px; display: inline-block; flex: none; }
.q.b { background: #2f6fed; } .q.s { background: #e2662b; } .q.p { background: #0f9d8a; } .q.g { background: #178a3e; }
.pulso { width: 7px; height: 7px; border-radius: 50%; background: var(--primaria); animation: pulso 1.4s infinite; }
@keyframes pulso { 0%, 100% { opacity: 1; } 50% { opacity: .25; } }
.ilustracao { position: absolute; right: 16px; bottom: 6px; margin: 0; font-size: 11px; color: var(--texto-3); }

/* fatos */
.fatos { background: var(--noite-2); color: #fff; border-top: 1px solid var(--borda-noite); }
.fatos-grade { display: grid; grid-template-columns: repeat(4, 1fr); }
.fato { padding: 30px 24px; border-left: 1px solid var(--borda-noite); display: flex; flex-direction: column; gap: 2px; }
.fato:first-child { border-left: 0; }
.fato strong { font-size: 38px; letter-spacing: -.03em; line-height: 1.1; background: linear-gradient(90deg, #fff, #c9c6ff); -webkit-background-clip: text; background-clip: text; color: transparent; }
.fato span { font-weight: 600; color: #e6e5ff; }
.fato small { color: #9896c2; font-size: 13px; }

/* blocos */
.bloco { padding: 96px 0; }
.sobretitulo { display: inline-block; font-size: 13px; font-weight: 600; letter-spacing: .1em; text-transform: uppercase; color: var(--primaria); margin-bottom: 10px; }
.sobretitulo.claro { color: #a9a5ff; }
.bloco h2 { font-size: clamp(28px, 3.6vw, 42px); line-height: 1.12; margin-bottom: 14px; letter-spacing: -.025em; max-width: 860px; text-wrap: balance; }
.sub { color: var(--texto-2); margin-bottom: 36px; font-size: 18px; max-width: 760px; }
.sub.claro { color: #b7b5dd; }
.cinza { background: var(--fundo); }

.caps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; }
.cap { border: 1px solid var(--linha); border-radius: 14px; padding: 22px; background: #fff; transition: box-shadow .2s, transform .2s; }
.cap:hover { box-shadow: 0 16px 40px rgba(40, 36, 120, .1); transform: translateY(-2px); }
.cap h3 { font-size: 20px; margin: 18px 0 8px; }
.cap p { color: var(--texto-2); }
.cap ul { margin: 14px 0 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 6px; }
.cap li { padding-left: 22px; position: relative; font-size: 14.5px; }
.cap li::before { content: '✓'; position: absolute; left: 0; color: var(--primaria); font-weight: 700; }
.cap-ilustra { height: 150px; border-radius: 10px; background: linear-gradient(160deg, #f4f3ff, #fff); border: 1px solid #eceafe; padding: 16px; display: flex; flex-direction: column; justify-content: center; gap: 8px; overflow: hidden; }
.fluxo { display: flex; align-items: center; gap: 8px; }
.fluxo span { padding: 5px 10px; border-radius: 6px; background: #fff; border: 1px solid var(--linha); font-size: 12.5px; font-weight: 600; }
.fluxo i { flex: 1; height: 2px; background: repeating-linear-gradient(90deg, var(--primaria) 0 6px, transparent 6px 10px); background-size: 20px 2px; animation: corre 1s linear infinite; }
@keyframes corre { to { background-position: 20px 0; } }
.barras { display: flex; align-items: flex-end; gap: 6px; height: 60px; }
.barras b { flex: 1; background: linear-gradient(180deg, #8c87ff, var(--primaria)); border-radius: 4px 4px 0 0; }
.cap-ilustra code { font-family: 'IBM Plex Mono', monospace; font-size: 12px; background: #fff; border: 1px solid var(--linha); border-radius: 6px; padding: 6px 8px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cap-ilustra code s { color: var(--texto-3); }
.cap-ilustra code b { color: var(--primaria-2); }
.cap-ilustra .yaml { white-space: normal; line-height: 1.6; color: #3b3a63; }

.tres { display: grid; grid-template-columns: repeat(3, 1fr); gap: 28px; margin-top: 30px; }
.num { width: 40px; height: 40px; border-radius: 50%; background: var(--primaria); color: #fff; display: grid; place-items: center; font-weight: 600; margin-bottom: 14px; }
.passo h3, .dif h3 { font-size: 18px; margin-bottom: 8px; }
.passo p { color: var(--texto-2); }

.grupos { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; }
.grupo { border: 1px solid var(--linha); border-radius: 14px; padding: 18px; }
.grupo.largo { grid-column: 1 / -1; background: linear-gradient(160deg, #f7f6ff, #fff); }
.grupo h3 { font-size: 13px; text-transform: uppercase; letter-spacing: .08em; color: var(--texto-2); margin-bottom: 12px; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { display: inline-flex; align-items: center; gap: 8px; padding: 6px 12px 6px 6px; border-radius: 99px; background: #fff; border: 1px solid var(--linha); font-size: 14px; font-weight: 500; }
.nao-achou { margin-top: 22px; color: var(--texto-2); }

.escuro { background: var(--noite); color: #fff; }
.escuro h2 { color: #fff; }
.impl { display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; }
.impl-card { border: 1px solid var(--borda-noite); border-radius: 14px; padding: 24px; background: rgba(255, 255, 255, .03); display: flex; flex-direction: column; }
.impl-card:hover { border-color: rgba(169, 165, 255, .5); }
.impl-selo { align-self: flex-start; font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 99px; background: rgba(91, 85, 240, .22); color: #cfccff; }
.impl-card h3 { font-size: 22px; margin: 14px 0 8px; color: #fff; }
.impl-card p { color: #b7b5dd; }
.impl-card ul { list-style: none; padding: 0; margin: 16px 0 22px; display: flex; flex-direction: column; gap: 7px; }
.impl-card li { padding-left: 22px; position: relative; color: #e6e5ff; font-size: 14.5px; }
.impl-card li::before { content: '✓'; position: absolute; left: 0; color: #a9a5ff; font-weight: 700; }
.impl-card .btn { margin-top: auto; justify-content: center; }
.fronteira { margin-top: 28px; border: 1px solid var(--borda-noite); border-radius: 14px; padding: 26px; display: grid; grid-template-columns: 1fr 1.3fr; gap: 28px; align-items: center; background: linear-gradient(120deg, rgba(91, 85, 240, .12), transparent); }
.fronteira h3 { color: #fff; font-size: 22px; margin-bottom: 8px; }
.fronteira p { color: #b7b5dd; }
.fronteira-diagrama { display: grid; grid-template-columns: 1fr 150px; gap: 14px; align-items: stretch; }
.caixa-empresa { border: 1.5px dashed rgba(169, 165, 255, .55); border-radius: 12px; padding: 14px; }
.caixa-empresa small, .caixa-ded small { display: block; font-size: 11px; letter-spacing: .08em; text-transform: uppercase; color: #a9a5ff; margin-bottom: 10px; }
.trilha { display: flex; align-items: center; gap: 8px; }
.trilha span, .trilha-baixo span { padding: 7px 10px; border-radius: 8px; background: rgba(255, 255, 255, .08); font-size: 13px; white-space: nowrap; }
.trilha i { flex: 1; height: 2px; background: repeating-linear-gradient(90deg, #a9a5ff 0 6px, transparent 6px 10px); background-size: 20px 2px; animation: corre 1s linear infinite; }
.hub-no { display: inline-flex; align-items: center; gap: 6px; background: var(--primaria) !important; font-weight: 600; }
.trilha-baixo { display: flex; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
.caixa-ded { border: 1px solid var(--borda-noite); border-radius: 12px; padding: 14px; display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: #e6e5ff; }
.caixa-ded em { color: #9896c2; font-style: normal; font-size: 12px; }

.demo-bloco { background: linear-gradient(180deg, #fff, #f4f3ff); }
.seis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 34px 28px; margin-top: 34px; }
.dif { border-top: 2px solid var(--primaria); padding-top: 16px; }
.dif p { color: var(--texto-2); }

.sub-duvidas { color: var(--texto-2); margin: -6px 0 18px; }
.busca-duvida { width: 100%; padding: 12px 14px; border: 1px solid var(--linha); border-radius: 10px; font: inherit; margin-bottom: 14px; background: #fff; }
.busca-duvida:focus { outline: 2px solid var(--primaria); outline-offset: 1px; }
.temas { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
.temas button { border: 1px solid var(--linha); background: #fff; border-radius: 999px; padding: 7px 14px; font: inherit; font-size: 14px; cursor: pointer; color: var(--texto-2); }
.temas button small { opacity: .6; margin-left: 4px; }
.temas button.ativo { background: var(--primaria); border-color: var(--primaria); color: #fff; }
.nada-duvida { color: var(--texto-2); padding: 18px 0; }
.pergunta { border-bottom: 1px solid var(--linha); padding: 18px 0; }
.pergunta summary::marker { color: var(--primaria); }
.pergunta summary { font-weight: 600; cursor: pointer; font-size: 17px; }
.pergunta p { margin-top: 10px; color: var(--texto-2); }

.cta { padding: 0 0 96px; background: #fff; }
.cta-caixa { display: flex; align-items: center; justify-content: space-between; gap: 30px; padding: 48px; border-radius: 20px; color: #fff; background: radial-gradient(600px 300px at 90% 0%, rgba(232, 184, 74, .3), transparent 60%), linear-gradient(120deg, #4a44d8, #5b55f0 50%, #7a74ff); }
.cta h2 { font-size: clamp(26px, 3vw, 36px); letter-spacing: -.02em; margin-bottom: 8px; color: #fff; }
.cta p { font-size: 18px; opacity: .9; }
.cta-botoes { display: flex; gap: 12px; flex-wrap: wrap; flex: none; }
.branco { background: #fff; border-color: #fff; color: var(--primaria-2); }
.btn-contorno-claro { background: transparent; border: 1px solid rgba(255, 255, 255, .6); color: #fff; }

.rodape { background: var(--noite); color: #b7b5dd; padding: 64px 0 28px; }
.rodape-grade { display: grid; grid-template-columns: 1.5fr 1fr 1fr 1fr 1.2fr; gap: 28px; }
.rodape-marca p { margin: 14px 0; color: #9896c2; }
.rodape h4 { color: #fff; font-size: 14px; margin-bottom: 14px; }
.rodape-grade > div:not(.rodape-marca) { display: flex; flex-direction: column; gap: 9px; }
.rodape a { color: #b7b5dd; font-size: 14.5px; }
.rodape a:hover { color: #fff; }
.rodape-base { margin-top: 48px; padding-top: 22px; border-top: 1px solid var(--borda-noite); display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; font-size: 13.5px; color: #8d8bb8; }
.rodape-base .empresa { display: inline-flex; align-items: center; gap: 10px; font-size: 13.5px; }

@media (max-width: 1040px) {
  .topo nav > a { display: none; }
  .caps, .impl { grid-template-columns: 1fr; }
  .grupos { grid-template-columns: repeat(2, 1fr); }
  .fronteira { grid-template-columns: 1fr; }
  .fatos-grade { grid-template-columns: repeat(2, 1fr); }
  .fato:nth-child(3) { border-left: 0; }
  .cta-caixa { flex-direction: column; align-items: flex-start; padding: 32px; }
  .rodape-grade { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 760px) {
  .hamb { display: block; }
  .topo nav { display: none; position: absolute; top: 66px; left: 0; right: 0; background: var(--noite); flex-direction: column; align-items: flex-start; padding: 18px 20px; border-bottom: 1px solid var(--borda-noite); }
  .topo nav.aberto { display: flex; }
  .topo nav.aberto > a { display: block; }
  .nav-acoes { margin-left: 0; flex-wrap: wrap; }
  .tres, .seis, .grupos { grid-template-columns: 1fr; }
  .janela-corpo { grid-template-columns: 1fr; }
  .janela-menu { display: none; }
  .mini-kpis { grid-template-columns: repeat(2, 1fr); }
  .mock-linha { grid-template-columns: 1fr; gap: 4px; }
  .mock-linha.cab { display: none; }
  .fronteira-diagrama { grid-template-columns: 1fr; }
  .trilha { flex-wrap: wrap; }
}
</style>
