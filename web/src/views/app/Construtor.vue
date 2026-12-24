<script setup>
// Construtor de conectores (equipe DED AI): a IA lê a documentação da API e escreve o conector declarativo.
import { onMounted, ref } from 'vue'
import Cabecalho from '../../components/Cabecalho.vue'
import ConectorIcone from '../../components/ConectorIcone.vue'
import FormularioCampos from '../../components/FormularioCampos.vue'
import { db, fmt, tarefa } from '../../supabase.js'
import { t as $t } from '../../i18n.js'

const personalizados = ref([])
const pedido = ref({ titulo: '', documentacao: '', notas: '' })
const definicao = ref('')
const idConector = ref('')
const descricao = ref('')
const criadoPorIa = ref(false)
const validacao = ref(null)
const valoresTeste = ref({})
const erro = ref('')
const ok = ref('')
const ocupado = ref('')

async function carregar() { personalizados.value = await db.list('conectores', { eq: { personalizado: true }, order: 'atualizado_em' }) }
onMounted(() => carregar().catch(e => { erro.value = e.message }))

async function gerar() {
  erro.value = ''; ok.value = ''; ocupado.value = $t('A IA está lendo a documentação e escrevendo o conector (até 2 min)…')
  try {
    const r = await tarefa('ia_gerar', null, pedido.value, { timeoutMs: 240000 })
    definicao.value = r.definicao; validacao.value = r.validacao; criadoPorIa.value = true
    idConector.value = idConector.value || pedido.value.titulo
    descricao.value = descricao.value || $t('Conector de {v0}', { v0: (pedido.value.titulo) })
  } catch (e) { erro.value = e.message } finally { ocupado.value = '' }
}
async function validar(testar, salvar = false) {
  erro.value = ''; ok.value = ''; ocupado.value = testar ? $t('Testando na API real…') : salvar ? $t('Salvando…') : $t('Validando…')
  try {
    const r = await tarefa('ia_validar', null, { definicao: definicao.value, valores_teste: testar ? valoresTeste.value : null,
      salvar, id: idConector.value, titulo: validacao.value?.title, descricao: descricao.value, criado_por_ia: criadoPorIa.value })
    validacao.value = r
    if (salvar && r.salvo_como) { ok.value = $t('Publicado como {v0}. Já aparece para os clientes ao criar fontes.', { v0: (r.salvo_como) }); await carregar() }
  } catch (e) { erro.value = e.message } finally { ocupado.value = '' }
}
function editar(c) { definicao.value = c.definicao; idConector.value = c.id.replace(/^personalizado_/, ''); descricao.value = c.descricao; criadoPorIa.value = c.criado_por_ia; validacao.value = null; window.scrollTo(0, 0) }
async function alternar(c) {
  try { const r = await db.update('conectores', c.id, { ativo: !c.ativo }); c.ativo = r.ativo } catch (e) { erro.value = e.message }
}
</script>

<template>
  <section>
    <Cabecalho :titulo="$t('Construtor de conectores')" :subtitulo="$t('Cole a documentação de uma API: a IA escreve o conector, você testa com uma credencial real e publica.')" />
    <p v-if="erro" class="alerta">{{ erro }}</p>
    <p v-if="ok" class="alerta ok">{{ ok }}</p>
    <p v-if="ocupado" class="alerta info">{{ ocupado }}</p>

    <div class="duas">
      <div class="cartao cartao-in">
        <h3 class="sub">{{ $t('1. Descreva a API') }}</h3>
        <label class="campo"><span>{{ $t('Nome do sistema') }}</span><input v-model="pedido.titulo" :placeholder="$t('Ex.: Bling, Conta Azul, Tiny')" /></label>
        <label class="campo"><span>{{ $t('Documentação') }}</span><textarea v-model="pedido.documentacao" rows="10" :placeholder="$t('Cole aqui a parte da documentação: autenticação, endpoints, paginação, exemplos de resposta…')" /></label>
        <label class="campo"><span>{{ $t('Observações') }}</span><textarea v-model="pedido.notas" rows="3" :placeholder="$t('Ex.: queremos pedidos e clientes; incremental por data de alteração.')" /></label>
        <button class="btn btn-primario" :disabled="!!ocupado || !pedido.titulo || !pedido.documentacao" @click="gerar">{{ $t('Gerar com IA') }}</button>
      </div>

      <div class="cartao cartao-in">
        <h3 class="sub">{{ $t('2. Revise e teste') }}</h3>
        <textarea v-model="definicao" class="mono yaml" spellcheck="false" :placeholder="$t('A definição YAML aparece aqui (também dá para escrever à mão).')" />
        <div class="linha" style="margin-top:10px">
          <button class="btn" :disabled="!!ocupado || !definicao" @click="validar(false)">{{ $t('Validar') }}</button>
          <span v-if="validacao" class="selo" :class="validacao.valid ? 'ok' : 'erro'">{{ validacao.valid ? $t('Definição válida') : $t('Inválida') }}</span>
        </div>
        <p v-if="validacao && !validacao.valid" class="alerta" style="margin-top:10px">{{ validacao.error }}</p>
        <template v-if="validacao?.valid">
          <p class="muted pequeno" style="margin:12px 0 8px">{{ $t('Streams:') }} <span class="mono">{{ validacao.streams.join(', ') }}</span></p>
          <FormularioCampos v-model="valoresTeste" :campos="validacao.fields" />
          <button class="btn" :disabled="!!ocupado" @click="validar(true)">{{ $t('Testar com estes valores') }}</button>
          <p v-if="validacao.tested === false" class="alerta" style="margin-top:10px">{{ validacao.test_error }}</p>
          <div v-if="validacao.tested">
            <p class="alerta ok" style="margin-top:10px">{{ $t('Funcionou: {p0} stream(s). Amostra do primeiro:', { p0: (validacao.discovered.length) }) }}</p>
            <pre class="mono amostra">{{ JSON.stringify(validacao.sample, null, 2) }}</pre>
          </div>
          <h3 class="sub" style="margin-top:18px">{{ $t('3. Publicar') }}</h3>
          <div class="grade-2">
            <label class="campo"><span>{{ $t('Identificador') }}</span><input v-model="idConector" :placeholder="$t('bling')" /></label>
            <label class="campo"><span>{{ $t('Descrição para o cliente') }}</span><input v-model="descricao" /></label>
          </div>
          <button class="btn btn-primario" :disabled="!!ocupado || !idConector" @click="validar(false, true)">{{ $t('Publicar conector') }}</button>
        </template>
      </div>
    </div>

    <h3 class="sub" style="margin-top:28px">{{ $t('Conectores personalizados') }}</h3>
    <div class="cartao">
      <table class="tabela">
        <thead><tr><th>{{ $t('Conector') }}</th><th>{{ $t('Origem') }}</th><th>{{ $t('Versão') }}</th><th>{{ $t('Atualizado') }}</th><th>{{ $t('Ativo') }}</th><th></th></tr></thead>
        <tbody>
          <tr v-for="c in personalizados" :key="c.id">
            <td><span class="linha"><ConectorIcone :titulo="c.titulo" categoria="api" :tamanho="26" /><span><strong>{{ c.titulo }}</strong><small class="muted mono" style="display:block">{{ c.id }}</small></span></span></td>
            <td><span class="selo" :class="{ info: c.criado_por_ia }">{{ c.criado_por_ia ? 'IA' : $t('Manual') }}</span></td>
            <td>v{{ c.versao }}</td><td class="muted">{{ fmt.relativo(c.atualizado_em) }}</td>
            <td><input type="checkbox" :checked="c.ativo" @change="alternar(c)" /></td>
            <td><button class="btn btn-p" @click="editar(c)">{{ $t('Editar') }}</button></td>
          </tr>
        </tbody>
      </table>
      <p v-if="!personalizados.length" class="vazio">{{ $t('Nenhum conector personalizado ainda.') }}</p>
    </div>
  </section>
</template>

<style scoped>
.duas { display: grid; grid-template-columns: 1fr 1.2fr; gap: 16px; align-items: start; }
.sub { font-size: 16px; margin-bottom: 14px; }
.yaml { min-height: 340px; font-size: 12.5px; line-height: 1.5; }
.amostra { max-height: 240px; overflow: auto; background: #f4f4f8; padding: 10px; border-radius: 8px; margin: 8px 0 0; }
@media (max-width: 1000px) { .duas { grid-template-columns: 1fr; } }
</style>
