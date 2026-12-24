# DED AI Hub · Community

![DED AI Hub Community: painel com o diagrama de uma conexão](https://raw.githubusercontent.com/DED-AI-Systems/ded-ai-dlh-hub-open-source/main/docs/img/hero.png)

Integração de dados sem burocracia, na sua máquina. Conecte bancos, planilhas, ERPs, APIs e dados públicos
do Brasil e entregue tudo organizado num lakehouse ou no seu banco (Postgres, MySQL, SQL Server, Oracle, MongoDB…), com a proteção de dados pessoais
(LGPD) feita antes de os dados chegarem ao destino.

Esta é a edição aberta do [DED AI Hub](https://hub.dedai.com.br): o mesmo painel e os mesmos conectores da
nuvem DED AI, para rodar no seu servidor, grátis.

| | Community | Essencial | Premium | Enterprise |
|---|---|---|---|---|
| Onde roda | Sua máquina | Nuvem DED AI | Nuvem DED AI | Nuvem DED AI ou a sua |
| Preço | Grátis | R$ 249/mês | R$ 990/mês | a partir de R$ 3.900/mês |
| Conectores, LGPD, agenda, logs e alertas | ✓ | ✓ | ✓ | ✓ |
| Usuários | até 5 | ilimitados | ilimitados | ilimitados |
| Conexões | até 10 | 10 | 50 | ilimitadas |
| Construtor de conectores com IA | | | ✓ | ✓ |
| Papel Tech lead | | | ✓ | ✓ |
| Várias organizações | | | | ✓ |
| Suporte | **Sem suporte** | E-mail | Prioritário | 24x7 com SLA |

Detalhes e plano anual em [hub.dedai.com.br/#precos](https://hub.dedai.com.br/#precos).

## Como é

| Diagrama da conexão | Onde os dados ficam e download |
|---|---|
| ![Diagrama interativo: fonte, tabelas, etapas e destino](https://raw.githubusercontent.com/DED-AI-Systems/ded-ai-dlh-hub-open-source/main/docs/img/diagrama.png) | ![Caminho de cada tabela e download em CSV, Excel ou Parquet](https://raw.githubusercontent.com/DED-AI-Systems/ded-ai-dlh-hub-open-source/main/docs/img/download.png) |
| **Conexões** | **Processos** |
| ![Lista de conexões com situação e frequência](https://raw.githubusercontent.com/DED-AI-Systems/ded-ai-dlh-hub-open-source/main/docs/img/conexoes.png) | ![Processos com etapas e histórico](https://raw.githubusercontent.com/DED-AI-Systems/ded-ai-dlh-hub-open-source/main/docs/img/processos.png) |

## Instalar

Precisa de uma máquina Linux com Docker 24+ e o plugin compose. 2 vCPU e 2 GB de memória dão conta
(na AWS, uma t3.small com 20 GB de disco).

```bash
git clone https://github.com/DED-AI-Systems/ded-ai-dlh-hub-open-source
cd ded-ai-dlh-hub-open-source
./configurar.sh            # pergunta o endereço e o e-mail do admin; gera senhas e chaves no .env
docker compose up -d
```

O `docker compose up` baixa as imagens prontas do Docker Hub
([dedaisystems/ded-ai-hub-web](https://hub.docker.com/r/dedaisystems/ded-ai-hub-web) e
[dedaisystems/ded-ai-hub-worker](https://hub.docker.com/r/dedaisystems/ded-ai-hub-worker)); as mesmas estão em
`ghcr.io/ded-ai-systems` (use `HUB_IMAGENS=ghcr.io/ded-ai-systems` no `.env`). Só as imagens:

```bash
docker pull dedaisystems/ded-ai-hub-web
docker pull dedaisystems/ded-ai-hub-worker
```

O painel abre no endereço que você informou (porta 8080). Entre com o e-mail do admin e a senha que o
`configurar.sh` mostrou, e troque a senha no primeiro acesso.

Sobe tudo junto:

| Serviço | O que faz |
|---|---|
| `db` | PostgreSQL 16: configurações, histórico e o cofre das credenciais (cifradas) |
| `auth` | login (GoTrue, o mesmo do Supabase) |
| `rest` | API do painel (PostgREST), protegida por RLS |
| `web` | painel (Vue) e a porta de entrada (nginx) |
| `worker` | executa as sincronizações, os testes de conexão e os convites |
| `instalar` | roda a cada subida: atualiza o banco, aplica a licença e cria o primeiro admin |

### AWS em 5 minutos

1. EC2 → Launch instance: Amazon Linux 2023 ou Ubuntu 24.04, t3.small, 20 GB.
2. Security group: libere a porta 8080 só para o IP da sua empresa (ou 443, se usar domínio, abaixo).
3. Na máquina:
   ```bash
   sudo dnf install -y docker git && sudo systemctl enable --now docker      # Amazon Linux
   sudo mkdir -p /usr/local/lib/docker/cli-plugins && sudo curl -fsSL \
     https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m) \
     -o /usr/local/lib/docker/cli-plugins/docker-compose && sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
   git clone https://github.com/DED-AI-Systems/ded-ai-dlh-hub-open-source && cd ded-ai-dlh-hub-open-source
   ./configurar.sh && sudo docker compose up -d
   ```

### Domínio e HTTPS

Aponte o domínio para a máquina e coloque um proxy com certificado na frente da porta 8080 (Caddy,
Traefik, ou um Application Load Balancer da AWS). Use o endereço com `https://` no `configurar.sh`
(`--url https://hub.suaempresa.com.br`): os links de convite e de login usam esse endereço.

## Usar

- **Fontes**: bancos (Postgres, MySQL, SQL Server, Oracle, SQLite), arquivos (CSV, Excel, JSON, Parquet, ZIP
  por link, FTP ou S3), APIs REST e os conectores do catálogo.
- **Destinos**: lakehouse em Parquet (pasta local `/dados/...` ou S3); bancos relacionais (PostgreSQL/Supabase,
  MySQL/MariaDB, SQL Server, Oracle, SQLite); não relacionais (MongoDB, DynamoDB, Elasticsearch/OpenSearch).
- **Convites**: sem servidor de e-mail, o painel mostra o link do convite para você copiar e mandar.
  Com SMTP no `.env` (`SMTP_HOST`, `SMTP_USER`...), os convites e o "esqueci a senha" saem por e-mail.
- **Créditos**: não há cobrança por execução na instalação própria; a tela de créditos não aparece.
- **Diagrama e download**: cada conexão mostra o caminho do dado (fonte → tabelas → etapas → destino) e onde
  ele fica; os dados de uma execução podem ser baixados em CSV, Excel ou Parquet (link de 1 hora).

## Atualizar

```bash
git pull
docker compose pull && docker compose up -d
```

As migrações do banco rodam sozinhas no serviço `instalar`.

Versões seguem o padrão semântico (1.0.0, 1.0.1, 1.1.0...): veja as mudanças em
[Releases](https://github.com/DED-AI-Systems/ded-ai-dlh-hub-open-source/releases). Cada imagem tem as tags
`1.0.1`, `1.0`, `1` e `latest`. Em produção, fixe uma versão no `.env` (`HUB_VERSAO=1.0.1`) e troque quando
quiser atualizar; `HUB_VERSAO=1.0` recebe só as correções da 1.0.

## Backup

Tudo que importa está no volume do banco:

```bash
docker compose exec -T db pg_dump -U postgres -Fc postgres > hub-$(date +%F).dump
```

Guarde também o `.env`: sem ele (senhas e chaves) o backup não abre as credenciais das fontes.

## Licença paga na sua máquina

Premium ou Enterprise rodando aqui: a DED AI envia uma chave `HUBL1....`. Coloque em `HUB_LICENSE_KEY`
no `.env` e rode `docker compose up -d`. Os recursos do plano aparecem no painel, sem reinstalar.
Para conferir a chave: `docker compose run --rm worker hub licenca verificar`.

## Desenvolver

```bash
pip install -e "backend[dev]" && pytest backend/tests        # worker
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/postgres scripts/testar-banco.sh   # banco
cd web && npm ci && VITE_EDICAO=propria npm run dev           # painel
docker compose build                                          # imagens locais
```

Contribuições são bem-vindas: abra uma issue antes de mudanças grandes.

## Suporte

A edição Community **não tem suporte da DED AI**: instalação, atualização, backup e problemas ficam por
conta de quem instala. Você pode abrir uma issue para relatar um bug, sem prazo nem garantia de resposta.
Para suporte com prazo, contrate um plano pago em [hub.dedai.com.br/#precos](https://hub.dedai.com.br/#precos).

## Licença

[Elastic License 2.0](LICENSE) (ELv2), a mesma do Airbyte. Você pode usar, alterar e rodar o Hub na sua
empresa, inclusive em produção. Não pode oferecê-lo a terceiros como serviço gerenciado, nem remover ou
contornar a verificação da chave de licença, que também controla os limites da Community (5 usuários e
10 conexões). Veja o [termo de uso](TERMOS-DE-USO.md): várias equipes na mesma empresa usam um plano pago.

© 2026 [DED AI Systems](https://dedai.com.br).
