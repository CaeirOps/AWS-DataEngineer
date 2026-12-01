# Evidência do diagnóstico JDBC (issue #20), segunda tentativa

Este arquivo registra o que os dados da conta mostraram. Não contém credenciais, ID de conta, ARN real nem nome de profile. Horários em UTC, 1 de dezembro de 2026, Region us-east-1. O template usado (`diagnostico.yaml`, removido do PR e recuperável pelo commit `42f161f`) tinha RDS for PostgreSQL 16.13 (`db.t4g.micro`, sem Multi-AZ, sem acesso público, criptografado) e secret gerenciado pelo RDS.

## Cronologia das stacks

| Stack | Criada | Resultado |
|---|---|---|
| `diagnostico-jdbc` | 19:11:41 | `CREATE_FAILED` às 19:19:24 no recurso `CrawlerProprio` (rodada 3). Excluída. |
| `diagnostico-jdbc-b` | 19:23:47 | `CREATE_FAILED` no recurso `CrawlerProprio` de novo. Usada só para uma prévia da rodada 0 (dados carregados invocando a função de carga à mão). Excluída. |
| `diagnostico-jdbc-c` | 19:32:45 | `CREATE_COMPLETE` às 19:45. Rodadas 0 a 3 executadas, com duas atualizações de stack. Exclusão iniciada às 20:07. |

Vida máxima de cada stack: menos de 1 hora, abaixo do limite de 2 horas. A exclusão foi iniciada com todas as rodadas concluídas.

## Rodada 0 (linha de base): scram-sha-256, driver padrão

- Stack `c`, `PasswordEncryption=scram-sha-256`. Saída `AuthMethod` da função de carga: `scram-sha-256` (o servidor pediu SCRAM na reconexão de dentro da VPC).
- Registro: `get-crawler` do crawler padrão, campo `LastCrawl.Status` = `SUCCEEDED`, `StartTime` 19:45:07.
- `get-crawler-metrics`: `TablesCreated` = 1, `LastRuntimeSeconds` = 183.067.
- Tabela no Data Catalog: `padrao_diagdb_public_pedidos_ficticios`, `Parameters.classification` = `postgresql`, colunas `valor`, `id_pedido`, `id_loja`, `status`.
- Na stack `b` (prévia, antes de `c`): mesmo resultado, `TablesCreated` = 1 e `INFO : Created table padrao_diagdb_public_pedidos_ficticios`.

Conclusão: com RDS for PostgreSQL 16, `scram-sha-256` e o driver padrão do crawler, a catalogação funciona. A hipótese 1 (driver padrão sem suporte a `scram-sha-256`) está refutada nesta configuração.

## Rodada 1 (rede)

- `AWSSupport-TroubleshootGlueConnection` (execução `0e29396c-8048-437d-84dd-0ea52403ef39`), passo `RunSourceToTargetCheck`, `Status` = `Success`. Saída: `path_found` = `true` e `explanations` = `{}` da ENI de origem do Glue até as duas ENIs de destino da subnet. O passo final `GenerateReport` ainda estava pendente quando a stack foi excluída, então o relatório final do documento não foi lido. A prova de rede usada é a saída do passo `RunSourceToTargetCheck`.
- Flow Logs da VPC (grupo `/diagnostico/diagnostico-jdbc-c/flow-logs`), filtro pela porta 5432, lido na stack `c` antes da exclusão: 26 registros, todos `ACCEPT OK`, nenhum `REJECT`. O filtro não separava a origem. Um dos registros vem da ENI da função de carga (`AWS Lambda VPC ENI-diagnostico-jdbc-c-carga`) e não está provado que os demais sejam do Glue. Por isso os Flow Logs sozinhos não provam o caminho do Glue. Quem prova é o `RunSourceToTargetCheck` acima e o próprio sucesso do crawler (a ENI do Glue só chega ao banco se a porta 5432 está alcançável). O grupo de logs foi excluído com a stack antes de uma releitura por ENI do Glue. Na próxima execução, filtrar pelas ENIs com descrição `Attached to Glue using role`.

Conclusão: a rede entre a ENI do Glue e a porta 5432 está provada nesta configuração. A hipótese 2 (rede) está refutada para este desenho.

## Rodada 2 (autenticação): md5, driver padrão

- Atualização da stack `c` só com `PasswordEncryption=md5`. Saída `AuthMethod` passou a `md5`.
- Crawler padrão executado depois de apagar a tabela. Registro do crawler: `INFO : Created table padrao_diagdb_public_pedidos_ficticios` e `Run Summary For TABLE: ADD: 1`. `get-crawler-metrics`: `TablesCreated` = 1.
- O campo `LastCrawl` do `get-crawler` ainda mostrava a execução anterior quando a stack foi excluída (o crawler seguia em `STOPPING`). A conclusão vem do registro do crawler e das métricas.

Conclusão: `md5` também funciona com o driver padrão. O método de senha não é a causa nesta configuração.

## Rodada 3 (driver próprio)

Quatro falhas seguidas, cada uma com uma mensagem diferente, e uma execução com sucesso depois das correções.

1. Criação do crawler (`CrawlerProprio`), stack `diagnostico-jdbc`, `ResourceStatusReason`: `Unable to verify S3 permissions for s3:PutObject on path s3://<bucket>/drivers/postgresql-42.7.4.jar ... not authorized to perform: s3:PutObject on resource: arn:aws:s3:::<bucket>/drivers/_crawler/<id>`.
2. Criação do crawler, stack `b`, depois de conceder `s3:PutObject`: `Unable to verify S3 permissions for s3:ListBuckets and s3:ListObjects ... not authorized to perform: s3:ListBucket`.
3. Execução do crawler, stack `c`, depois de conceder `s3:ListBucket` e `s3:PutObject`: `LastCrawl.Status` = `FAILED`, `LastCrawl.ErrorMessage` = `Crawler service is not granted iam permissions required Please provide the necessary policies for AWS Glue Jobs`. A documentação do Glue explica que o crawler com driver próprio roda como um job do Glue e pede `glue:CreateJob`, `glue:DeleteJob`, `glue:GetJob`, `glue:GetJobRun`, `glue:StartJobRun`, `iam:PassRole` e acesso do S3 às pastas `_crawler` e `_glue_job_crawler`, além do endpoint de interface do Glue na VPC.
4. Depois de conceder essas permissões e criar o endpoint de interface do Glue (atualização da stack `c`): `LastCrawl.Status` = `SUCCEEDED`, `StartTime` 19:54:43, e a tabela `proprio_diagdb_public_pedidos_ficticios` apareceu no database.

Conclusão: o driver próprio funciona, mas exige muito mais permissão do que o driver padrão. A mensagem `JDBC connection not found` do teste anterior não foi reproduzida em nenhuma tentativa. As falhas desta rodada vieram de permissões da role do crawler, não de rede nem de senha.

## Causa do defeito original

- **Confirmado:** a configuração RDS for PostgreSQL com driver padrão funciona com `scram-sha-256` e com `md5`, com rede provada. O driver próprio funciona com a role completa.
- **Não confirmado:** por que o teste de 22 de novembro falhou com `Test connection failed` (driver padrão) e `JDBC connection not found` (driver próprio). Nenhum dado desta tentativa reproduz essas duas mensagens. Diferenças do teste original que podem explicar, sem prova: Aurora PostgreSQL Serverless v2 no lugar de RDS for PostgreSQL, e a role do crawler do módulo (privilégio mínimo para o S3, sem conexão, secret nem rede). O Aurora não foi testado nesta tentativa porque a autorização cobre só RDS for PostgreSQL. Próximo passo para fechar a dúvida: repetir a rodada 0 com Aurora PostgreSQL Serverless v2, com nova autorização.
- A função `Test connection` do console não foi exercitada: a API `glue:TestConnection` recusa conexões JDBC sem o modelo "Unified Connections" (`ValidationException: This operation is only supported for the Unified Connections`). O passo 12 do módulo recomenda `Test connection` como primeira checagem. Isso precisa ser conferido na prática antes de manter a recomendação.

## Custo e limpeza

Veja `notas-de-passagem.md` (seção da segunda tentativa) para o custo estimado e o resultado da conferência de sobras.
