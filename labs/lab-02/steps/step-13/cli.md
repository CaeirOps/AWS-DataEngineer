## Passos na CLI

> [!WARNING] O banco desta prática é de teste, com dados fictícios, e o crawler lê o banco com o usuário mestre do secret gerenciado pelo RDS, para manter a prática curta. Em produção, siga a recomendação do passo 12: um usuário somente leitura, com secret próprio.

Defina as variáveis no terminal, na mesma Region do módulo. Rode os comandos a partir da raiz do repositório.

```bash
export AWS_PROFILE=<seu-profile>
export AWS_REGION=<region-do-workshop>    # por padrão, us-east-1
STACK="workshop-lab-02-jdbc"
CONN="workshop-lab-02-jdbc-conexao"
CRAWLER="workshop-lab-02-jdbc-banco"
```

**1. Implante a stack opcional:**

```bash
aws cloudformation create-stack \
  --stack-name "$STACK" \
  --template-body file://labs/lab-02/cloudformation/jdbc-opcional.yaml \
  --capabilities CAPABILITY_IAM \
  --tags Key=Project,Value=aws-data-engineer-workshop Key=Lab,Value=lab-02
```

**2. Espere a criação.** A stack leva cerca de 11 a 14 minutos, quase todo o tempo no banco:

```bash
while true; do
  STATUS=$(aws cloudformation describe-stacks --stack-name "$STACK" --query 'Stacks[0].StackStatus' --output text)
  echo "$STATUS"
  case "$STATUS" in
    CREATE_COMPLETE) break ;;
    *FAILED*|ROLLBACK_*) echo "A criação falhou. Veja os eventos da stack."; break ;;
  esac
  sleep 30
done
```

Se a criação falhar, veja o motivo com `aws cloudformation describe-stack-events --stack-name "$STACK" --query "StackEvents[?contains(ResourceStatus, 'FAILED')].[LogicalResourceId,ResourceStatusReason]" --output text`.

**3. Leia as saídas da stack:**

```bash
saida() {
  aws cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}
JDBC_URL=$(saida JdbcUrl)
SECRET_ARN=$(saida SecretArn)
SUBNET_ID=$(saida SubnetId)
AZ=$(saida AvailabilityZone)
GLUE_SG=$(saida GlueSecurityGroupId)
CRAWLER_ROLE=$(saida CrawlerRoleArn)
GLUE_DB=$(saida GlueDatabaseName)
echo "$JDBC_URL" "$SUBNET_ID" "$GLUE_SG" "$GLUE_DB"
```

**4. Crie a conexão JDBC.** O nome tem que ser exatamente `workshop-lab-02-jdbc-conexao`, porque a role do crawler só pode ler essa conexão. A credencial é o secret gerenciado pelo RDS, e não usuário e senha:

```bash
aws glue create-connection --connection-input "{
  \"Name\": \"$CONN\",
  \"ConnectionType\": \"JDBC\",
  \"ConnectionProperties\": {
    \"JDBC_CONNECTION_URL\": \"$JDBC_URL\",
    \"SECRET_ID\": \"$SECRET_ARN\"
  },
  \"PhysicalConnectionRequirements\": {
    \"SubnetId\": \"$SUBNET_ID\",
    \"AvailabilityZone\": \"$AZ\",
    \"SecurityGroupIdList\": [\"$GLUE_SG\"]
  }
}"
```

**5. Crie o crawler** com o nome exato `workshop-lab-02-jdbc-banco` e a conexão como fonte JDBC. O caminho `anycompany/public/%` segue o padrão `banco/esquema/tabela`:

```bash
aws glue create-crawler \
  --name "$CRAWLER" \
  --role "$CRAWLER_ROLE" \
  --database-name "$GLUE_DB" \
  --targets "{\"JdbcTargets\": [{\"ConnectionName\": \"$CONN\", \"Path\": \"anycompany/public/%\"}]}"
```

**6. Execute e espere terminar.** A execução leva cerca de 5 minutos:

```bash
aws glue start-crawler --name "$CRAWLER"
sleep 20    # dá tempo de o crawler sair de READY; sem isso o laço pode terminar antes de ele iniciar
while [ "$(aws glue get-crawler --name "$CRAWLER" --query Crawler.State --output text)" != "READY" ]; do
  sleep 20
done
aws glue get-crawler --name "$CRAWLER" --query 'Crawler.LastCrawl.[Status,ErrorMessage]' --output text
```

A saída esperada é `SUCCEEDED None`.

**7. Veja o que foi catalogado:**

```bash
aws glue get-tables --database-name "$GLUE_DB" --query 'TableList[].Name' --output text
aws glue get-table --database-name "$GLUE_DB" --name anycompany_public_pedidos_ficticios \
  --query 'Table.{Colunas: StorageDescriptor.Columns[].[Name,Type], Formato: Parameters.classification}'
```

Clique em **Validar**.

## Limpeza

**1. Exclua a stack.** Antes de remover o database, a subnet e o security group, a stack apaga o crawler, a conexão e as tabelas que você criou. A exclusão tem duas esperas, que correm em paralelo: a liberação das interfaces de rede da função de carga que roda na VPC (cerca de 19 minutos) e as interfaces de rede que o Glue deixa na subnet (ele as solta de 5 a 8 minutos depois do fim da última execução do crawler e não as apaga). A função de limpeza da stack espera até cerca de 13 minutos e apaga cada uma quando ela fica disponível. Na última execução de teste, a exclusão total levou cerca de 22 a 23 minutos, sem ação manual. A função de limpeza foi validada em uma execução completa; se ela não conseguir apagar as interfaces, vale o guia de exclusão parada em **Erros comuns**:

```bash
aws cloudformation delete-stack --stack-name "$STACK"
while true; do
  STATUS=$(aws cloudformation describe-stacks --stack-name "$STACK" --query 'Stacks[0].StackStatus' --output text 2>/dev/null || echo EXCLUIDA)
  echo "$STATUS"
  case "$STATUS" in
    EXCLUIDA) break ;;
    DELETE_FAILED) echo "A exclusão falhou. Veja os eventos da stack."; break ;;
  esac
  sleep 30
done
```

Se a exclusão ficar parada em `SubnetA` ou `GlueSecurityGroup` por mais de 40 minutos, veja o primeiro item de **Erros comuns**.

**2. Confira que não sobrou nada.** Cada comando deve voltar vazio ou com o erro de item não encontrado:

```bash
aws rds describe-db-instances --db-instance-identifier workshop-lab-02-jdbc-pg --query 'DBInstances[].DBInstanceStatus' --output text
aws ec2 describe-vpc-endpoints \
  --filters Name=tag:aws:cloudformation:stack-name,Values="$STACK" Name=vpc-endpoint-state,Values=pendingAcceptance,pending,available,deleting \
  --query 'VpcEndpoints[].VpcEndpointId' --output text
aws secretsmanager list-secrets --filters Key=owning-service,Values=rds --query 'SecretList[].Name' --output text
aws glue get-crawlers --query "Crawlers[?starts_with(Name, 'workshop-lab-02-jdbc')].Name" --output text
aws glue get-connections --query "ConnectionList[?starts_with(Name, 'workshop-lab-02-jdbc')].Name" --output text
```

O comando do RDS responde `DBInstanceNotFound` quando o banco já foi removido. Se a lista de secrets mostrar um `rds!db-...`, confira se ele pertence a outro banco seu antes de qualquer ação.

## Erros comuns

Em qualquer falha, leia a mensagem inteira, sem cortar: `aws glue get-crawler --name "$CRAWLER" --query Crawler.LastCrawl.ErrorMessage --output text`. O motivo vem no texto, e não só no status `FAILED`.

- **`At least one security group must open all ingress ports.To limit traffic, the source security group in your inbound rule can be restricted to the same security group`.** A conexão usa um security group sem a regra de entrada, para todas as portas TCP, com origem o próprio security group. Por exemplo, isso acontece com o security group do banco. Use só o `GlueSecurityGroupId`, que já tem a regra. Confira com `aws ec2 describe-security-groups --group-ids "$GLUE_SG" --query 'SecurityGroups[].IpPermissions'`, corrija a conexão com `aws glue update-connection` e rode o crawler de novo.
- **`InvalidInputException: Unable to retrieve jdbc connection`**, ao criar ou rodar o crawler. O nome da conexão é diferente de `workshop-lab-02-jdbc-conexao`. A role do crawler segue o privilégio mínimo e só tem `glue:GetConnection` nessa conexão. Com outro nome, o acesso é negado e o Glue devolve esse erro genérico. Use os nomes exatos de `CONN` e `CRAWLER`.
- **A exclusão da stack fica parada em `SubnetA` ou `GlueSecurityGroup` (`DELETE_IN_PROGRESS`).** Sobraram interfaces de rede que o Glue criou na subnet, uma por execução do crawler, com a descrição `Attached to Glue using role: <role do crawler>`. Se a exclusão passou de 40 minutos, liste as interfaces da subnet sem filtrar o status e veja a coluna de status:

  ```bash
  aws ec2 describe-network-interfaces \
    --filters Name=subnet-id,Values="$SUBNET_ID" Name=description,Values="Attached to Glue using role*" \
    --query 'NetworkInterfaces[].[NetworkInterfaceId,Description,Status]' --output text
  ```

  Se alguma estiver `in-use`, espere e repita a consulta: o Glue as solta sozinho depois do fim do crawler, e não desanexe à mão. Se estiverem `available`, apague só as que estão na subnet da saída `SubnetId` e citam a role da saída `CrawlerRoleArn`, com `aws ec2 delete-network-interface --network-interface-id <id>`. A exclusão da stack segue sozinha em seguida.
- **`VPC S3 endpoint validation failed`.** A subnet da conexão não tem um gateway endpoint do S3 nem uma rota por NAT gateway, e o crawler falha antes de tentar o banco. Use a subnet da saída `SubnetId`.
