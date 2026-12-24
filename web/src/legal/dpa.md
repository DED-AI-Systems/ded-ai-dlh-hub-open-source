# Acordo de Tratamento de Dados (DPA)

**Versão 1.0 · vigente a partir de [data de publicação]**

> Rascunho para revisão jurídica. Os campos entre colchetes precisam ser preenchidos antes da publicação.

Este Acordo faz parte dos Termos de Uso do Hub e regula o tratamento de dados pessoais que a **JOHANN HERBERT JERONIMO ALBINO LTDA** (DED AI Systems), CNPJ [CNPJ] ("Operadora"), realiza em nome do Cliente ("Controlador") ao executar as integrações do Hub. Contratos assinados que tratem do mesmo assunto prevalecem sobre este Acordo no que conflitarem.

## 1. Objeto e escopo

1. **Finalidade**: ler dados dos sistemas indicados pelo Controlador, aplicar a política de proteção de dados pessoais escolhida por ele em cada conexão e entregar o resultado no destino indicado, no horário configurado.
2. **Titulares**: clientes, funcionários, fornecedores e demais pessoas cujos dados existam nos sistemas de origem do Controlador.
3. **Dados**: os que o Controlador decidir integrar. O Hub detecta automaticamente CPF, CNPJ, e-mail, telefone, nome, endereço e data de nascimento e aplica a política escolhida (manter, mascarar, pseudonimizar ou remover) antes de gravar.
4. **Dados sensíveis**: o Controlador não deve integrar dados sensíveis (art. 5º, II, da LGPD) sem base legal e sem avisar a Operadora.
5. **Duração**: enquanto durar a prestação do serviço, mais o prazo de devolução e eliminação do item 9.

## 2. Instruções do Controlador

1. A Operadora trata os dados somente conforme as instruções documentadas do Controlador: as configurações de cada conexão no Hub (fonte, tabelas, política LGPD, destino e agenda), estes Termos e instruções escritas adicionais.
2. A Operadora avisará o Controlador se considerar que uma instrução viola a LGPD.
3. O Controlador é responsável pela base legal e pela transparência perante os titulares.

## 3. Confidencialidade

Todas as pessoas autorizadas a acessar os dados pela Operadora estão sujeitas a dever de sigilo. O acesso da equipe da DED AI aos dados integrados ocorre apenas quando necessário para suporte, correção de falhas ou a pedido do Controlador.

## 4. Segurança

A Operadora mantém, no mínimo:

- credenciais das fontes em cofre cifrado, que não voltam à tela depois de salvas;
- isolamento por organização com controle de acesso no próprio banco de dados (Row Level Security);
- tratamento de dados pessoais na leitura, antes de qualquer gravação, conforme a política do Controlador;
- conexões cifradas (TLS) e armazenamento com criptografia no provedor de nuvem;
- registro de auditoria das alterações e histórico de execuções;
- acessos internos com menor privilégio e autenticação individual.

## 5. Suboperadores

1. O Controlador autoriza os suboperadores listados na Política de Privacidade (AWS, Supabase, Netlify, Cloudflare, Expo, Anthropic, GoDaddy e, se ativado, Google).
2. A Operadora avisará com pelo menos 15 dias de antecedência a inclusão ou troca de suboperador que trate os dados integrados. O Controlador pode se opor de forma fundamentada; sem acordo, pode encerrar o contrato sem multa.
3. A Operadora exige dos suboperadores obrigações de proteção equivalentes às deste Acordo e responde por eles perante o Controlador.

## 6. Transferência internacional

Os dados podem ser processados nos EUA (AWS e Supabase, região us-east-1). As transferências seguem a Resolução CD/ANPD nº 19/2024, com a adoção das cláusulas-padrão contratuais aprovadas pela ANPD, que integram este Acordo como [Anexo I].

## 7. Incidentes de segurança

1. A Operadora comunicará ao Controlador, **sem demora indevida e em até 24 horas** após confirmar um incidente que afete dados pessoais do Controlador, com as informações disponíveis: natureza do incidente, dados e titulares afetados, medidas tomadas e contato para acompanhamento.
2. A comunicação rápida permite que o Controlador cumpra o prazo de comunicação à ANPD e aos titulares previsto na Resolução CD/ANPD nº 15/2024.
3. A Operadora cooperará na investigação, na mitigação e nas comunicações, e manterá registro do incidente.

## 8. Direitos dos titulares e cooperação

A Operadora encaminhará ao Controlador, em até 5 dias úteis, pedidos de titulares que receber sobre os dados integrados e o ajudará, com meios técnicos razoáveis, a atendê-los. Também auxiliará em relatórios de impacto e em pedidos da ANPD relacionados ao serviço.

## 9. Devolução e eliminação

Ao fim do contrato, o Controlador tem 30 dias para baixar os dados do lakehouse da DED AI. Depois disso, a Operadora elimina os dados integrados, as credenciais e as configurações, inclusive cópias em suboperadores conforme os prazos técnicos deles, salvo o que a lei obrigue a guardar. Dados entregues nos destinos do próprio Controlador ficam sob controle dele.

## 10. Auditoria

Uma vez por ano, ou após incidente relevante, o Controlador pode solicitar informações sobre as medidas deste Acordo, que a Operadora responderá por escrito em até 30 dias. Auditorias presenciais dependem de acordo prévio sobre escopo, data, confidencialidade e custos.

## 11. Responsabilidade

Cada parte responde pelos danos que causar por descumprimento da LGPD ou deste Acordo, nos termos dos arts. 42 a 45 da LGPD, observados os limites previstos nos Termos de Uso, no que a lei permitir.

## 12. Contato

Encarregado (DPO) da Operadora: [Nome do encarregado] · adminstrator@dedai.com.br
