#!/bin/sh
# Escreve a configuração do painel na subida: a mesma imagem serve qualquer instalação.
set -eu
: "${ANON_KEY:?defina ANON_KEY (o configurar.sh gera)}"
cat > /usr/share/nginx/html/config.js <<EOF
// Gerado na subida do contêiner web. A chave anon é pública: quem protege os dados é o RLS do banco.
window.__HUB_CONFIG__ = { propria: true, supabaseUrl: window.location.origin, anonKey: "${ANON_KEY}", versao: "${HUB_VERSAO_IMAGEM:-dev}" }
EOF
