## Passos no console

### 1. Implante a stack opcional

1. Abra o [console do AWS CloudFormation](https://console.aws.amazon.com/cloudformation/) e confira a Region no canto superior direito.
2. Clique em **Create stack** e em **With new resources (standard)**.
3. Em **Specify template**, escolha **Upload a template file** e envie o arquivo `labs/lab-02/cloudformation/jdbc-opcional.yaml` do repositório. Clique em **Next**.
4. Em **Stack name**, digite exatamente `workshop-lab-02-jdbc`. Deixe o parâmetro `PostgresVersion` como está e clique em **Next**.
5. Em **Tags**, adicione `Project` = `aws-data-engineer-workshop` e `Lab` = `lab-02`. Clique em **Next**.
6. Marque **I acknowledge that AWS CloudFormation might create IAM resources**, clique em **Next** e em **Submit**.
7. Espere o status **CREATE_COMPLETE**. A criação da stack leva cerca de 11 a 14 minutos, quase todo o tempo no banco.
8. Abra a aba **Outputs** e deixe-a à mão. Você vai copiar `JdbcUrl`, `SecretArn`, `SubnetId`, `GlueSecurityGroupId`, `CrawlerRoleArn` e `GlueDatabaseName`.

### 2. Crie a conexão JDBC

1. Abra o [console do AWS Glue](https://console.aws.amazon.com/glue/). Em **Data Catalog**, abra **Connections** e clique em **Create connection**.
2. Em **Data sources**, escolha **JDBC** e clique em **Next**.
3. Preencha:
   - **JDBC URL:** o valor da saída `JdbcUrl`.
   - **Credential type:** **AWS Secrets Manager**, e em **Secret** escolha o secret cujo ARN é o da saída `SecretArn`.
   - **VPC:** a VPC `workshop-lab-02-jdbc-vpc`.
   - **Subnet:** a subnet da saída `SubnetId`.
   - **Security groups:** só o security group da saída `GlueSecurityGroupId`.
4. Em **Name**, digite exatamente `workshop-lab-02-jdbc-conexao`. Qualquer outro nome faz o crawler falhar, porque a role dele só pode ler essa conexão. Conclua com **Create connection**.

> [!WARNING] Não digite usuário e senha na conexão. A senha fica no secret gerenciado pelo RDS, e o Glue a lê de lá em cada execução.

### 3. Crie e execute o crawler

1. Em **Data Catalog**, abra **Crawlers** e clique em **Create crawler**.
2. **Set crawler properties:** em **Name**, digite exatamente `workshop-lab-02-jdbc-banco` e clique em **Next**.
3. **Choose data sources and classifiers:** em **Is your data already mapped to Glue tables?**, escolha **Not yet** e clique em **Add a data source**:
   - **Data source:** **JDBC**
   - **Connection:** `workshop-lab-02-jdbc-conexao`
   - **Include path:** `anycompany/public/%`
   - Clique em **Add a JDBC data source** e depois em **Next**.
4. **Configure security settings:** em **Existing IAM role**, escolha a role da saída `CrawlerRoleArn` e clique em **Next**.
5. **Set output and scheduling:** em **Target database**, escolha `workshop-lab-02-jdbc-catalogo`. Em **Crawler schedule**, deixe **On demand**. Clique em **Next** e em **Create crawler**.
6. Na página do crawler, clique em **Run crawler**. A execução leva cerca de 5 minutos. Espere o **State** voltar para **Ready** e confira o **Last run** com o status **Succeeded**.
7. Em **Data Catalog > Databases**, abra `workshop-lab-02-jdbc-catalogo` e a tabela `anycompany_public_pedidos_ficticios`. Clique em **Validar**.

> [!WARNING] O banco desta prática é de teste, com dados fictícios, e o crawler lê o banco com o usuário mestre do secret gerenciado pelo RDS, para manter a prática curta. Em produção, siga a recomendação do passo 12: um usuário somente leitura, com secret próprio.

## O que explorar nesta tela

- Na tabela, veja o **Schema**: os tipos que o crawler leu do PostgreSQL e a `classification` `postgresql` em **Advanced properties**. Os dados continuam no banco: o catálogo guarda só o esquema.
- Na página do crawler, abra **Crawler runs** e veja que a execução criou uma tabela, e o link para os logs no CloudWatch.

## Limpeza

1. No CloudFormation, selecione a stack `workshop-lab-02-jdbc` e clique em **Delete**. Antes de remover o database, a subnet e o security group, a stack apaga o crawler, a conexão e as tabelas que você criou. A função de limpeza também apaga as interfaces de rede que o Glue deixa na subnet, assim que elas ficam disponíveis (o Glue as solta de 5 a 8 minutos depois do fim da última execução do crawler), esperando até cerca de 13 minutos. Ela foi validada em uma execução completa; se não conseguir apagar as interfaces, vale o guia de exclusão parada em **Erros comuns**.
2. Espere o status **DELETE_COMPLETE**. A exclusão tem duas esperas, que correm em paralelo: as interfaces de rede da função de carga que roda na VPC (cerca de 19 minutos) e as do Glue. Na última execução de teste, a exclusão terminou sozinha em cerca de 22 a 23 minutos. Se ela passar de 40 minutos parada em `SubnetA` ou `GlueSecurityGroup`, veja **Erros comuns**.
3. Confira que não sobrou nada:
   - **RDS > Databases:** nenhuma instância `workshop-lab-02-jdbc-pg`.
   - **VPC > Endpoints:** nenhum endpoint da VPC `workshop-lab-02-jdbc-vpc`.
   - **Secrets Manager:** nenhum secret `rds!db-...` do banco que você apagou.
   - **Glue > Crawlers e Connections:** nenhum item `workshop-lab-02-jdbc-*`.

## Erros comuns

Em qualquer falha do crawler, abra a página dele, **Crawler runs**, e leia a mensagem de erro inteira da execução. O motivo vem no texto, e não só no status **Failed**.

- **`At least one security group must open all ingress ports.To limit traffic, the source security group in your inbound rule can be restricted to the same security group`.** A conexão aponta para um security group sem a regra de entrada, para todas as portas TCP, com origem o próprio security group. O Glue exige essa regra. Por exemplo, isso acontece se você escolher o security group do banco. Na conexão, use só o security group da saída `GlueSecurityGroupId`, que já tem a regra, e rode o crawler de novo.
- **`InvalidInputException: Unable to retrieve jdbc connection`.** O nome da conexão no crawler é diferente de `workshop-lab-02-jdbc-conexao`. A role do crawler segue o privilégio mínimo e só tem `glue:GetConnection` nessa conexão. Com outro nome, o acesso é negado e o Glue devolve esse erro genérico. Crie a conexão e o crawler com os nomes exatos do passo.
- **A exclusão da stack fica parada em `SubnetA` ou `GlueSecurityGroup` (`DELETE_IN_PROGRESS`).** Sobraram interfaces de rede que o Glue criou na subnet, uma por execução do crawler. Em **EC2 > Network interfaces**, filtre pela subnet da saída `SubnetId`, sem filtrar o **Status**. A **Description** delas é `Attached to Glue using role: <role do crawler>`. Se alguma estiver `In-use`, espere e atualize a lista: o Glue as solta sozinho depois do fim do crawler, e não desanexe à mão. As que estiverem `Available` e citarem a role da saída `CrawlerRoleArn`, selecione e use **Actions > Delete network interface**. A exclusão da stack segue sozinha em seguida.
- **`VPC S3 endpoint validation failed`.** A subnet da conexão não tem um gateway endpoint do S3 nem uma rota por NAT gateway. O crawler falha antes de tentar o banco. Use a subnet da saída `SubnetId`, que está associada à tabela de rotas com o gateway endpoint.
