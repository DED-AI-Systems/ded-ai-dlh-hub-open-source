<script setup>
import SeletorIdioma from '../components/SeletorIdioma.vue'
import DemoIntegracao from '../components/DemoIntegracao.vue'
import Precos from '../components/Precos.vue'
import CommunitySecao from '../components/CommunitySecao.vue'
import Logo from '../components/Logo.vue'
// Página de vendas do hub.dedai.com.br.
import { computed, onMounted, ref } from 'vue'
import { t as $t } from '../i18n.js'
const zap = import.meta.env.VITE_WHATSAPP || '5531983265605'
const linkZap = (t) => `https://wa.me/${zap}?text=${encodeURIComponent(t)}`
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
      { p: $t('O sistema que usamos não aparece na lista. E agora?'), r: 'A gente cria o conector. Nossa IA lê a documentação do sistema e escreve a integração; a equipe revisa, testa com os seus dados e publica. Depois disso ele fica disponível como qualquer outro.' },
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
      { p: $t('Quanto custa cada plano?'), r: 'Community é grátis, na sua máquina. Na nuvem DED AI: Essencial R$ 249 por mês (R$ 212 no anual) com 1.000 créditos e até 10 conexões; Premium R$ 990 por mês (R$ 842 no anual) com 5.000 créditos, até 50 conexões, Construtor com IA e o papel Tech lead; Enterprise a partir de R$ 3.900 por mês, sob contrato, com várias organizações, SLA e a opção de rodar na sua nuvem.' },
      { p: $t('O Community é grátis mesmo? Qual é a pegadinha?'), r: $t('É grátis, sem limite de tempo e de linhas, com até 10 conexões e 5 usuários por instalação. Ele traz o núcleo completo: painel, todos os conectores, LGPD, agenda, logs e alertas, para uma organização. Para mais conexões, mais pessoas ou várias equipes, o caminho é um plano pago, numa instalação só (veja o termo de uso no GitHub). Você cuida do servidor, e a edição Community não tem suporte da DED AI: dúvidas e problemas ficam com você (documentação e GitHub). Ficam só nos planos pagos o Construtor com IA, várias organizações, o papel Tech lead, o Lakehouse DED AI e o suporte.') },
      { p: $t('Qual é a licença do Community?'), r: $t('Elastic License 2.0 (ELv2), a mesma do Airbyte. Você pode usar, alterar e rodar na sua empresa à vontade. Só não pode vender o Hub como serviço gerenciado para terceiros nem remover ou contornar a chave de licença dos recursos pagos.') },
      { p: $t('Do que preciso para instalar na minha AWS?'), r: 'Uma máquina Linux com Docker (2 vCPU e 2 GB de memória dão conta, como uma t3.small). Clone o repositório público, rode ./configurar.sh, que gera as senhas e chaves, e docker compose up -d. Banco, login, painel e worker sobem juntos; o painel abre na porta 8080.' },
      { p: $t('Comecei no Community. Dá para mudar de plano depois?'), r: $t('Sim. Para continuar na sua máquina com recursos pagos, a DED AI envia uma chave de licença Premium ou Enterprise: basta colocar no .env e subir de novo. Para ir para a nuvem DED AI, a equipe migra as suas conexões.') },
    ],
  },
  {
    tema: $t('Acompanhamento e suporte'),
    itens: [
      { p: $t('Como fico sabendo se algo deu errado?'), r: $t('Pelo app DED AI Hub no celular: chega um alerta quando uma integração falha e outro quando ela volta a funcionar, com o motivo. No painel, cada falha mostra a etapa e a mensagem do erro.') },
      { p: $t('Quem resolve quando uma integração falha?'), r: 'A DED AI acompanha todas as execuções. Quando o problema é do lado da fonte (senha trocada, servidor fora do ar), avisamos você com o que precisa ser feito; o que é do nosso lado, a gente corrige.' },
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
</script>

<template>
  <div class="lp">
    <header class="topo">
      <div class="conteiner linha">
        <a href="/" class="marca" :aria-label="$t('DED AI Hub, página inicial')"><Logo :altura="30" /></a>
        <span class="espaco" />
        <nav :class="{ aberto: menuAberto }" @click="menuAberto = false">
          <a href="#como">{{ $t('Como funciona') }}</a><a href="#demo">{{ $t('Demonstração') }}</a><a href="#fontes">{{ $t('Integrações') }}</a><a href="#diferenciais">{{ $t('Diferenciais') }}</a><a href="#community">{{ $t('Open source') }}</a><a href="#precos">{{ $t('Preços') }}</a><a href="#perguntas">{{ $t('Dúvidas') }}</a>
          <SeletorIdioma />
          <router-link to="/app/entrar" class="btn btn-p">{{ $t('Entrar') }}</router-link>
        </nav>
        <button class="hamb" :aria-label="$t('Menu')" @click="menuAberto = !menuAberto">☰</button>
      </div>
    </header>

    <section class="hero">
      <div class="conteiner">
        <span class="etiqueta">{{ $t('Integração de dados sem burocracia') }}</span>
        <h1>{{ $t('Os dados de todos os seus sistemas,') }}<br />{{ $t('num lugar só.') }} <em>{{ $t('Todo dia.') }}</em></h1>
        <p class="lead">{{ $t('Você passa o link, o usuário e a senha. A DED AI conecta bancos, planilhas, ERPs, APIs e dados públicos e entrega tudo organizado para relatório, BI e IA, com LGPD cuidada desde o primeiro dia.') }}</p>
        <div class="ctas">
          <a :href="linkZap($t('Olá! Quero integrar os dados da minha empresa com o Hub.'))" target="_blank" rel="noopener" class="btn btn-primario grande" @click="contato('hero')">{{ $t('Quero integrar meus dados') }}</a>
          <a href="#demo" class="btn grande">{{ $t('Ver uma integração na prática') }}</a>
          <a href="#community" class="link-oss">{{ $t('ou instale grátis o Community (código aberto) →') }}</a>
        </div>
        <div class="mock cartao">
          <div class="mock-linha cab"><span>{{ $t('Conexão') }}</span><span>{{ $t('Frequência') }}</span><span>{{ $t('Última') }}</span></div>
          <div class="mock-linha"><span><i class="q b" />{{ $t('ERP → Lakehouse') }}</span><span>{{ $t('Todo dia às 6h') }}</span><span class="selo ok">{{ $t('Sucesso · 182.430 linhas') }}</span></div>
          <div class="mock-linha"><span><i class="q s" />{{ $t('CRM → Lakehouse') }}</span><span>{{ $t('A cada hora') }}</span><span class="selo ok">{{ $t('Sucesso · 3.112 linhas') }}</span></div>
          <div class="mock-linha"><span><i class="q p" />{{ $t('Planilha de metas → Postgres') }}</span><span>{{ $t('Dias úteis às 7h') }}</span><span class="selo info">{{ $t('Sincronizando') }}</span></div>
          <div class="mock-linha"><span><i class="q g" />{{ $t('Dados públicos → Lakehouse') }}</span><span>{{ $t('Toda segunda') }}</span><span class="selo ok">{{ $t('Sucesso · 336.175 linhas') }}</span></div>
        </div>
      </div>
    </section>

    <section id="como" class="bloco">
      <div class="conteiner">
        <h2>{{ $t('Simples assim') }}</h2>
        <div class="tres">
          <div v-for="p in PASSOS" :key="p.n" class="passo"><span class="num">{{ p.n }}</span><h3>{{ p.t }}</h3><p>{{ p.d }}</p></div>
        </div>
      </div>
    </section>

    <section id="demo" class="bloco demo-bloco">
      <div class="conteiner">
        <h2>{{ $t('Veja uma integração do começo ao fim') }}</h2>
        <p class="sub">{{ $t('Uma simulação com dados fictícios, igual ao que acontece com os dados da sua empresa: escolha a fonte, as tabelas, a proteção de dados pessoais e o destino, e rode.') }}</p>
        <DemoIntegracao :link-zap="linkZap" @contato="contato" />
      </div>
    </section>

    <section id="fontes" class="bloco cinza">
      <div class="conteiner">
        <h2>{{ $t('De onde a gente traz') }}</h2>
        <p class="sub">{{ $t('E leva para um lakehouse pronto para análise ou para o seu banco: PostgreSQL, MySQL, SQL Server, Oracle, MongoDB, DynamoDB, Elasticsearch e outros.') }}</p>
        <div class="cinco">
          <div v-for="f in FONTES" :key="f.t" class="cartao cartao-in fonte"><h3>{{ f.t }}</h3><p>{{ f.d }}</p></div>
        </div>
      </div>
    </section>

    <section id="diferenciais" class="bloco escuro">
      <div class="conteiner">
        <h2>{{ $t('Feito para empresas brasileiras') }}</h2>
        <div class="seis">
          <div v-for="d in DIFERENCIAIS" :key="d.t" class="dif"><h3>{{ d.t }}</h3><p>{{ d.d }}</p></div>
        </div>
      </div>
    </section>

    <CommunitySecao @contato="contato" />

    <section id="precos" class="bloco cinza">
      <div class="conteiner">
        <h2>{{ $t('Planos para cada tamanho de operação') }}</h2>
        <p class="sub">{{ $t('Comece grátis no seu servidor ou deixe tudo com a DED AI. Mesmo painel, mesmos conectores, sem surpresa na fatura.') }}</p>
        <Precos :link-zap="linkZap" @contato="contato" />
      </div>
    </section>

    <section id="perguntas" class="bloco">
      <div class="conteiner estreito">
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

    <section id="contato" class="bloco cta">
      <div class="conteiner">
        <h2>{{ $t('Qual sistema você quer integrar primeiro?') }}</h2>
        <p>{{ $t('Conte para a gente. A primeira integração funcionando sai rápido.') }}</p>
        <a :href="linkZap($t('Olá! Quero integrar os dados da minha empresa com o Hub.'))" target="_blank" rel="noopener" class="btn grande branco" @click="contato('rodape')">{{ $t('Falar com a DED AI no WhatsApp') }}</a>
      </div>
    </section>

    <footer class="rodape">
      <div class="conteiner linha">
        <span>{{ $t('© {p0} DED AI Systems. Todos os direitos reservados.', { p0: (new Date().getFullYear()) }) }}</span><span class="espaco" />
        <a href="https://dedai.com.br" target="_blank" rel="noopener">dedai.com.br</a>
        <router-link to="/app/entrar">{{ $t('Área do cliente') }}</router-link>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.lp { background: #fff; }
.conteiner { width: min(1120px, 100% - 40px); margin: 0 auto; }
.estreito { width: min(760px, 100% - 40px); }
.topo { position: sticky; top: 0; z-index: 5; background: rgba(255, 255, 255, .92); backdrop-filter: blur(8px); border-bottom: 1px solid var(--linha); }
.topo .linha { height: 64px; }
.marca { display: flex; align-items: center; gap: 10px; color: var(--texto); font-size: 17px; }
.topo nav { display: flex; gap: 22px; align-items: center; }
.topo nav a:not(.btn) { color: var(--texto-2); font-weight: 500; }
.hamb { display: none; border: 0; background: none; font-size: 22px; }
.demo-bloco { background: linear-gradient(180deg, #fff, #f4f3ff); }
.hero { padding: 72px 0 40px; background: radial-gradient(circle at 80% 0%, #ecebff, #fff 55%); }
.etiqueta { display: inline-block; padding: 4px 12px; border-radius: 99px; background: var(--primaria-clara); color: var(--primaria-2); font-weight: 500; font-size: 13.5px; }
.hero h1 { font-size: clamp(32px, 5vw, 54px); line-height: 1.08; margin: 18px 0; letter-spacing: -.02em; }
.hero h1 em { font-style: normal; color: var(--primaria); }
.lead { font-size: 19px; color: var(--texto-2); max-width: 720px; }
.link-oss { align-self: center; font-weight: 500; color: var(--primaria-2, var(--primaria)); }
.ctas { display: flex; gap: 12px; flex-wrap: wrap; margin: 28px 0 48px; }
.grande { height: 48px; padding: 0 22px; font-size: 16px; }
.mock { padding: 8px 0; box-shadow: 0 20px 60px rgba(40, 36, 120, .12); max-width: 900px; }
.mock-linha { display: grid; grid-template-columns: 2fr 1.2fr 1.4fr; gap: 12px; padding: 12px 20px; border-bottom: 1px solid var(--linha); align-items: center; font-size: 14.5px; }
.mock-linha:last-child { border: 0; }
.mock-linha.cab { font-size: 12px; text-transform: uppercase; letter-spacing: .05em; color: var(--texto-3); font-weight: 600; }
.mock-linha .selo { justify-self: start; }
.mock-linha span:first-child { display: flex; align-items: center; gap: 10px; font-weight: 500; }
.q { width: 22px; height: 22px; border-radius: 6px; display: inline-block; }
.q.b { background: #2f6fed; } .q.s { background: #e2662b; } .q.p { background: #0f9d8a; } .q.g { background: #178a3e; }
.bloco { padding: 80px 0; }
.bloco h2 { font-size: clamp(26px, 3.4vw, 36px); margin-bottom: 12px; letter-spacing: -.015em; }
.sub { color: var(--texto-2); margin-bottom: 30px; font-size: 17px; }
.cinza { background: var(--fundo); }
.tres { display: grid; grid-template-columns: repeat(3, 1fr); gap: 28px; margin-top: 30px; }
.num { width: 40px; height: 40px; border-radius: 50%; background: var(--primaria); color: #fff; display: grid; place-items: center; font-weight: 600; margin-bottom: 14px; }
.passo h3, .fonte h3, .dif h3 { font-size: 18px; margin-bottom: 8px; }
.passo p, .fonte p { color: var(--texto-2); }
.cinco { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; }
.escuro { background: var(--menu); color: #fff; }
.seis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 34px 28px; margin-top: 34px; }
.dif { border-top: 2px solid var(--primaria); padding-top: 16px; }
.dif p { color: #c4c4dc; }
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
.cta { background: var(--primaria); color: #fff; text-align: center; }
.cta p { margin-bottom: 26px; font-size: 18px; opacity: .9; }
.branco { background: #fff; border-color: #fff; color: var(--primaria-2); }
.rodape { padding: 26px 0; border-top: 1px solid var(--linha); font-size: 14px; color: var(--texto-2); }
.rodape a { color: var(--texto-2); margin-left: 18px; }
@media (max-width: 860px) {
  .tres, .seis { grid-template-columns: 1fr; }
  .hamb { display: block; }
  .topo nav { display: none; position: absolute; top: 64px; left: 0; right: 0; background: #fff; flex-direction: column; padding: 18px; border-bottom: 1px solid var(--linha); }
  .topo nav.aberto { display: flex; }
  .mock-linha { grid-template-columns: 1fr; gap: 4px; }
  .mock-linha.cab { display: none; }
}
</style>
