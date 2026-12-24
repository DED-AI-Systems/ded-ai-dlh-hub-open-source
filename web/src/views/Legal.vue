<script setup>
// Termos de Uso, Política de Privacidade e Acordo de Tratamento de Dados (textos em src/legal/*.md).
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import Logo from '../components/Logo.vue'
import Copyright from '../components/Copyright.vue'
import SeletorIdioma from '../components/SeletorIdioma.vue'
import { idioma, t as $t } from '../i18n.js'
import termos from '../legal/termos.md?raw'
import privacidade from '../legal/privacidade.md?raw'
import dpa from '../legal/dpa.md?raw'

const route = useRoute()
const DOCS = { termos, privacidade, dpa }
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')

// Markdown simples: títulos, parágrafos, listas, tabelas e citações.
function render(md) {
  const out = []
  const linhas = md.replace(/\r/g, '').split('\n')
  let i = 0
  while (i < linhas.length) {
    const l = linhas[i]
    if (!l.trim()) { i++; continue }
    const h = l.match(/^(#{1,3}) (.*)$/)
    if (h) { out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); i++; continue }
    if (l.startsWith('> ')) { out.push(`<blockquote>${inline(l.slice(2))}</blockquote>`); i++; continue }
    if (l.startsWith('|')) {
      const rows = []
      while (i < linhas.length && linhas[i].startsWith('|')) { rows.push(linhas[i]); i++ }
      const cel = (r) => r.split('|').slice(1, -1).map((c) => c.trim())
      const corpo = rows.slice(2).map((r) => `<tr>${cel(r).map((c) => `<td>${inline(c)}</td>`).join('')}</tr>`).join('')
      out.push(`<div class="tabela-wrap"><table><thead><tr>${cel(rows[0]).map((c) => `<th>${inline(c)}</th>`).join('')}</tr></thead><tbody>${corpo}</tbody></table></div>`)
      continue
    }
    const ol = /^\d+\. /, ul = /^- /
    if (ol.test(l) || ul.test(l)) {
      const tag = ol.test(l) ? 'ol' : 'ul', re = tag === 'ol' ? ol : ul
      const itens = []
      while (i < linhas.length && re.test(linhas[i])) { itens.push(`<li>${inline(linhas[i].replace(re, ''))}</li>`); i++ }
      out.push(`<${tag}>${itens.join('')}</${tag}>`)
      continue
    }
    const par = []
    while (i < linhas.length && linhas[i].trim() && !/^(#|> |\||- |\d+\. )/.test(linhas[i])) { par.push(linhas[i]); i++ }
    out.push(`<p>${inline(par.join(' ')).replace(/ {2,}/g, ' ')}</p>`)
  }
  return out.join('\n')
}
const doc = computed(() => route.meta.doc || 'termos')
const html = computed(() => render(DOCS[doc.value]))
const LINKS = [['termos', 'Termos de uso'], ['privacidade', 'Política de privacidade'], ['dpa', 'Acordo de tratamento de dados']]
</script>

<template>
  <div class="legal">
    <header class="topo">
      <div class="conteiner linha">
        <a href="/" class="marca" :aria-label="$t('DED AI Hub, página inicial')"><Logo :altura="28" /></a>
        <span class="espaco" />
        <SeletorIdioma />
      </div>
    </header>
    <main class="conteiner corpo">
      <nav class="abas">
        <router-link v-for="[k, n] in LINKS" :key="k" :to="'/' + k" :class="{ ativa: doc === k }">{{ $t(n) }}</router-link>
      </nav>
      <p v-if="idioma !== 'pt'" class="aviso-idioma">{{ $t('Este documento está disponível em português, a versão que vale.') }}</p>
      <article class="texto" v-html="html" />
    </main>
    <footer class="conteiner rodape"><Copyright /></footer>
  </div>
</template>

<style scoped>
.legal { min-height: 100vh; background: #fff; }
.conteiner { width: min(860px, 100% - 40px); margin: 0 auto; }
.topo { border-bottom: 1px solid var(--linha); }
.topo .linha { height: 64px; }
.corpo { padding: 32px 0 60px; }
.abas { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 26px; }
.abas a { padding: 7px 14px; border: 1px solid var(--linha); border-radius: 99px; color: var(--texto-2); font-size: 14px; }
.abas a.ativa { background: var(--primaria); border-color: var(--primaria); color: #fff; }
.aviso-idioma { background: var(--primaria-clara); color: var(--primaria-2); padding: 10px 14px; border-radius: 8px; margin-bottom: 20px; }
.texto :deep(h1) { font-size: 32px; letter-spacing: -.02em; margin-bottom: 8px; }
.texto :deep(h2) { font-size: 20px; margin: 30px 0 10px; }
.texto :deep(p), .texto :deep(li) { color: var(--texto); line-height: 1.65; }
.texto :deep(p) { margin: 10px 0; }
.texto :deep(ol), .texto :deep(ul) { padding-left: 22px; margin: 10px 0; display: flex; flex-direction: column; gap: 6px; }
.texto :deep(blockquote) { margin: 14px 0; padding: 10px 14px; border-left: 3px solid var(--aviso); background: var(--aviso-claro); border-radius: 0 8px 8px 0; color: #6b4b00; }
.texto :deep(.tabela-wrap) { overflow-x: auto; margin: 12px 0; }
.texto :deep(table) { border-collapse: collapse; width: 100%; font-size: 14.5px; }
.texto :deep(th), .texto :deep(td) { text-align: left; padding: 9px 12px; border-bottom: 1px solid var(--linha); vertical-align: top; }
.texto :deep(th) { background: var(--fundo); font-weight: 600; }
.rodape { padding: 24px 0 40px; border-top: 1px solid var(--linha); }
</style>
