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

Três falhas (duas na criação do crawler e uma na execução), cada uma com uma mensagem diferente, e uma quarta tentativa com sucesso depois das correções.

1. Criação do crawler (`CrawlerProprio`), stack `diagnostico-jdbc`, `ResourceStatusReason`: `Unable to verify S3 permissions for s3:PutObject on path s3://<bucket>/drivers/postgresql-42.7.4.jar ... not authorized to perform: s3:PutObject on resource: arn:aws:s3:::<bucket>/drivers/_crawler/<id>`.
2. Criação do crawler, stack `b`, depois de conceder `s3:PutObject`: `Unable to verify S3 permissions for s3:ListBuckets and s3:ListObjects ... not authorized to perform: s3:ListBucket`.
3. Execução do crawler, stack `c`, depois de conceder `s3:ListBucket` e `s3:PutObject`: `LastCrawl.Status` = `FAILED`, `LastCrawl.ErrorMessage` = `Crawler service is not granted iam permissions required Please provide the necessary policies for AWS Glue Jobs`. A documentação do Glue explica que o crawler com driver próprio roda como um job do Glue e pede `glue:CreateJob`, `glue:DeleteJob`, `glue:GetJob`, `glue:GetJobRun`, `glue:StartJobRun`, `iam:PassRole` e acesso do S3 às pastas `_crawler` e `_glue_job_crawler`, além do endpoint de interface do Glue na VPC.
4. (Sucesso, não é falha.) Depois de conceder essas permissões e criar o endpoint de interface do Glue (atualização da stack `c`): `LastCrawl.Status` = `SUCCEEDED`, `StartTime` 19:54:43, e a tabela `proprio_diagdb_public_pedidos_ficticios` apareceu no database.

Conclusão: o driver próprio funciona, mas exige muito mais permissão do que o driver padrão. A mensagem `JDBC connection not found` do teste anterior não foi reproduzida em nenhuma tentativa. As falhas desta rodada vieram de permissões da role do crawler, não de rede nem de senha.

## Causa do defeito original

- **Confirmado:** a configuração RDS for PostgreSQL com driver padrão funciona com `scram-sha-256` e com `md5`, com rede provada. O driver próprio funciona com a role completa.
- **Não confirmado:** por que o teste de 22 de novembro falhou com `Test connection failed` (driver padrão) e `JDBC connection not found` (driver próprio). Nenhum dado desta tentativa reproduz essas duas mensagens. Diferenças do teste original que podem explicar, sem prova: Aurora PostgreSQL Serverless v2 no lugar de RDS for PostgreSQL, e a role do crawler do módulo (privilégio mínimo para o S3, sem conexão, secret nem rede). O Aurora não foi testado nesta tentativa porque a autorização cobre só RDS for PostgreSQL. Próximo passo para fechar a dúvida: repetir a rodada 0 com Aurora PostgreSQL Serverless v2, com nova autorização.
- A função `Test connection` do console não foi exercitada: a API `glue:TestConnection` recusa conexões JDBC sem o modelo "Unified Connections" (`ValidationException: This operation is only supported for the Unified Connections`). O passo 12 do módulo recomenda `Test connection` como primeira checagem. Isso precisa ser conferido na prática antes de manter a recomendação.

## Teste do step-13 na conta (trilha CLI), stack `workshop-lab-02-jdbc`

Stack criada às 20:16:46 e `CREATE_COMPLETE` às 20:29 (cerca de 12 minutos). Comandos do `cli.md` executados sem mudança (nesta execução a stack foi criada com `--disable-rollback`, para preservar evidência em caso de falha; o `cli.md` não usa essa opção).

- **Antes de criar a conexão:** o validador do repositório (`app/validators/lab02.py`, step-13) com sessão boto3 real retornou `passed=False`, mensagem `A conexão workshop-lab-02-jdbc-conexao não existe.`
- **Com conexão e crawler criados, antes de executar:** `passed=False`, `O crawler existe, mas ainda não terminou uma execução com sucesso.`
- **Execução do crawler** `workshop-lab-02-jdbc-banco` (iniciada às 20:29): `LastCrawl.Status` = `SUCCEEDED`, `LastCrawl.ErrorMessage` = `None`, cerca de 4 a 5 minutos entre `start-crawler` e `State` = `READY`. Tabela `anycompany_public_pedidos_ficticios`: colunas `valor decimal(10,2)`, `id_pedido int`, `id_loja string`, `status string`, `Parameters.classification` = `postgresql`. Saída `AuthMethod` da stack = `scram-sha-256`.
- **Depois:** validador `passed=True`, `Tabela anycompany_public_pedidos_ficticios catalogada pelo crawler JDBC, com as colunas do banco e a classificação postgresql.`
- **Erro de propósito 1 (security group sem autorreferência):** conexão atualizada para o security group do banco (`update-connection`). `LastCrawl.Status` = `FAILED` e `LastCrawl.ErrorMessage` = `At least one security group must open all ingress ports.To limit traffic, the source security group in your inbound rule can be restricted to the same security group (Service: AWSGlueJobExecutor; Status Code: 400; Error Code: InvalidInputException; ...)`. O crawler falhou em menos de 1 minuto. Validador: `A conexão precisa usar o security group da saída GlueSecurityGroup da stack.` Depois de restaurar o security group, nova execução com `LastCrawl.Status` = `SUCCEEDED`.
- **Erro de propósito 2 (outro nome de conexão):** `aws glue create-crawler` com a conexão `workshop-lab-02-jdbc-erro` retornou `InvalidInputException: Unable to retrieve jdbc connection`. No CloudTrail (`GetConnection`, 20:29:41 e 20:29:57), `errorCode` = `AccessDenied`, com a mensagem de que a role do crawler da stack não pode executar `glue:GetConnection` em `connection/workshop-lab-02-jdbc-erro`, porque nenhuma política de identidade permite. A role só lê a conexão `workshop-lab-02-jdbc-conexao`.
- **Exclusão da stack** (relato do arquiteto, registrada a partir da conferência na conta, sem ID de conta nem ARN): a exclusão levou cerca de 29 minutos no total. A função de carga em VPC levou cerca de 19 minutos para liberar as interfaces de rede (a chamada `ec2:DeleteNetworkInterface` da role dessa função só funcionou às 20:58, depois de erros `currently in use`). O banco levou cerca de 1,5 minuto para excluir.
- **Achado da exclusão:** depois disso, `GlueSecurityGroup` e `SubnetA` ficaram em `DELETE_IN_PROGRESS`. Restaram 4 interfaces de rede do Glue, uma por execução do crawler, com `Description` = `Attached to Glue using role: <ARN da role do crawler>` e `Status` = `available`, na subnet da conexão. O CloudTrail não mostra `DeleteNetworkInterface` feito pelo Glue nem pela role do crawler. O arquiteto apagou as 4 com `aws ec2 delete-network-interface` e a stack passou a `DELETE_COMPLETE` em menos de 1 minuto. Nos testes anteriores do diagnóstico, as stacks demoraram cerca de 35 minutos para excluir. Não está confirmado se o Glue apaga essas interfaces sozinho depois de um tempo. A primeira versão da função de limpeza não existia nessa execução; ela foi exercitada na segunda (seção abaixo).
- **Não testado:** a trilha Console, o botão `Test connection` do console e os rótulos do `console.md`.

Observação sobre o defeito original: o erro 2 mostra um caminho em que a falta de `glue:GetConnection` na role do crawler produz uma mensagem de conexão não encontrada. A mensagem registrada em 22 de novembro foi `JDBC connection not found` (outra redação), então isto não confirma a causa original. Fica como hipótese.

## Segunda execução do step-13 (template com a primeira versão da função de limpeza)

Medições do arquiteto na conta, Region `us-east-1`, sem ID de conta nem ARN.

- **Criação:** stack criada às 21:13:45 e `CREATE_COMPLETE` às 21:27 (cerca de 13 a 14 minutos).
- **Crawler:** 1 execução, terminada às 21:33. Logo depois, as 4 ENIs do Glue (`Description` = `Attached to Glue using role: <role do crawler>`) estavam `in-use`/attached.
- **Exclusão:** pedida às 21:31:33, com o crawler ainda em `STOPPING`. A função de limpeza (espera de 2 minutos) rodou por cerca de 2 minutos, viu as ENIs `in-use` e não apagou nenhuma.
- **Liberação pelo Glue:** às 21:38:40, três ENIs estavam `available`. Às 21:39:50, as 4 estavam `available`. Ou seja, o Glue solta as ENIs de 5 a 8 minutos depois do fim da execução do crawler e não as apaga: elas ficam `available` na subnet e seguram a subnet e o security group.
- **Primeira execução, para comparação:** as ENIs ficaram `available` e a stack só terminou depois que foram apagadas à mão.
- **Função de carga em VPC:** cerca de 19 minutos para liberar as ENIs na exclusão da primeira execução. O banco levou cerca de 1,5 minuto.
- **Decisão:** a função de limpeza passou a esperar até cerca de 13 minutos, com consulta a cada 15 segundos, e apaga cada ENI da stack quando ela fica `available`. Testes unitários com boto3 e relógio simulados cobrem o laço.
- **Resultado:** ver a seção seguinte (terceira execução).

## Terceira execução do step-13 (template com a função de limpeza de espera longa)

Medições do arquiteto na conta, Region `us-east-1`, 1 de dezembro de 2026, sem ID de conta nem ARN.

- **Criação:** stack criada às 22:00:59 e `CREATE_COMPLETE` antes das 22:12 (cerca de 11 minutos: menos de 11 minutos e 1 segundo). Conexão e crawler criados pelos comandos do `cli.md`.
- **Crawler:** terminou por volta das 22:17, `LastCrawl.Status` = `SUCCEEDED`. Validador do repositório com sessão real: `passed=True`.
- **Exclusão:** `delete-stack` pedido às 22:17:50, com as 4 ENIs do Glue (`Description` = `Attached to Glue using role: <role do crawler>`) ainda `in-use`.
- **CloudTrail (`DeleteNetworkInterface`):** às 22:22:33, 22:22:38 e 22:22:46, a sessão `GlueJobRunnerSession` da role do crawler tentou apagar 3 ENIs e recebeu `Client.InvalidParameterValue` (`Network interface ... is currently in use`). Às 22:22:59 (2 eventos) e 22:23:15, a role de limpeza da stack (função `workshop-lab-02-jdbc-limpeza`) apagou 3 ENIs com sucesso. A quarta ENI (`eni-003c5a7d169b34693`) também foi apagada pela role de limpeza, às 22:24:31; a tentativa da sessão do Glue às 22:24:16 falhou com `currently in use`. Assim, a role de limpeza apagou as 4 (22:22:59 duas, 22:23:15 e 22:24:31). Às 22:24:26, 22:24:40 e 22:24:41 a sessão do Glue recebeu `InvalidNetworkInterfaceID.NotFound` nas outras três, já apagadas. A condição `ec2:Subnet` da política funcionou numa chamada real.
- **Fim da exclusão:** `DescribeStacks` retornou "does not exist" às 22:40, cerca de 22 a 23 minutos depois do pedido, sem nenhuma ação manual. As streams do grupo `/aws-glue/crawlers` do crawler da stack foram removidas pela função de limpeza.
- **Comparação:** nas duas execuções anteriores (versões sem espera longa), as 4 ENIs ficaram `available` e seguraram o security group e a subnet até serem apagadas à mão. Tempos de criação: 12 minutos (primeira), 13 a 14 (segunda) e cerca de 11 (terceira).

### Conferência de sobras na us-east-1 (depois da terceira exclusão)

Feita com o script `sweep.sh` do arquiteto (AWS CLI v2 com paginação automática, sem `--no-paginate`). Só a `us-east-1` foi conferida: a stack tem uma Rule que só permite essa Region, a autorização cobre só ela e não há replicação.

Escopos conferidos e resultado:

- CloudFormation: nenhuma stack fora de `DELETE_COMPLETE`.
- RDS: instâncias, snapshots, backups automáticos, parameter groups e subnet groups: vazios.
- Secrets Manager, incluindo agendados para exclusão: vazio.
- VPCs, subnets, security groups e route tables não padrão: vazio.
- VPC endpoints e ENIs: vazio.
- Flow Logs e Reachability Analyzer (paths e analyses): vazio.
- Glue: conexões, crawlers e jobs vazios; databases só `default`.
- Lambda: vazio.
- S3: nenhum bucket.
- Grupos de log: só `/aws-glue/crawlers` (compartilhado), com 0 streams depois que o arquiteto apagou as 3 streams dos crawlers do diagnóstico.
- IAM roles com `jdbc`, `diagnostico` ou `workshop` no nome: vazio.
- Automações do SSM em andamento: nenhuma.
- Alarmes do CloudWatch: nenhum.

Observações:

- A API de tags (`resourcegroupstaggingapi`) ainda listava 14 itens (`vpce-*` e `subnet-*`) com as tags `Project`, `Lab` e `Diagnostico`. Cada um foi consultado direto (`describe-vpc-endpoints` e `describe-subnets`) e retornou `NotFound`. O índice de tags está atrasado e esses recursos não existem.
- O log group deixado pela automação `AWSSupport-TroubleshootGlueConnection` foi apagado pelo arquiteto às 21:18.

Resultado: zero sobras na `us-east-1` nos escopos acima.

## Custo e limpeza

A conferência de sobras está na seção da terceira execução, acima. Custo: estimativa de poucos dólares, abaixo do teto autorizado. O valor exato não foi medido (o Cost Explorer não foi consultado).
