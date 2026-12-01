# Catalogar um banco PostgreSQL com crawler JDBC (prática opcional)

Parte dos dados de pedidos da AnyCompany mora em um banco relacional, e o time de dados quer o esquema dele no Data Catalog sem copiar nada para o S3. Você vai implantar uma stack opcional com um banco RDS for PostgreSQL em uma subnet privada, criar a conexão JDBC do AWS Glue e um crawler, e catalogar a tabela `pedidos_ficticios`.

Esta prática é **opcional**: ela não bloqueia a conclusão do módulo e usa uma stack separada, `workshop-lab-02-jdbc`, que não faz parte do deploy do step 02.

| Campo | Valor |
|---|---|
| Stack opcional | `workshop-lab-02-jdbc` (template `labs/lab-02/cloudformation/jdbc-opcional.yaml`) |
| Conexão JDBC | `workshop-lab-02-jdbc-conexao` |
| Crawler | `workshop-lab-02-jdbc-banco` |
| Fonte do crawler | caminho `anycompany/public/%` na conexão |
| Database de destino | `workshop-lab-02-jdbc-catalogo` (criado pela stack) |
| Role do IAM | a da saída `CrawlerRoleArn` da stack |
| Agenda | Sob demanda |

> [!WARNING] Os nomes da conexão e do crawler precisam ser exatamente `workshop-lab-02-jdbc-conexao` e `workshop-lab-02-jdbc-banco`. A role do crawler tem privilégio mínimo e só pode ler a conexão `workshop-lab-02-jdbc-conexao`. Com outro nome, o crawler não consegue ler a conexão e o validador não encontra os recursos.

**Tempo esperado:** a criação da stack leva cerca de 11 a 14 minutos, a execução do crawler, cerca de 5 minutos, e a exclusão da stack, cerca de 22 a 23 minutos na última execução de teste.

## O que a stack cria

- Uma VPC isolada, sem internet gateway e sem NAT gateway, com duas subnets privadas.
- Um gateway endpoint do S3 (sem custo) e um endpoint de interface do Secrets Manager.
- Um security group para o Glue com uma regra de entrada que referencia ele mesmo, e um security group para o banco que aceita a porta 5432 só do Glue e da função de carga.
- Um banco RDS for PostgreSQL 16 (`db.t4g.micro`, criptografado, sem acesso público, sem Multi-AZ), com a senha em um secret gerenciado pelo RDS e autenticação `scram-sha-256`.
- A tabela `pedidos_ficticios`, com cinco pedidos fictícios, carregada por uma função Lambda.
- O database do Glue e a role do crawler, com privilégio mínimo.
- Uma segunda função Lambda, fora da VPC, que apaga o crawler, a conexão e as tabelas que você criar quando a stack for excluída.

O crawler usa o driver JDBC padrão do Glue. Você não precisa de driver próprio, de bucket nem de NAT.

**Critério de validação:** a conexão `workshop-lab-02-jdbc-conexao` usa a URL, o secret, a subnet e o security group da stack. O crawler `workshop-lab-02-jdbc-banco` terminou uma execução com sucesso, e a tabela `anycompany_public_pedidos_ficticios` existe no database `workshop-lab-02-jdbc-catalogo`, com as colunas `id_pedido`, `id_loja`, `valor` e `status` e a classificação `postgresql`.

> [!COST] O banco RDS, o endpoint de interface do Secrets Manager e o secret são cobrados por hora enquanto a stack existir, e o crawler cobra no mínimo 10 minutos de DPU por execução. Faça a prática de uma vez e exclua a stack ao terminar, como mostra a seção de limpeza. Consulte os preços de [Amazon RDS for PostgreSQL](https://aws.amazon.com/rds/postgresql/pricing/), de [endpoints de interface da VPC (AWS PrivateLink)](https://aws.amazon.com/privatelink/pricing/) e do [AWS Secrets Manager](https://aws.amazon.com/secrets-manager/pricing/) antes de começar.

> [!WARNING] O banco desta prática é de teste, com dados fictícios, e o crawler lê o banco com o usuário mestre do secret gerenciado pelo RDS, para manter a prática curta. Em produção, siga a recomendação do passo 12: um usuário somente leitura, com secret próprio.

> [!WARNING] Use a mesma Region do restante do módulo no console e na CLI. A stack, o catálogo do Glue e a conexão são regionais.
