<script setup>
// Seção da edição Community (código aberto) na landing do Hub.
import { ref } from 'vue'

const emit = defineEmits(['contato'])
const REPO = 'https://github.com/DED-AI-Systems/ded-ai-dlh-hub-open-source'
const DOCKER = 'https://hub.docker.com/r/dedaisystems/ded-ai-hub-web'
const PASSOS = [
  { cmd: 'git clone https://github.com/DED-AI-Systems/ded-ai-dlh-hub-open-source', t: 'Baixe o projeto' },
  { cmd: 'cd ded-ai-dlh-hub-open-source && ./configurar.sh', t: 'Gere senhas e chaves (pergunta só o e-mail do admin)' },
  { cmd: 'docker compose up -d', t: 'Suba banco, login, painel e worker juntos' },
]
const INCLUI = [
  { t: 'Painel completo', d: 'O mesmo da nuvem: fontes, destinos, conexões, agenda, histórico e logs.' },
  { t: 'Todos os conectores', d: 'Bancos, planilhas e arquivos, APIs REST e os conectores do catálogo.' },
  { t: 'LGPD de fábrica', d: 'CPF, e-mail, telefone e nome detectados e pseudonimizados antes de gravar.' },
  { t: 'Seus dados não saem', d: 'Tudo roda no seu servidor ou na sua conta AWS. A DED AI não vê nada.' },
  { t: 'Sem créditos', d: 'Até 10 conexões e 5 usuários, com linhas e execuções ilimitadas. Você só paga a máquina.' },
  { t: 'Download e diagrama', d: 'Veja o caminho de cada dado e baixe em CSV, Excel ou Parquet.' },
]
const copiado = ref(-1)
async function copiar(i, t) {
  try { await navigator.clipboard.writeText(t); copiado.value = i; setTimeout(() => (copiado.value = -1), 1800) } catch { /* sem permissão */ }
}
</script>

<template>
  <section id="community" class="bloco community">
    <div class="conteiner">
      <div class="topo-c">
        <div>
          <span class="etq">Código aberto · licença Elastic 2.0</span>
          <h2>Comece grátis com o <em>Community</em>, no seu servidor</h2>
          <p class="sub">A edição aberta do DED AI Hub tem o núcleo completo para uma empresa: as mesmas integrações, o mesmo painel e a
            mesma proteção de dados pessoais. Instala em 5 minutos numa máquina pequena da AWS, sem cartão e sem falar com ninguém.</p>
          <div class="ctas-c">
            <a :href="REPO" target="_blank" rel="noopener" class="btn btn-primario grande" @click="emit('contato', 'community-github')">Ver no GitHub</a>
            <a :href="DOCKER" target="_blank" rel="noopener" class="btn grande" @click="emit('contato', 'community-docker')">Imagens no Docker Hub</a>
          </div>
          <ul class="selos">
            <li>2 vCPU · 2 GB (t3.small)</li><li>Docker 24+</li><li>amd64 e arm64</li><li>Versões 1.0.x</li>
          </ul>
        </div>
        <img src="/img/community-painel.png" alt="Painel do DED AI Hub Community com o diagrama de uma conexão" class="print" loading="lazy" width="1200" height="760" />
      </div>

      <div class="duas">
        <div class="cartao terminal" aria-label="Instalação em três comandos">
          <div class="barra"><i /><i /><i /><span>instalar no Linux</span></div>
          <ol>
            <li v-for="(p, i) in PASSOS" :key="i">
              <small># {{ p.t }}</small>
              <div class="linha-cmd"><code>$ {{ p.cmd }}</code>
                <button class="copiar" :aria-label="'Copiar: ' + p.cmd" @click="copiar(i, p.cmd)">{{ copiado === i ? 'Copiado' : 'Copiar' }}</button></div>
            </li>
          </ol>
          <p class="pronto">✓ Painel em <code>http://seu-servidor:8080</code> · entre com o e-mail do admin</p>
        </div>
        <div class="inclui">
          <div v-for="i in INCLUI" :key="i.t" class="item"><h3>{{ i.t }}</h3><p>{{ i.d }}</p></div>
        </div>
      </div>

      <div class="cartao comparar">
        <div><h3>Quando vale passar para um plano pago</h3>
          <p>O Community não tem suporte da DED AI: instalação, atualização e problemas ficam com o seu time. Quando a operação crescer,
            é só trocar o plano. Com a chave de licença no <code>.env</code>, os recursos aparecem sem reinstalar.</p></div>
        <ul>
          <li><b>Construtor com IA</b> para conectar sistemas que ainda não estão no catálogo</li>
          <li><b>Usuários e conexões sem limite</b>, numa instalação só para todas as equipes</li>
          <li><b>Hierarquia completa</b> com Tech lead e <b>várias organizações</b></li>
          <li><b>Lakehouse DED AI</b> e fontes públicas do Brasil prontas</li>
          <li><b>Suporte com prazo</b> e SLA de 99,9% no Enterprise</li>
        </ul>
        <a href="#precos" class="btn">Comparar planos</a>
      </div>
    </div>
  </section>
</template>

<style scoped>
.conteiner { width: min(1120px, 100% - 40px); margin: 0 auto; }
.bloco { padding: 80px 0; }
.grande { height: 48px; padding: 0 22px; font-size: 16px; }
.community h2 { font-size: clamp(26px, 3.4vw, 36px); margin-bottom: 12px; letter-spacing: -.015em; }
.community .sub { margin-bottom: 26px; font-size: 17px; }
.community { background: linear-gradient(180deg, #0f0f1e 0%, #171730 100%); color: #fff; }
.community .sub { color: #c9c9e0; max-width: 620px; }
.etq { display: inline-block; padding: 4px 12px; border-radius: 99px; background: rgba(255,255,255,.1); color: #d8d6ff; font-size: 13px; font-weight: 500; }
.community h2 { color: #fff; margin-top: 14px; }
.community h2 em { font-style: normal; color: #9b95ff; }
.topo-c { display: grid; grid-template-columns: 1fr 1.05fr; gap: 40px; align-items: center; }
.ctas-c { display: flex; gap: 12px; flex-wrap: wrap; margin: 6px 0 18px; }
.ctas-c .btn:not(.btn-primario) { background: transparent; color: #fff; border-color: rgba(255,255,255,.3); }
.selos { list-style: none; padding: 0; margin: 0; display: flex; gap: 8px; flex-wrap: wrap; }
.selos li { font-size: 12.5px; padding: 4px 10px; border-radius: 99px; border: 1px solid rgba(255,255,255,.18); color: #c9c9e0; }
.print { width: 100%; height: auto; border-radius: 12px; box-shadow: 0 30px 60px rgba(0,0,0,.45); border: 1px solid rgba(255,255,255,.08); }
.duas { display: grid; grid-template-columns: 1.1fr 1fr; gap: 28px; margin-top: 46px; align-items: start; }
.terminal { background: #0a0a14; border-color: #26264a; padding: 0; overflow: hidden; }
.barra { display: flex; gap: 6px; align-items: center; padding: 10px 14px; background: #15152b; }
.barra i { width: 10px; height: 10px; border-radius: 50%; background: #3a3a5c; display: inline-block; }
.barra span { margin-left: 8px; font-size: 12px; color: #8a8ab0; }
.terminal ol { list-style: none; padding: 16px 18px 4px; margin: 0; display: grid; gap: 14px; }
.terminal small { color: #6f6f99; font-family: 'IBM Plex Mono', monospace; font-size: 12px; }
.linha-cmd { display: flex; gap: 10px; align-items: center; margin-top: 4px; }
.terminal code { color: #e6e6ff; font-family: 'IBM Plex Mono', monospace; font-size: 13px; word-break: break-all; flex: 1; }
.copiar { border: 1px solid #34345c; background: none; color: #b8b6ff; font: inherit; font-size: 12px; padding: 4px 10px; border-radius: 6px; cursor: pointer; flex: none; }
.pronto { padding: 6px 18px 16px; color: #7fe0a8; font-size: 13px; margin: 0; }
.pronto code { color: #7fe0a8; flex: none; }
.inclui { display: grid; grid-template-columns: 1fr 1fr; gap: 18px 22px; }
.item h3 { font-size: 16px; color: #fff; margin-bottom: 4px; }
.item p { color: #b9b9d4; font-size: 14px; }
.comparar { margin-top: 38px; background: rgba(255,255,255,.04); border-color: rgba(255,255,255,.1); color: #fff;
  display: grid; grid-template-columns: 1.1fr 1.2fr auto; gap: 26px; align-items: center; padding: 24px; }
.comparar h3 { font-size: 18px; margin-bottom: 6px; }
.comparar p { color: #b9b9d4; font-size: 14px; }
.comparar ul { margin: 0; padding-left: 18px; color: #d7d7ec; font-size: 14px; display: grid; gap: 4px; }
.comparar .btn { background: #fff; color: var(--primaria-2, #3f39c8); border-color: #fff; }
.comparar code { background: rgba(255,255,255,.1); padding: 1px 5px; border-radius: 4px; font-size: 12.5px; }
@media (max-width: 960px) {
  .topo-c, .duas, .comparar { grid-template-columns: 1fr; }
  .inclui { grid-template-columns: 1fr; }
}
</style>
