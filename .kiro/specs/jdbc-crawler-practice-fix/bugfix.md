# Bugfix Requirements Document

## Introduction

A prática opcional de crawler JDBC do Módulo 02 (`labs/lab-02`) foi retirada porque falhou no teste na conta AWS, e a causa da falha nunca foi confirmada (ADR-0012, issue #20 "Repetir o teste da prática JDBC do Módulo 02"). O teste usou Amazon Aurora PostgreSQL Serverless v2, RDS Data API, secret gerenciado pelo RDS e conexão do Glue na VPC. O crawler falhou com `Test connection failed` sem chegar ao banco. Com driver JDBC próprio, falhou com `JDBC connection not found`.

Como consequência, as skills 2.2.5 e 1.2.2 ficam cobertas só pela teoria (`labs/lab-02/steps/step-12` e o quiz do `step-14`), sem prática. O README registra a pendência na seção "Melhorias futuras". As hipóteses em aberto são a rede entre a ENI do Glue e a porta 5432, a autenticação (senha md5 contra scram-sha-256, padrão no PostgreSQL 14+) e o uso de driver próprio (`JDBC_DRIVER_JAR_URI`, `JDBC_DRIVER_CLASS_NAME` e permissões exigidas). Nenhuma foi confirmada.

O teste cobra por hora, exige autorização do mantenedor e exige remoção de tudo no fim. A correção termina de dois jeitos aceitáveis: a prática volta ao módulo com um ADR que substitui o ADR-0012, ou a retirada é confirmada com a causa registrada.

## Bug Analysis

### Current Behavior (Defect)

1.1 WHEN o crawler do Glue com conexão JDBC na VPC roda contra o banco (Aurora PostgreSQL Serverless v2 com secret gerenciado pelo RDS) THEN the system falha com `Test connection failed` sem chegar ao banco

1.2 WHEN o crawler usa um driver JDBC próprio THEN the system falha com `JDBC connection not found`

1.3 WHEN a falha ocorre THEN the system não identifica se a causa está na rede (ENI do Glue até a porta 5432), na autenticação (md5 contra scram-sha-256) ou na configuração do driver próprio, e nenhum registro confirma a causa

1.4 WHEN um aluno segue o Módulo 02 THEN the system não oferece prática de crawler JDBC, e as skills 2.2.5 e 1.2.2 ficam cobertas só pela teoria (`step-12`) e pelo quiz (`step-14`)

1.5 WHEN o mantenedor consulta a decisão da retirada THEN the system mostra o ADR-0012 sem causa confirmada, e a issue #20 e a seção "Melhorias futuras" do README permanecem abertas

### Expected Behavior (Correct)

2.1 WHEN o crawler do Glue com conexão JDBC na VPC roda contra um RDS for PostgreSQL pequeno, na mesma VPC da conexão e com gateway endpoint do S3, THEN the system SHALL catalogar ao menos uma tabela do banco no Data Catalog

2.2 WHEN o crawler usa um driver JDBC próprio, com `JDBC_DRIVER_JAR_URI` e `JDBC_DRIVER_CLASS_NAME` configurados e as permissões exigidas concedidas, THEN the system SHALL conectar ao banco sem `JDBC connection not found`, ou SHALL registrar a limitação confirmada que impede isso

2.3 WHEN o diagnóstico é executado THEN the system SHALL provar a rede com o runbook `AWSSupport-TroubleshootGlueConnection` ou com o VPC Reachability Analyzer (ENI do Glue até a porta 5432), SHALL testar a hipótese de autenticação (md5 contra scram-sha-256) e SHALL registrar a causa confirmada da falha anterior, ou registrar que ela não foi reproduzida e o que foi descartado

2.4 WHEN o diagnóstico confirma que a prática funciona THEN the system SHALL devolver a prática ao Módulo 02 com um ADR que substitui o ADR-0012, atualizar o README (seção "Melhorias futuras") e fechar a issue #20

2.5 WHEN o diagnóstico não consegue fazer a prática funcionar THEN the system SHALL confirmar a retirada com a causa ou os achados registrados no ADR e no README, sem publicar passo que não funciona

2.6 WHEN o teste termina, com sucesso ou com falha, THEN the system SHALL ter removido tudo o que foi criado (banco, secret, security group, endpoint, conexão e crawler do Glue), conferido na Region us-east-1 (única Region usada, sem replicação), e o teste SHALL ter ocorrido só com autorização do mantenedor

2.7 WHEN a documentação pública é escrita ou atualizada THEN the system SHALL omitir qualquer instrução de uso exclusivo do mantenedor (como `--admin`) e SHALL estar em português do Brasil, no idioma dos documentos existentes

### Unchanged Behavior (Regression Prevention)

3.1 WHEN um aluno segue os demais passos do Módulo 02 (`step-01` a `step-11`, `step-15` e `step-16`) THEN the system SHALL CONTINUE TO apresentá-los sem alteração de conteúdo ou de comportamento

3.2 WHEN um aluno lê a teoria de `step-12` e responde ao quiz de `step-14` THEN the system SHALL CONTINUE TO cobrir as skills 2.2.5 e 1.2.2, e as respostas SHALL CONTINUE TO ser corrigidas no servidor

3.3 WHEN o Módulo 02 é implantado pelo CloudFormation de `labs/lab-02/cloudformation` THEN the system SHALL CONTINUE TO criar os recursos atuais, sem incluir banco ou recurso cobrado por hora na prática obrigatória

3.4 WHEN os checks de CI (testes, cfn-guard, CodeQL, gitleaks) rodam sobre as mudanças THEN the system SHALL CONTINUE TO passar, e as regras de `.github/cfn-guard` SHALL CONTINUE TO valer para qualquer template novo

3.5 WHEN o app local roda em container THEN the system SHALL CONTINUE TO usar credenciais temporárias, saída de rede por allowlist e proteção da API local (ADR-0002, ADR-0003, ADR-0004)

3.6 WHEN a mudança chega à release THEN the system SHALL CONTINUE TO entrar por PR aprovado pelo mantenedor, sem push direto a `release/*`, e sem sobras de teste na conta AWS

## Bug Condition

```pascal
FUNCTION isBugCondition(X)
  INPUT: X of type JdbcCrawlerRun
  OUTPUT: boolean

  // Crawler JDBC do Glue contra banco PostgreSQL na VPC, com a configuração testada antes
  RETURN X.sourceType = JDBC
     AND X.connectionInVpc = true
     AND (X.driver = DEFAULT OR X.driver = CUSTOM)
     AND X.causeConfirmed = false
END FUNCTION
```

```pascal
// Property: Fix Checking
FOR ALL X WHERE isBugCondition(X) DO
  result ← diagnoseAndRun'(X)
  ASSERT (result.tablesCataloged >= 1 OR result.withdrawalConfirmed = true)
     AND result.rootCauseRecorded = true
     AND result.adrWritten = true
     AND result.leftoverResources = 0
END FOR
```

```pascal
// Property: Preservation Checking
FOR ALL X WHERE NOT isBugCondition(X) DO
  ASSERT F(X) = F'(X)
END FOR
```

Em que F é o Módulo 02 atual (sem a prática JDBC) e F' é o módulo depois da correção.
