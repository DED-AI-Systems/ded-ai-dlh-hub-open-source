<script setup>
// Planos e preços do DED AI Hub (os mesmos valores estão no banco: supabase/schema_planos.sql).
// Referência de mercado em dez/2026: Airbyte Standard US$ 20 + uso e Plus US$ 189; Hevo Starter US$ 299;
// Fivetran por linhas ativas (≈ US$ 500 por milhão) + US$ 5 por conexão. Detalhes em docs/precos.md.
import { computed, ref } from 'vue'
import { t as $t, LOCALE } from '../i18n.js'

const props = defineProps({ linkZap: { type: Function, required: true } })
const emit = defineEmits(['contato'])
const anual = ref(true)
const REPO = 'https://github.com/DED-AI-Systems/ded-ai-dlh-hub-open-source'
const copiado = ref(false)
const COMANDO = 'git clone https://github.com/DED-AI-Systems/ded-ai-dlh-hub-open-source && cd ded-ai-dlh-hub-open-source && ./configurar.sh && docker compose up -d'

const PLANOS = [
  {
    id: 'community', nome: 'Community', mensal: 0, anual: 0, selo: $t('Código aberto'),
    resumo: $t('Grátis para sempre, na sua máquina.'),
    creditos: $t('Sem cobrança por execução'), conexoes: $t('Até 10 conexões e 5 usuários'),
    itens: [$t('Painel completo, igual ao da nuvem'), $t('Todos os conectores do catálogo'), $t('Proteção de dados pessoais (LGPD)'),
      $t('Agenda, histórico, logs e alertas'), $t('1 organização · papéis Admin, Desenvolvedor e QA'), $t('Uso por empresa conforme o termo de uso'), $t('Sem suporte da DED AI: você cuida da instalação')],
    cta: $t('Instalar no meu servidor'), href: REPO,
  },
  {
    id: 'essencial', nome: 'Essencial', mensal: 249, anual: 212,
    resumo: $t('As primeiras integrações, sem servidor para cuidar.'),
    creditos: $t('1.000 créditos por mês'), conexoes: $t('Até 10 conexões'),
    itens: [$t('Tudo do Community, rodando na nuvem DED AI'), $t('Lakehouse DED AI incluído (bronze por data)'), $t('Agenda a partir de 1 hora'),
      $t('Fontes públicas do Brasil (RFB, PGFN, ANEEL)'), $t('Crédito extra R$ 0,30'), $t('Suporte por e-mail em até 2 dias úteis')],
    cta: $t('Começar teste grátis'), para: '/app/criar-conta',
  },
  {
    id: 'premium', nome: 'Premium', mensal: 990, anual: 842, destaque: true, selo: $t('Mais escolhido'),
    resumo: $t('Para o time de dados que precisa de mais fontes e mais controle.'),
    creditos: $t('5.000 créditos por mês'), conexoes: $t('Até 50 conexões'),
    itens: [$t('Tudo do Essencial'), $t('Conector novo com o Construtor com IA'), $t('Hierarquia completa: Admin, Tech lead, Desenvolvedor e QA'),
      $t('Agenda a partir de 15 minutos'), $t('Crédito extra R$ 0,22'), $t('Suporte prioritário em até 4 horas úteis')],
    cta: $t('Falar com a DED AI'),
  },
  {
    id: 'enterprise', nome: 'Enterprise', mensal: null, a_partir: 3900, selo: $t('Sob contrato'),
    resumo: $t('Várias empresas, SLA em contrato e a opção de rodar na sua nuvem.'),
    creditos: $t('25.000 créditos por mês'), conexoes: $t('Conexões ilimitadas'),
    itens: [$t('Tudo do Premium'), $t('Várias organizações (grupos e holdings)'), $t('Instalação na sua AWS com licença'),
      $t('SLA e horário de suporte definidos em contrato'), $t('Agenda a partir de 5 minutos · crédito extra R$ 0,15'), $t('Gerente de conta e contrato com NF')],
    cta: $t('Pedir proposta'),
  },
]

const COMPARA = [
  [$t('Onde roda'), $t('Na sua máquina'), $t('Nuvem DED AI'), $t('Nuvem DED AI'), $t('Nuvem DED AI ou sua nuvem')],
  [$t('Créditos por mês'), $t('Sem cobrança'), '1.000', '5.000', '25.000'],
  [$t('Conexões'), '10', '10', '50', $t('Ilimitadas')],
  [$t('Usuários'), '5', $t('Ilimitados'), $t('Ilimitados'), $t('Ilimitados')],
  [$t('Todos os conectores'), true, true, true, true],
  [$t('LGPD (pseudonimização)'), true, true, true, true],
  [$t('Logs, alertas e app de monitoramento'), true, true, true, true],
  [$t('Lakehouse DED AI e fontes públicas'), false, true, true, true],
  [$t('Agenda mínima'), '5 min', '1 hora', '15 min', '5 min'],
  [$t('Construtor com IA'), false, false, true, true],
  [$t('Papel Tech lead'), false, false, true, true],
  [$t('Várias organizações'), false, false, false, true],
  [$t('Suporte'), $t('Sem suporte'), $t('E-mail · 2 dias úteis'), $t('Prioritário · 4 h úteis'), $t('Dedicado · SLA em contrato')],
]

const brl = (v) => v.toLocaleString(LOCALE, { minimumFractionDigits: 0 })
const valor = (p) => (p.mensal === null ? null : anual.value ? p.anual : p.mensal)
const mensagem = (p) => (p.id === 'enterprise' ? $t('Olá! Quero uma proposta do DED AI Hub Enterprise.')
  : $t('Olá! Quero começar com o plano {v0} do DED AI Hub{v1}.', { v0: (p.nome), v1: (anual.value ? $t(' (anual)') : '') }))
const economia = computed(() => Math.round((1 - 842 / 990) * 100))
async function copiar() {
  try { await navigator.clipboard.writeText(COMANDO); copiado.value = true; setTimeout(() => (copiado.value = false), 2000) } catch { /* sem permissão */ }
}
</script>

<template>
  <div class="precos">
    <div class="periodo" role="group" :aria-label="$t('Período de cobrança')">
      <button :class="{ ativo: !anual }" @click="anual = false">{{ $t('Mensal') }}</button>
      <button :class="{ ativo: anual }" @click="anual = true">{{ $t('Anual') }} <small>−{{ economia }}%</small></button>
    </div>

    <div class="planos">
      <article v-for="p in PLANOS" :key="p.id" class="plano" :class="{ destaque: p.destaque, aberto: p.id === 'community' }">
        <span v-if="p.selo" class="selo-plano">{{ p.selo }}</span>
        <h3>{{ p.nome }}</h3>
        <p class="resumo">{{ p.resumo }}</p>
        <div class="valor">
          <template v-if="valor(p) === 0"><strong>{{ $t('Grátis') }}</strong></template>
          <template v-else-if="valor(p) !== null"><span class="moeda">R$</span><strong>{{ brl(valor(p)) }}</strong><span class="mes">{{ $t('/mês') }}</span></template>
          <template v-else><span class="apartir">{{ $t('a partir de') }}</span><span class="moeda">R$</span><strong>{{ brl(p.a_partir) }}</strong><span class="mes">{{ $t('/mês') }}</span></template>
        </div>
        <p class="cobranca">{{ p.id === 'community' ? $t('Licença Elastic 2.0 · docker compose') : p.mensal === null ? $t('Contrato anual') : anual ? $t('R$ {v0} por ano', { v0: (brl(p.anual * 12)) }) : $t('Sem fidelidade') }}</p>
        <p class="cota"><b>{{ p.creditos }}</b><br />{{ p.conexoes }}</p>
        <ul><li v-for="i in p.itens" :key="i">{{ i }}</li></ul>
        <router-link v-if="p.para" :to="p.para" class="btn" :class="{ 'btn-primario': p.destaque }" @click="emit('contato', 'precos-' + p.id)">{{ p.cta }}</router-link>
        <a v-else-if="p.href" :href="p.href" target="_blank" rel="noopener" class="btn" @click="emit('contato', 'precos-' + p.id)">{{ p.cta }}</a>
        <a v-else :href="props.linkZap(mensagem(p))" target="_blank" rel="noopener" class="btn"
           :class="{ 'btn-primario': p.destaque }" @click="emit('contato', 'precos-' + p.id)">{{ p.cta }}</a>
      </article>
    </div>

    <div class="instalar cartao">
      <div>
        <h3>{{ $t('Prefere rodar na sua própria AWS?') }}</h3>
        <p>{{ $t('O Community sobe numa máquina pequena (2 vCPU e 2 GB, como uma t3.small) com um comando. Banco, login, painel e worker vêm juntos. Para Premium ou Enterprise na sua nuvem, a DED AI envia uma chave de licença: é só colocar no arquivo') }} <code>.env</code>.</p>
      </div>
      <div class="cmd">
        <code>{{ COMANDO }}</code>
        <button class="btn" @click="copiar">{{ copiado ? $t('Copiado') : $t('Copiar') }}</button>
      </div>
    </div>

    <details class="tabela-planos">
      <summary>{{ $t('Comparar os planos em detalhe') }}</summary>
      <div class="rolagem">
        <table>
          <thead><tr><th></th><th>{{ $t('Community') }}</th><th>{{ $t('Essencial') }}</th><th>{{ $t('Premium') }}</th><th>{{ $t('Enterprise') }}</th></tr></thead>
          <tbody>
            <tr v-for="l in COMPARA" :key="l[0]">
              <th>{{ l[0] }}</th>
              <td v-for="(c, i) in l.slice(1)" :key="i">
                <span v-if="c === true" class="sim" :aria-label="$t('Sim')">✓</span>
                <span v-else-if="c === false" class="nao" :aria-label="$t('Não')">—</span>
                <template v-else>{{ c }}</template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </details>

    <p class="nota-creditos">{{ $t('Como os créditos funcionam: cada execução de uma integração consome de 1 a 3 créditos, conforme a fonte (arquivo e dados públicos 1, banco 2, API e sistemas 3), mais 1 se a entrega for num destino seu. No Essencial isso dá cerca de 400 execuções por mês: 13 integrações rodando todo dia. Execução que falha devolve os créditos. Todos os planos na nuvem começam com 14 dias grátis, sem cartão. Valores em reais, sem impostos.') }}</p>
  </div>
</template>

<style scoped>
.periodo { display: inline-flex; background: var(--fundo); border: 1px solid var(--linha); border-radius: 999px; padding: 4px; margin-bottom: 26px; }
.periodo button { border: 0; background: none; font: inherit; font-size: 14px; padding: 7px 16px; border-radius: 999px; cursor: pointer; color: var(--texto-2); }
.periodo button.ativo { background: #fff; color: var(--texto); box-shadow: 0 1px 3px rgba(0,0,0,.1); font-weight: 600; }
.periodo small { color: #178a3e; font-weight: 600; margin-left: 4px; }
.planos { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; align-items: stretch; }
.plano { position: relative; display: flex; flex-direction: column; background: #fff; border: 1px solid var(--linha); border-radius: 14px; padding: 24px 20px 20px; }
.plano.destaque { border: 2px solid var(--primaria); box-shadow: 0 12px 32px rgba(91,85,240,.14); }
.plano.aberto { background: var(--fundo); }
.selo-plano { position: absolute; top: -11px; left: 20px; font-size: 11px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase;
  background: var(--menu); color: #fff; padding: 3px 10px; border-radius: 999px; }
.destaque .selo-plano { background: var(--primaria); }
.plano h3 { font-size: 20px; margin-bottom: 4px; }
.resumo { color: var(--texto-2); font-size: 14px; min-height: 42px; }
.valor { display: flex; align-items: baseline; gap: 3px; margin: 14px 0 2px; flex-wrap: wrap; }
.valor strong { font-size: 36px; letter-spacing: -.02em; line-height: 1; }
.moeda, .mes { color: var(--texto-2); font-size: 15px; }
.apartir { width: 100%; font-size: 12px; color: var(--texto-3); }
.cobranca { font-size: 12.5px; color: var(--texto-3); min-height: 18px; }
.cota { margin: 14px 0; padding: 10px 12px; background: var(--fundo); border-radius: 8px; font-size: 14px; color: var(--texto-2); }
.plano.aberto .cota { background: #fff; }
.plano ul { list-style: none; padding: 0; margin: 0 0 20px; flex: 1; }
.plano li { font-size: 14px; padding: 5px 0 5px 22px; position: relative; color: var(--texto-2); }
.plano li::before { content: '✓'; position: absolute; left: 0; color: var(--primaria); font-weight: 700; }
.plano .btn { text-align: center; justify-content: center; }
.instalar { display: grid; grid-template-columns: 1fr 1.1fr; gap: 24px; align-items: center; margin-top: 26px; padding: 22px; }
.instalar h3 { font-size: 18px; margin-bottom: 6px; }
.instalar p { color: var(--texto-2); font-size: 14.5px; }
.cmd { display: flex; gap: 10px; align-items: center; background: var(--menu); border-radius: 10px; padding: 12px 12px 12px 16px; }
.cmd code { color: #d8d8f0; font-size: 12.5px; flex: 1; word-break: break-all; font-family: 'IBM Plex Mono', monospace; }
.cmd .btn { background: rgba(255,255,255,.12); color: #fff; border-color: transparent; }
.tabela-planos { margin-top: 22px; }
.tabela-planos summary { cursor: pointer; font-weight: 600; color: var(--primaria-2, var(--primaria)); padding: 6px 0; }
.rolagem { overflow-x: auto; margin-top: 12px; }
.tabela-planos table { width: 100%; border-collapse: collapse; font-size: 14px; min-width: 640px; background: #fff; }
.tabela-planos th, .tabela-planos td { padding: 10px 12px; border-bottom: 1px solid var(--linha); text-align: left; }
.tabela-planos thead th { font-size: 13px; text-transform: uppercase; letter-spacing: .04em; color: var(--texto-3); }
.tabela-planos tbody th { font-weight: 500; color: var(--texto); }
.sim { color: #178a3e; font-weight: 700; } .nao { color: var(--texto-3); }
.nota-creditos { margin-top: 18px; font-size: 13.5px; color: var(--texto-3); max-width: 900px; }
@media (max-width: 1080px) { .planos { grid-template-columns: repeat(2, 1fr); } .instalar { grid-template-columns: 1fr; } }
@media (max-width: 620px) { .planos { grid-template-columns: 1fr; } }
</style>
