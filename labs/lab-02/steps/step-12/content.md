# Conexões e fontes JDBC

Nem todo dado está no S3. Muitos ficam em bancos relacionais, como o Amazon RDS, o Amazon Aurora e o Amazon Redshift. Para catalogá-los, ou para o AWS Glue lê-los em um job, é preciso uma **conexão**.

## JDBC e ODBC

| | JDBC | ODBC |
|---|---|---|
| O que é | API padrão para aplicações Java acessarem bancos de dados | API padrão, independente de linguagem, para ferramentas como Excel e BI |
| Onde aparece na AWS | Glue (jobs e crawlers), EMR, Spark | Ferramentas de BI e clientes SQL que se conectam ao Athena ou ao Redshift |
| Informa | URL (`jdbc:postgresql://host:5432/banco`), usuário e senha, driver | Nome da fonte (DSN) e driver |

## Conexão do AWS Glue

Uma **conexão do Glue** guarda como alcançar uma fonte ou um destino:

- **URL JDBC**, ou o endpoint da fonte;
- **Credenciais**: use o **AWS Secrets Manager** e referencie o secret na conexão. Não escreva a senha na conexão nem no código;
- **Rede**: a VPC, a subnet e os security groups usados para chegar ao banco. O Glue cria uma interface de rede nessa subnet.

![Conexão do Glue até um banco em uma subnet privada](assets/conexao-jdbc.svg)

### Regras de rede

- O banco costuma estar em uma **subnet privada**. Os crawlers e jobs rodam na VPC do Glue por meio da interface de rede criada na subnet que você escolheu.
- O security group da conexão precisa permitir **todo o tráfego de entrada dele mesmo** (uma regra que referencia o próprio security group), e o security group do banco precisa permitir a porta do banco a partir do security group do Glue.
- A subnet da conexão precisa de um **gateway endpoint do S3** ou de uma rota por NAT gateway. Sem isso, o crawler falha antes de tentar o banco, com a mensagem `VPC S3 endpoint validation failed ... Could not find S3 endpoint or NAT gateway`. O gateway endpoint do S3 não tem custo.

> [!EXAM] Catalogar ou ler um banco em uma subnet privada exige uma conexão do Glue com a VPC, a subnet e o security group corretos. Falhas de conexão costumam ser de rede (security group ou rota), não do crawler.

## Crawler JDBC

Um crawler com alvo JDBC percorre o banco pela conexão, lê o esquema (tabelas, colunas e tipos) e cria as tabelas no Data Catalog. O caminho do alvo segue o padrão `banco/esquema/tabela`, e aceita `%` como curinga.

- A tabela catalogada aponta para o banco: os **dados continuam no banco**, e o catálogo só guarda o esquema.
- Para analisar esses dados com Athena ou Spark em larga escala, o caminho usual é copiá-los para o S3 com um job do Glue ou com o AWS DMS (Módulo 09).

> [!TIP] Se o crawler falhar, leia a mensagem completa da última execução (`aws glue get-crawler --name <crawler> --query Crawler.LastCrawl.ErrorMessage`): ela costuma dizer se o problema é o security group, a rota para o S3 ou a permissão da role. Para provar o caminho de rede entre a conexão e o banco, use o Reachability Analyzer da VPC ou o runbook `AWSSupport-TroubleshootGlueConnection` do AWS Systems Manager.

> [!WARNING] Um crawler JDBC lê o catálogo do banco (esquema), mas faz uma amostragem leve. Mesmo assim, rode-o fora do horário de pico e com um usuário somente leitura.

> [!TIP] Quer ver isso funcionando? O step 13 é uma prática opcional que cria um banco PostgreSQL em uma subnet privada, a conexão JDBC e o crawler. Ela tem custo por hora: leia o aviso de custo do step antes de começar.

## Outras formas de conectar

- **Conectores do AWS Glue** para fontes de terceiros (Snowflake, BigQuery, Salesforce e outras) e conectores do **Amazon AppFlow** para aplicações SaaS.
- **AWS DMS** para replicar bancos para o S3 de forma contínua (Módulo 09).
- **Federated queries** do Athena, que consultam bancos relacionais e outras fontes com conectores em funções Lambda, sem copiar os dados (Módulo 03).
