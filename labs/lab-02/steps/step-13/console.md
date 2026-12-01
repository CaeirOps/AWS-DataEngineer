## Passos no console

### 1. Implante a stack opcional

1. Abra o [console do AWS CloudFormation](https://console.aws.amazon.com/cloudformation/) e confira a Region no canto superior direito.
2. Clique em **Create stack** e em **With new resources (standard)**.
3. Em **Specify template**, escolha **Upload a template file** e envie o arquivo `labs/lab-02/cloudformation/jdbc-opcional.yaml` do repositório. Clique em **Next**.
4. Em **Stack name**, digite exatamente `workshop-lab-02-jdbc`. Deixe o parâmetro `PostgresVersion` como está e clique em **Next**.
5. Em **Tags**, adicione `Project` = `aws-data-engineer-workshop` e `Lab` = `lab-02`. Clique em **Next**.
6. Marque **I acknowledge that AWS CloudFormation might create IAM resources**, clique em **Next** e em **Submit**.
7. Espere o status **CREATE_COMPLETE**. A criação do banco leva em geral de 10 a 15 minutos.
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
4. Em **Name**, digite exatamente `workshop-lab-02-jdbc-conexao` e conclua com **Create connection**.

> [!WARNING] Não digite usuário e senha na conexão. A senha fica no secret gerenciado pelo RDS, e o Glue a lê de lá em cada execução.

### 3. Crie e execute o crawler

1. Em **Data Catalog**, abra **Crawlers** e clique em **Create crawler**.
2. **Set crawler properties:** em **Name**, digite `workshop-lab-02-jdbc-banco` e clique em **Next**.
3. **Choose data sources and classifiers:** em **Is your data already mapped to Glue tables?**, escolha **Not yet** e clique em **Add a data source**:
   - **Data source:** **JDBC**
   - **Connection:** `workshop-lab-02-jdbc-conexao`
   - **Include path:** `anycompany/public/%`
   - Clique em **Add a JDBC data source** e depois em **Next**.
4. **Configure security settings:** em **Existing IAM role**, escolha a role da saída `CrawlerRoleArn` e clique em **Next**.
5. **Set output and scheduling:** em **Target database**, escolha `workshop-lab-02-jdbc-catalogo`. Em **Crawler schedule**, deixe **On demand**. Clique em **Next** e em **Create crawler**.
6. Na página do crawler, clique em **Run crawler**. A execução leva alguns minutos. Espere o **State** voltar para **Ready** e confira o **Last run** com o status **Succeeded**.
7. Em **Data Catalog > Databases**, abra `workshop-lab-02-jdbc-catalogo` e a tabela `anycompany_public_pedidos_ficticios`. Clique em **Validar**.

## O que explorar nesta tela

- Na tabela, veja o **Schema**: os tipos que o crawler leu do PostgreSQL e a `classification` `postgresql` em **Advanced properties**. Os dados continuam no banco: o catálogo guarda só o esquema.
- Na página do crawler, abra **Crawler runs** e veja que a execução criou uma tabela, e o link para os logs no CloudWatch.

## Limpeza

1. No CloudFormation, selecione a stack `workshop-lab-02-jdbc` e clique em **Delete**. Antes de remover o database, a subnet e o security group, a stack apaga o crawler, a conexão e as tabelas que você criou.
2. Espere o status **DELETE_COMPLETE**. A exclusão do banco leva alguns minutos.
3. Confira que não sobrou nada:
   - **RDS > Databases:** nenhuma instância `workshop-lab-02-jdbc-pg`.
   - **VPC > Endpoints:** nenhum endpoint da VPC `workshop-lab-02-jdbc-vpc`.
   - **Secrets Manager:** nenhum secret `rds!db-...` do banco que você apagou.
   - **Glue > Crawlers e Connections:** nenhum item `workshop-lab-02-jdbc-*`.

## Erros comuns

- **O crawler falha sem chegar ao banco.** Abra a página do crawler, **Crawler runs**, e leia a mensagem de erro da execução. Confira se o security group da conexão tem uma regra de entrada, para todas as portas TCP, com origem o próprio security group. O Glue exige essa regra. A stack já cria a regra: o erro aparece quando a conexão usa outro security group.
- **`VPC S3 endpoint validation failed`.** A subnet da conexão não tem um gateway endpoint do S3 nem uma rota por NAT gateway. O crawler falha antes de tentar o banco. Use a subnet da saída `SubnetId`, que está associada à tabela de rotas com o gateway endpoint.
