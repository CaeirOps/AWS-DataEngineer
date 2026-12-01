# ADR-0013: Prática opcional de crawler JDBC volta ao Módulo 02

- **Status:** Aceito
- **Data:** 2026-12-01
- **Substitui:** ADR-0012

## Contexto
O [ADR-0012](0012-pratica-jdbc-retirada-do-modulo-02.md) retirou a prática opcional de crawler JDBC do Módulo 02 porque ela falhou no teste de 22 de novembro de 2026, com Amazon Aurora PostgreSQL Serverless v2: `Test connection failed` com o driver padrão e `JDBC connection not found` com driver próprio. A causa não foi confirmada, e a rede não foi provada.

Em 1 de dezembro de 2026, na Region us-east-1, o diagnóstico foi repetido com RDS for PostgreSQL 16 e secret gerenciado pelo RDS, uma variável por vez. Os dados completos, com campo, valor e registro de origem, estão em `.kiro/specs/jdbc-crawler-practice-fix/evidencia-diagnostico.md`. O resumo:

- **Rodada 0 (driver padrão, `scram-sha-256`):** `LastCrawl.Status` = `SUCCEEDED` e `TablesCreated` = 1. A tabela `padrao_diagdb_public_pedidos_ficticios` ficou com `Parameters.classification` = `postgresql`.
- **Rodada 1 (rede):** no `AWSSupport-TroubleshootGlueConnection`, o passo `RunSourceToTargetCheck` terminou com `Status` = `Success` e `path_found` = `true`.
- **Rodada 2 (driver padrão, `md5`):** o registro do crawler mostra `Created table` e `ADD: 1`, com `TablesCreated` = 1. O método de senha não é a causa nesta configuração.
- **Rodada 3 (driver próprio):** funcionou, mas só depois de quatro falhas de permissão da role do crawler. Foram necessários `s3:ListBucket`, `s3:PutObject`, `s3:GetObject` e `s3:DeleteObject` nas pastas `_crawler` e `_glue_job_crawler` ao lado do JAR, `glue:CreateJob`, `glue:DeleteJob`, `glue:GetJob`, `glue:GetJobRun`, `glue:StartJobRun`, `iam:PassRole` e um endpoint de interface do Glue na VPC. Uma das mensagens foi `Crawler service is not granted iam permissions required Please provide the necessary policies for AWS Glue Jobs` (`LastCrawl.ErrorMessage`).

A prática do step 13 foi então escrita e testada na conta pela trilha CLI. A stack ficou pronta em cerca de 12 minutos e o crawler terminou em cerca de 5. O validador do repositório falhou antes do crawler e passou depois. Dois erros provocados de propósito deram mensagens que o passo documenta:

- security group sem regra de autorreferência: `LastCrawl.ErrorMessage` = `At least one security group must open all ingress ports...`;
- nome de conexão diferente do esperado pela role: `Unable to retrieve jdbc connection`, com `AccessDenied` de `glue:GetConnection` no CloudTrail.

### O que não está confirmado
- **A causa do defeito original.** Nenhum dado desta tentativa reproduz `Test connection failed` nem `JDBC connection not found`. Hipóteses sem prova: Aurora PostgreSQL Serverless v2 no lugar de RDS for PostgreSQL, role do crawler sem `glue:GetConnection` (o erro provocado acima tem mecanismo parecido, mas outra mensagem) e permissões do driver próprio.
- **Aurora PostgreSQL Serverless v2.** Não foi testado nesta tentativa.
- **O botão `Test connection` do console.** Não foi exercitado. A API `glue:TestConnection` recusa conexões JDBC fora do modelo "Unified Connections" (`ValidationException`).
- **Os rótulos do console** descritos no `console.md` do step 13 não foram conferidos no console.

## Decisão
Devolver ao Módulo 02 a prática opcional de crawler JDBC, como o step 13, no padrão do [ADR-0011](0011-padrao-de-modulo-com-pratica.md):

- **Stack opcional separada.** O banco fica em `labs/lab-02/cloudformation/jdbc-opcional.yaml` (stack `workshop-lab-02-jdbc`). O `stack.yaml` do módulo continua sem banco e sem recurso cobrado por hora, e quem pula a prática não paga nada a mais.
- **Só o driver padrão do Glue.** Ele é a configuração validada. O driver próprio funciona, mas exige as permissões extras listadas acima e não entra na prática.
- **Aviso de custo** no step, com as páginas oficiais de preço de Amazon RDS for PostgreSQL, dos endpoints de interface da VPC (AWS PrivateLink) e do AWS Secrets Manager, sem valores em USD ([ADR-0008](0008-aviso-de-custo-sem-usd.md)), e a instrução de excluir a stack ao terminar.
- **Template de diagnóstico fora do repositório.** O template usado nas rodadas (`labs/lab-02/diagnostico-jdbc/`) é removido do PR. Ele continua recuperável pelo commit `42f161f`.

## Alternativas rejeitadas
- Manter a retirada do ADR-0012: a evidência mostra que a prática funciona com o driver padrão, e a retirada deixaria as skills 2.2.5 e 1.2.2 sem prática.
- Colocar o banco no `stack.yaml` do módulo: todo o módulo passaria a cobrar por hora, mesmo para quem não faz a prática opcional.
- Ensinar o driver próprio: exige permissões amplas, endpoint de interface do Glue e um bucket para o JAR, sem ganho para o objetivo da prática.
- Repetir o teste com Aurora para fechar a causa original: o custo e o tempo não mudam o que a prática ensina, e a configuração publicada já tem evidência própria.
- Manter o template de diagnóstico no repositório: ele não faz parte do conteúdo do módulo, e o histórico guarda o arquivo.

## Consequências
- O Módulo 02 volta a ter uma prática opcional de catalogação de banco relacional, com erros comuns baseados em mensagens reais da conta.
- A causa do defeito original continua sem confirmação. Se alguém repetir o cenário com Aurora PostgreSQL Serverless v2 e a falha aparecer, esse é o primeiro dado novo e deve ser registrado em um ADR novo.
- Nenhum texto do step 13 depende do `Test connection` do console, porque ele não foi exercitado. A primeira checagem do passo é a execução do crawler e a leitura de `LastCrawl.ErrorMessage`.
- A prática depende do comportamento do Glue e do RDS na data do teste. Mudanças dos serviços podem exigir novo teste na conta.
