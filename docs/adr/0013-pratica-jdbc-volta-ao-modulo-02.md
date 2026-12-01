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
- **Rodada 3 (driver próprio):** funcionou na quarta tentativa, depois de três falhas: duas na criação do crawler, por falta de `s3:PutObject` e de `s3:ListBucket` (as únicas ações de S3 que apareceram em mensagens de erro), e uma na execução, com `Crawler service is not granted iam permissions required Please provide the necessary policies for AWS Glue Jobs` (`LastCrawl.ErrorMessage`). Na quarta tentativa foram concedidos, além dessas duas, `s3:GetObject` e `s3:DeleteObject` nas pastas `_crawler` e `_glue_job_crawler` ao lado do JAR, `glue:CreateJob`, `glue:DeleteJob`, `glue:GetJob`, `glue:GetJobRun`, `glue:StartJobRun` e `iam:PassRole`. Essas ações vêm da documentação do Glue e dessa última mensagem, não de um erro individual cada uma. O endpoint de interface do Glue na VPC, também criado antes do sucesso, veio da documentação e não de uma mensagem de erro, e não é permissão da role.

A prática do step 13 foi então escrita e testada na conta pela trilha CLI. Os campos, valores e horários estão na seção "Teste do step-13 na conta" do mesmo `evidencia-diagnostico.md`. A stack ficou pronta em cerca de 12 minutos na primeira execução (20:16:46 a 20:29), em cerca de 13 a 14 na segunda (21:13:45 a 21:27) e em cerca de 11 na terceira (menos de 11 minutos e 1 segundo, de 22:00:59 até antes das 22:12), e o crawler terminou em cerca de 4 a 5 minutos (`LastCrawl.Status` = `SUCCEEDED`, `LastCrawl.ErrorMessage` = `None`). O validador do repositório retornou `passed=False` antes do crawler e `passed=True` depois. Dois erros provocados de propósito deram mensagens que o passo documenta:

- security group sem regra de autorreferência: `LastCrawl.ErrorMessage` = `At least one security group must open all ingress ports...`;
- nome de conexão diferente do esperado pela role: `Unable to retrieve jdbc connection`, com `AccessDenied` de `glue:GetConnection` no CloudTrail.

A exclusão da stack levou cerca de 29 minutos: cerca de 19 para a função de carga em VPC liberar as interfaces de rede e cerca de 1,5 para o banco. Depois, a exclusão ficou parada em `GlueSecurityGroup` e `SubnetA`, porque restaram 4 interfaces de rede do Glue (uma por execução do crawler, `Description` = `Attached to Glue using role: <ARN da role do crawler>`, `Status` = `available`), e o CloudTrail não mostra nenhuma exclusão feita pelo Glue. Na segunda execução, a primeira versão da função de limpeza foi exercitada e não bastou: ela esperava 2 minutos e as 4 interfaces ainda estavam `in-use` (o crawler terminou às 21:33, a exclusão foi pedida às 21:31:33). O Glue as soltou de 5 a 8 minutos depois do fim da execução do crawler (3 `available` às 21:38:40, as 4 às 21:39:50) e não as apagou. A versão atual espera até cerca de 13 minutos, consulta a cada 15 segundos e apaga cada interface da stack quando ela fica `available`. Na terceira execução, com essa versão, a exclusão foi pedida às 22:17:50, com as 4 interfaces ainda `in-use`. A função de limpeza apagou 3 interfaces às 22:22:59 (2 eventos) e 22:23:15, a quarta já não existia às 22:24, e a stack terminou de excluir sozinha por volta das 22:40, cerca de 22 a 23 minutos depois do pedido, sem ação manual. O CloudTrail registra três tentativas de `DeleteNetworkInterface` da sessão da role do crawler às 22:22:33, 22:22:38 e 22:22:46, recusadas com `Client.InvalidParameterValue` (interface em uso), e as exclusões bem-sucedidas feitas pela role da função de limpeza. Isso confirma a política `ec2:DeleteNetworkInterface` com a condição `ec2:Subnet` numa chamada real. O step 13 mantém o guia para a exclusão parada (por exemplo, quando o crawler termina perto do pedido de exclusão e a função não consegue esperar), com o comando manual para as interfaces `available` e o limite de 40 minutos.

### O que não está confirmado
- **A causa do defeito original.** Nenhum dado desta tentativa reproduz `Test connection failed` nem `JDBC connection not found`. Hipóteses sem prova: Aurora PostgreSQL Serverless v2 no lugar de RDS for PostgreSQL, role do crawler sem `glue:GetConnection` (o erro provocado acima tem mecanismo parecido, mas outra mensagem) e permissões do driver próprio.
- **Aurora PostgreSQL Serverless v2.** Não foi testado nesta tentativa.
- **O botão `Test connection` do console.** Não foi exercitado. A API `glue:TestConnection` recusa conexões JDBC fora do modelo "Unified Connections" (`ValidationException`).
- **Se a função de limpeza sempre basta.** Ela esperou e apagou as 4 interfaces numa única execução de teste (a terceira). Ela espera no máximo cerca de 13 minutos: se o Glue soltar as interfaces depois disso, a exclusão pode parar, e o guia do step 13 cobre esse caso. Nas duas execuções anteriores, sem a espera longa, as interfaces ficaram `available` e seguraram a subnet e o security group até serem apagadas à mão.
- **Os rótulos do console** descritos no `console.md` do step 13 não foram conferidos no console.

## Decisão
Devolver ao Módulo 02 a prática opcional de crawler JDBC, como o step 13, no padrão do [ADR-0011](0011-padrao-de-modulo-com-pratica.md):

- **Stack opcional separada.** O banco fica em `labs/lab-02/cloudformation/jdbc-opcional.yaml` (stack `workshop-lab-02-jdbc`). O `stack.yaml` do módulo continua sem banco e sem recurso cobrado por hora, e quem pula a prática não paga nada a mais.
- **Só o driver padrão do Glue.** Ele é a configuração validada. O driver próprio funciona, mas exige as permissões extras listadas acima e não entra na prática.
- **Verificação de TLS desligada na função de carga.** A função que cria os dados fictícios usa `CERT_NONE` e `check_hostname = False`. A escolha é deliberada: a função não tem o bundle de CA do RDS, a rede é privada e isolada (sem rota para a internet), os dados são fictícios e a stack é só de teste. Quem copiar o padrão para produção deve verificar o certificado. O tráfego do crawler até o banco não define `JDBC_ENFORCE_SSL` e nenhum dado lido mostra se ele é cifrado.
- **Usuário mestre no crawler.** O crawler lê o banco com o usuário mestre do secret gerenciado pelo RDS, contra a recomendação do step 12 (usuário somente leitura, com secret próprio). É uma escolha didática para manter a prática curta, e o step 13 avisa que em produção vale a recomendação do step 12.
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
