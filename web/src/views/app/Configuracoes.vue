<script setup>
import { buscarCep, validar, vMascara } from '../../mascaras.js'
import { SITE_PRECOS } from '../../edicao.js'
// Organização: dados para a nota fiscal, membros e papéis, plano e faturas.
import { onMounted, ref } from 'vue'
import Cabecalho from '../../components/Cabecalho.vue'
import { db, fmt, supabase, esperarTarefa } from '../../supabase.js'
import { store, carregarOrgs, PAPEIS, nomePapel } from '../../store.js'
import { t as $t, LOCALE } from '../../i18n.js'

const aba = ref('organizacao')
const org = ref(null)
const plano = ref(null)
const membros = ref([])
const faturas = ref([])
const uso = ref({ conexoes: 0, linhas: 0 })
const papelInicial = () => (store.papeisDoPlano().includes('qa') ? 'qa' : 'desenvolvedor')
const convite = ref({ email: '', nome: '', papel: papelInicial() })
const linkConvite = ref('')
async function copiar() { try { await navigator.clipboard.writeText(linkConvite.value) } catch { /* sem permissão: o campo já está selecionável */ } }
const erro = ref('')
const ok = ref('')
const ocupado = ref(false)

async function carregar() {
  try {
    org.value = await db.get('organizacoes', store.orgId)
    org.value.endereco = { logradouro: '', numero: '', bairro: '', cidade: '', uf: '', cep: '', ...org.value.endereco }
    const inicioMes = new Date(); inicioMes.setDate(1); inicioMes.setHours(0, 0, 0, 0)
    const [p, m, cx, ex] = await Promise.all([
      db.get('planos', org.value.plano_id),
      db.list('membros', { eq: { organizacao_id: store.orgId }, order: 'criado_em', asc: true }),
      supabase.from('conexoes').select('id', { count: 'exact', head: true }).eq('organizacao_id', store.orgId),
      supabase.from('execucoes').select('linhas').eq('organizacao_id', store.orgId).eq('status', 'ok').gte('criada_em', inicioMes.toISOString()),
    ])
    plano.value = p; membros.value = m
    uso.value = { conexoes: cx.count || 0, linhas: (ex.data || []).reduce((s, e) => s + Number(e.linhas), 0) }
    if (store.podeGerir) faturas.value = await db.list('faturas', { eq: { organizacao_id: store.orgId }, order: 'competencia' })
  } catch (e) { erro.value = e.message }
}
onMounted(carregar)

// CEP completo: preenche rua, bairro, cidade e UF (o que já estiver escrito fica)
const buscandoCep = ref(false)
async function preencherCep() {
  if (!org.value?.endereco) return
  buscandoCep.value = true
  const e = await buscarCep(org.value.endereco.cep)
  buscandoCep.value = false
  if (!e) return
  for (const k of ['logradouro', 'bairro', 'cidade', 'uf', 'codigo_ibge']) if (e[k] && !org.value.endereco[k]) org.value.endereco[k] = e[k]
}

async function salvarOrg() {
  erro.value = ''; ok.value = ''
  try {
    const { nome, documento, razao_social, inscricao_municipal, email_financeiro, telefone, endereco } = org.value
    const invalido = validar([['cpfcnpj', documento, $t('CNPJ ou CPF')], ['email', email_financeiro, $t('E-mail do financeiro')],
      ['telefone', telefone, $t('Telefone')], ['cep', endereco?.cep, 'CEP'], ['uf', endereco?.uf, 'UF']])
    if (invalido) { erro.value = invalido; return }
    await db.update('organizacoes', store.orgId, { nome, documento, razao_social, inscricao_municipal, email_financeiro, telefone, endereco })
    await carregarOrgs(); ok.value = $t('Dados salvos.')
  } catch (e) { erro.value = e.message }
}
async function convidar() {
  erro.value = ''; ok.value = ''; linkConvite.value = ''; ocupado.value = true
  try {
    const t = await db.rpc('convidar', { p_organizacao: store.orgId, p_email: convite.value.email, p_papel: convite.value.papel, p_nome: convite.value.nome })
    try {
      const r = await esperarTarefa(t, 15000)
      linkConvite.value = r.link_convite || ''
      ok.value = r.link_convite ? $t('Sem servidor de e-mail nesta instalação: copie o link abaixo e mande para {v0} (vale por 24 horas).', { v0: (convite.value.email) })
        : r.convite_enviado ? $t('Convite enviado para {v0}.', { v0: (convite.value.email) }) : $t('{v0} já tinha conta e foi incluído.', { v0: (convite.value.email) })
    } catch {
      ok.value = $t('Convite para {v0} na fila: sai assim que o serviço de sincronização estiver ligado.', { v0: (convite.value.email) })
    }
    convite.value = { email: '', nome: '', papel: papelInicial() }
    await carregar()
  } catch (e) { erro.value = e.message } finally { ocupado.value = false }
}
// Tech lead mexe em desenvolvedores e QAs; admin, em todos (menos em si mesmo).
const podeMexer = (m) => m.user_id !== store.user.id && store.papeisQuePossoDar().includes(m.papel)
async function mudarPapel(m, papel) {
  const { error } = await supabase.from('membros').update({ papel }).eq('organizacao_id', store.orgId).eq('user_id', m.user_id)
  if (error) erro.value = error.message; else m.papel = papel
}
async function remover(m) {
  if (!confirm($t('Remover {v0} desta organização?', { v0: (m.email) }))) return
  const { error } = await supabase.from('membros').delete().eq('organizacao_id', store.orgId).eq('user_id', m.user_id)
  if (error) erro.value = error.message; else membros.value = membros.value.filter(x => x.user_id !== m.user_id)
}
const pct = (v, lim) => (lim ? Math.min(100, Math.round((v / lim) * 100)) : 0)
const brl = (v) => Number(v).toLocaleString(LOCALE, { style: 'currency', currency: 'BRL' })
</script>

<template>
  <section class="estreito">
    <Cabecalho :titulo="$t('Configurações')" :subtitulo="store.org?.nome" />
    <nav class="abas">
      <button v-for="[k, t] in [['organizacao', $t('Organização')], ['membros', $t('Membros')], ['plano', store.nuvem ? $t('Plano e faturas') : $t('Plano')]]" :key="k"
        :class="{ ativa: aba === k }" @click="aba = k">{{ t }}</button>
      <router-link v-if="store.podeGerir" to="/app/auditoria" class="aud">{{ $t('Auditoria →') }}</router-link>
    </nav>
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <p v-if="ok" class="alerta ok">{{ ok }}</p>
    <p v-if="linkConvite" class="alerta ok link-convite"><input :value="linkConvite" readonly @focus="$event.target.select()" />
      <button class="btn btn-secundario" @click="copiar">{{ $t('Copiar link') }}</button></p>

    <form v-if="aba === 'organizacao' && org" class="cartao cartao-in" @submit.prevent="salvarOrg">
      <fieldset :disabled="!store.podeGerir">
        <label class="campo"><span>{{ $t('Nome') }}</span><input v-model="org.nome" required /></label>
        <h3 class="sub">{{ $t('Dados para a nota fiscal (NFS-e)') }}</h3>
        <div class="grade-2">
          <label class="campo"><span>{{ $t('CNPJ ou CPF') }}</span><input v-model="org.documento" v-mascara="'cpfcnpj'" /></label>
          <label class="campo"><span>{{ $t('Razão social') }}</span><input v-model="org.razao_social" /></label>
          <label class="campo"><span>{{ $t('Inscrição municipal') }}</span><input v-model="org.inscricao_municipal" v-mascara="'inscricao'" /></label>
          <label class="campo"><span>{{ $t('E-mail do financeiro') }}</span><input v-model="org.email_financeiro" type="email" autocomplete="email" placeholder="financeiro@empresa.com.br" /></label>
          <label class="campo"><span>{{ $t('Telefone') }}</span><input v-model="org.telefone" v-mascara="'telefone'" /></label>
          <label class="campo"><span>CEP <small v-if="buscandoCep" class="muted">{{ $t('buscando…') }}</small></span><input v-model="org.endereco.cep" v-mascara="'cep'" @blur="preencherCep" /></label>
          <label class="campo"><span>{{ $t('Logradouro') }}</span><input v-model="org.endereco.logradouro" /></label>
          <label class="campo"><span>{{ $t('Número') }}</span><input v-model="org.endereco.numero" v-mascara="'numero'" /></label>
          <label class="campo"><span>{{ $t('Bairro') }}</span><input v-model="org.endereco.bairro" /></label>
          <label class="campo"><span>{{ $t('Cidade / UF') }}</span><span class="linha"><input v-model="org.endereco.cidade" /><input v-model="org.endereco.uf" v-mascara="'uf'" style="width:70px" aria-label="UF" /></span></label>
        </div>
      </fieldset>
      <div v-if="store.podeGerir" class="linha"><span class="espaco" /><button class="btn btn-primario">{{ $t('Salvar') }}</button></div>
    </form>

    <div v-if="aba === 'membros'">
      <p v-if="store.podeConvidar && !store.papeisAvancados" class="muted plano-nota">{{ $t('O papel Tech lead faz parte dos planos Premium e Enterprise.') }}
        <a :href="SITE_PRECOS" target="_blank" rel="noopener">{{ $t('Ver planos') }}</a></p>
      <p v-if="plano?.limite_usuarios" class="muted plano-nota">{{ $t('{p0} de {p1} usuários {p2}.', { p0: (membros.length), p1: (plano.limite_usuarios), p2: (store.nuvem ? $t('do plano') : $t('da versão Community')) }) }}<template v-if="membros.length >= plano.limite_usuarios"> {{ $t('Para mais pessoas ou várias equipes,') }}
        <a :href="SITE_PRECOS" target="_blank" rel="noopener">{{ $t('veja os planos') }}</a>.</template></p>
      <form v-if="store.podeConvidar && !(plano?.limite_usuarios && membros.length >= plano.limite_usuarios)" class="cartao cartao-in convite" @submit.prevent="convidar">
        <label class="campo"><span>{{ $t('E-mail') }}</span><input v-model="convite.email" type="email" required /></label>
        <label class="campo"><span>{{ $t('Nome') }}</span><input v-model="convite.nome" /></label>
        <label class="campo"><span>{{ $t('Papel') }}</span><select v-model="convite.papel"><option v-for="p in PAPEIS.filter(p => store.papeisDoPlano().includes(p.id))" :key="p.id" :value="p.id">{{ p.nome }}</option></select>
          <small class="muted">{{ PAPEIS.find(p => p.id === convite.papel)?.desc }}</small></label>
        <button class="btn btn-primario" :disabled="ocupado">{{ ocupado ? $t('Enviando…') : $t('Convidar') }}</button>
      </form>
      <div class="cartao">
        <table class="tabela">
          <thead><tr><th>{{ $t('Pessoa') }}</th><th>{{ $t('Papel') }}</th><th>{{ $t('Desde') }}</th><th></th></tr></thead>
          <tbody>
            <tr v-for="m in membros" :key="m.user_id">
              <td><strong>{{ m.nome || m.email }}</strong><small v-if="m.nome" class="muted" style="display:block">{{ m.email }}</small></td>
              <td>
                <select v-if="podeMexer(m)" :value="m.papel" style="width:150px" @change="mudarPapel(m, $event.target.value)">
                  <option v-for="p in PAPEIS.filter(p => store.papeisDoPlano().includes(p.id) || p.id === m.papel)" :key="p.id" :value="p.id">{{ p.nome }}</option></select>
                <span v-else class="selo" :title="PAPEIS.find(p => p.id === m.papel)?.desc">{{ nomePapel(m.papel) }}</span>
              </td>
              <td class="muted">{{ fmt.data(m.criado_em) }}</td>
              <td><button v-if="podeMexer(m)" class="btn btn-p btn-perigo" @click="remover(m)">{{ $t('Remover') }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="aba === 'plano' && plano">
      <div class="cartao cartao-in">
        <div class="linha"><h3>{{ $t('Plano {p0}', { p0: (plano.nome) }) }}</h3>
          <span class="selo" :class="{ ok: org.status === 'ativa', aviso: org.status === 'teste', erro: ['suspensa', 'cancelada'].includes(org.status) }">{{ org.status }}</span>
          <span class="espaco" /><a v-if="store.nuvem" class="btn btn-p" href="https://wa.me/5531983265605?text=Quero%20mudar%20o%20plano%20do%20Hub" target="_blank" rel="noopener">{{ $t('Mudar de plano') }}</a>
          <a v-else class="btn btn-p" :href="SITE_PRECOS" target="_blank" rel="noopener">{{ $t('Ver planos pagos') }}</a></div>
        <div v-if="!store.nuvem" class="edicao-info">
          <p v-if="store.instancia.licenca">{{ $t('Instalação própria com licença de') }} <strong>{{ store.instancia.licenca.cliente }}</strong>
            {{ $t('{p0} · até {p1} organização(ões). Sem cobrança por execução: a máquina é sua.', { p0: (store.instancia.licenca.expira_em ? $t('· válida até ') + new Date(store.instancia.licenca.expira_em + 'T12:00').toLocaleDateString(LOCALE) : ''), p1: (store.instancia.licenca.organizacoes) }) }}</p>
          <p v-else>{{ $t('Edição') }} <strong>{{ $t('Community') }}</strong>{{ $t(', grátis, licença Elastic 2.0. Inclui o painel completo, todos os conectores, LGPD, agenda, logs e alertas para 1 organização, sem cobrança por execução. Construtor com IA, papel Tech lead, várias organizações e suporte com prazo fazem parte dos planos pagos: com uma chave de licença no') }} <code>.env</code>{{ $t(', eles aparecem aqui sem reinstalar.') }}</p>
          <p v-if="!store.instancia.licenca" class="sem-suporte"><strong>{{ $t('Sem suporte:') }}</strong> {{ $t('a edição Community não inclui atendimento da DED AI. Dúvidas e problemas ficam por sua conta (documentação e GitHub). Para suporte com prazo, contrate um plano pago.') }}</p>
        </div>
        <p v-if="org.status === 'teste'" class="muted" style="margin-top:6px">{{ $t('Teste até {p0}.', { p0: (new Date(org.teste_ate + 'T12:00').toLocaleDateString(LOCALE)) }) }}</p>
        <div class="uso">
          <div><span>{{ $t('Conexões') }}</span><strong>{{ uso.conexoes }} / {{ plano.limite_conexoes ?? '∞' }}</strong>
            <div class="barra"><i :style="{ width: pct(uso.conexoes, plano.limite_conexoes) + '%' }" /></div></div>
          <div><span>{{ $t('Usuários') }}</span><strong>{{ membros.length }} / {{ plano.limite_usuarios ?? '∞' }}</strong>
            <div class="barra"><i :style="{ width: pct(membros.length, plano.limite_usuarios) + '%' }" /></div></div>
          <div><span>{{ $t('Linhas sincronizadas no mês') }}</span><strong>{{ fmt.num(uso.linhas) }} / {{ plano.limite_linhas_mes ? fmt.num(plano.limite_linhas_mes) : '∞' }}</strong>
            <div class="barra"><i :style="{ width: pct(uso.linhas, plano.limite_linhas_mes) + '%' }" /></div></div>
        </div>
      </div>
      <div v-if="store.podeGerir && store.nuvem" class="cartao" style="margin-top:16px">
        <table class="tabela">
          <thead><tr><th>{{ $t('Competência') }}</th><th>{{ $t('Descrição') }}</th><th>{{ $t('Valor') }}</th><th>{{ $t('Vencimento') }}</th><th>{{ $t('Status') }}</th><th>{{ $t('NFS-e') }}</th></tr></thead>
          <tbody>
            <tr v-for="f in faturas" :key="f.id">
              <td>{{ new Date(f.competencia + 'T12:00').toLocaleDateString(LOCALE, { month: 'short', year: 'numeric' }) }}</td>
              <td>{{ f.descricao }}</td><td>{{ brl(f.valor) }}</td>
              <td>{{ new Date(f.vencimento + 'T12:00').toLocaleDateString(LOCALE) }}</td>
              <td><span class="selo" :class="{ ok: f.status === 'paga', erro: f.status === 'vencida', aviso: f.status === 'aberta' }">{{ f.status }}</span></td>
              <td class="mono">{{ f.nfse_numero || '—' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="!faturas.length" class="vazio">{{ $t('Nenhuma fatura ainda.') }}</p>
      </div>
    </div>
  </section>
</template>

<style scoped>
.estreito { max-width: 980px; }
.abas { display: flex; gap: 4px; border-bottom: 1px solid var(--linha); margin-bottom: 20px; align-items: center; }
.abas button { border: 0; background: none; padding: 10px 14px; font: 500 14.5px inherit; font-family: inherit; color: var(--texto-2); cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -1px; }
.abas button.ativa { color: var(--primaria); border-bottom-color: var(--primaria); }
.aud { margin-left: auto; font-size: 14px; }
.sub { margin: 8px 0 14px; font-size: 16px; }
fieldset { border: 0; padding: 0; margin: 0; }
.convite { display: grid; grid-template-columns: 2fr 1.5fr 1.3fr auto; gap: 12px; align-items: end; margin-bottom: 16px; }
.convite .campo { margin: 0; }
.uso { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-top: 18px; }
.uso span { color: var(--texto-2); font-size: 13px; display: block; }
.uso strong { font-size: 18px; }
.barra { height: 6px; background: #ececf2; border-radius: 99px; margin-top: 6px; overflow: hidden; }
.barra i { display: block; height: 100%; background: var(--primaria); }
@media (max-width: 760px) { .convite, .uso { grid-template-columns: 1fr; } }
.link-convite { display: flex; gap: .5rem; align-items: center }
.link-convite input { flex: 1; font: inherit; font-size: .8rem; padding: .4rem .5rem; border: 1px solid var(--borda, #ddd); border-radius: 6px }
.plano-nota { font-size: .85rem; margin: .25rem 0 1rem }
.edicao-info { margin-top: 10px; color: var(--texto-2); font-size: 14px; line-height: 1.55 }
.sem-suporte { margin-top: 8px; padding: 8px 12px; border-radius: 8px; background: #fff6e5; color: #7a4b00 }
</style>
