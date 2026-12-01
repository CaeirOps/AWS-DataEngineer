# Prática de crawler JDBC do Módulo 02 Bugfix Design

## Overview

A prática opcional de crawler JDBC do Módulo 02 foi retirada porque o crawler falhou na conta AWS com `Test connection failed` (driver padrão) e `JDBC connection not found` (driver próprio), e a causa nunca foi confirmada (issue #20). O defeito não está em uma função de código. Está em um fluxo de conteúdo sem validação: a prática foi testada sem prova de rede e sem teste isolado das hipóteses de autenticação e de driver.

A estratégia é um diagnóstico controlado e descartável, em três etapas:

1. Criar os recursos de teste por CloudFormation, em um template próprio e separado do `labs/lab-02/cloudformation/stack.yaml`, com tudo identificável por tag e removível pela exclusão da stack.
2. Testar as hipóteses uma por vez, mudando uma variável por rodada: rede, autenticação (md5 contra scram-sha-256) e driver próprio.
3. Decidir com base no resultado: se um crawler catalogar ao menos uma tabela, a prática volta ao módulo com um ADR que substitui o ADR-0012. Se não, a retirada é confirmada com os achados registrados.

Restrições que valem para todo o desenho:

- O diagnóstico cria recursos cobrados por hora e só roda com autorização explícita do mantenedor.
- A limpeza é obrigatória e conferida na Region us-east-1, a única usada (sem replicação).
- O ADR-0012 (`docs/adr/0012-pratica-jdbc-retirada-do-modulo-02.md`) já está na `release/v0.3.0`. O ADR novo desta correção é o ADR-0013, criado nesta branch. O PR tem como destino a `release/v0.3.0`, não a `main`.
- Nada de uso exclusivo do mantenedor entra em documentação pública (por exemplo `--admin`, o profile SSO, o fluxo de merge e as pendências administrativas).

## Glossary

- **Bug_Condition (C)**: execução de crawler JDBC do Glue contra PostgreSQL em VPC, com driver padrão ou próprio, sem causa da falha confirmada (`X.causeConfirmed = false`).
- **Property (P)**: depois do diagnóstico, ou `tablesCataloged >= 1`, ou a retirada está confirmada, e em ambos os casos a causa (ou o que foi descartado) está registrada, o ADR foi escrito e não sobrou recurso.
- **Preservation**: o Módulo 02 atual (`step-01` a `step-11`, `step-15`, `step-16`, teoria do `step-12`, quiz do `step-14`, stack atual, CI e política de segurança) não muda de comportamento.
- **Diagnóstico**: conjunto de rodadas de teste descartáveis na conta AWS do mantenedor, definido neste documento.
- **Template de diagnóstico**: template CloudFormation novo e separado, que cria banco, security group, secret, endpoint e conexão do Glue de teste.
- **Rodada**: uma execução do crawler com uma única variável alterada em relação à anterior.
- **ENI do Glue**: interface de rede que o Glue cria na subnet da conexão para alcançar o banco.
- **scram-sha-256 / md5**: métodos de autenticação por senha do PostgreSQL. O padrão a partir da versão 14 é scram-sha-256.
- **JDBC_DRIVER_JAR_URI / JDBC_DRIVER_CLASS_NAME**: propriedades da conexão do Glue que apontam o JAR do driver próprio no S3 e a classe do driver.
- **ADR-0012**: decisão que retirou a prática. Já está na `release/v0.3.0`.
- **Mantenedor**: pessoa que autoriza o diagnóstico e aprova o PR.

## Bug Details

### Bug Condition

O defeito se manifesta quando o crawler do Glue usa uma conexão JDBC na VPC contra um PostgreSQL. A falha acontece em um destes pontos, ainda não distinguidos: a conexão de rede entre a ENI do Glue e a porta 5432, o handshake de autenticação do driver contra o método configurado no banco, ou a configuração do driver próprio e as permissões de leitura do JAR.

**Formal Specification:**

```
FUNCTION isBugCondition(input)
  INPUT: input of type JdbcCrawlerRun
  OUTPUT: boolean

  RETURN input.sourceType = JDBC
         AND input.connectionInVpc = true
         AND (input.driver = DEFAULT OR input.driver = CUSTOM)
         AND input.causeConfirmed = false
END FUNCTION
```

### Examples

- Driver padrão, Aurora PostgreSQL Serverless v2, secret gerenciado pelo RDS: o crawler falha com `Test connection failed` e o tráfego não chega ao banco. Esperado: ao menos uma tabela no Data Catalog.
- Driver próprio com `JDBC_DRIVER_JAR_URI` e `JDBC_DRIVER_CLASS_NAME`: falha com `JDBC connection not found`. Esperado: conexão feita, ou limitação confirmada e registrada.
- Mesma configuração com RDS for PostgreSQL pequeno, gateway endpoint do S3 e `password_encryption = md5`: resultado desconhecido. É a rodada que isola a hipótese de autenticação.
- Caso limite: o diagnóstico não reproduz a falha. Esperado: registrar que não foi reproduzida e o que foi descartado, e decidir o ADR com esse resultado.

## Expected Behavior

### Preservation Requirements

**Unchanged Behaviors:**

- Os passos `step-01` a `step-11`, `step-15` e `step-16` do Módulo 02 continuam idênticos.
- O `step-12` (teoria) e o quiz do `step-14` continuam cobrindo as skills 2.2.5 e 1.2.2, com correção no servidor.
- O `labs/lab-02/cloudformation/stack.yaml` continua criando só os recursos atuais, sem banco nem recurso cobrado por hora na prática obrigatória.
- CI (testes, cfn-lint, cfn-guard, CodeQL, gitleaks), credenciais temporárias, allowlist de rede e proteção da API local (ADR-0002, ADR-0003, ADR-0004) continuam valendo.
- O fluxo de release continua por PR aprovado, sem push direto a `release/*`.

**Scope:**

Tudo o que não é uma execução de crawler JDBC em VPC com causa não confirmada fica fora do escopo da mudança. Isso inclui os crawlers de S3 do módulo, o Data Catalog do módulo e o app local.

## Hypothesized Root Cause

A causa não está confirmada. As hipóteses abaixo são ordenadas pelo que a evidência anterior sugere e cada uma tem um teste que a confirma ou a descarta:

1. **Autenticação (md5 contra scram-sha-256)**: o driver nativo do crawler pode não suportar scram-sha-256, padrão do PostgreSQL 14+. A falha apareceria como `Test connection failed` mesmo com a rede correta.
   - Teste: mesma instância, mesma rede, `password_encryption = md5` e senha recriada, contra `scram-sha-256`.
2. **Rede entre a ENI do Glue e a porta 5432**: a rede só foi conferida pela configuração. Pode haver falta de regra de autorreferência no security group, rota ou NACL, ou ausência do gateway endpoint do S3 (já corrigida uma vez).
   - Teste: `AWSSupport-TroubleshootGlueConnection` ou VPC Reachability Analyzer entre a ENI do Glue e a porta 5432, mais VPC Flow Logs na subnet.
3. **Driver próprio**: `JDBC connection not found` indica que a conexão referenciada não foi resolvida. Pode ser nome de conexão errado, propriedade `JDBC_DRIVER_JAR_URI` ou `JDBC_DRIVER_CLASS_NAME` ausente ou inválida, ou a role sem `s3:GetObject` no JAR.
   - Teste: conferir a conexão com `glue:GetConnection`, a classe do driver e a permissão da role de crawler sobre o objeto do JAR.
4. **Aurora Serverless v2 como fator de confusão**: o primeiro teste usou Aurora Serverless v2, e o desenho atual troca para RDS for PostgreSQL pequeno. Se a prática funcionar só com o RDS, a diferença entra no ADR.
5. **Role do crawler**: a role atual do módulo é de privilégio mínimo e não cobre conexão, secret e ENI. Pode faltar `glue:GetConnection`, `secretsmanager:GetSecretValue` no secret específico e as permissões de rede do Glue.

## Correctness Properties

Property 1: Bug Condition - Crawler JDBC catalogado ou retirada confirmada com causa registrada

_For any_ execução de crawler JDBC em que a condição de defeito vale (isBugCondition retorna true), o fluxo corrigido SHALL terminar com ao menos uma tabela do banco catalogada no Data Catalog, ou com a retirada confirmada, e em ambos os casos SHALL registrar a causa confirmada (ou que não foi reproduzida e o que foi descartado), SHALL ter provado a rede por `AWSSupport-TroubleshootGlueConnection` ou VPC Reachability Analyzer, SHALL ter escrito o ADR e SHALL deixar zero recursos de teste na conta.

**Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.5, 2.6**

Property 2: Preservation - Módulo 02 e política do repositório inalterados

_For any_ entrada em que a condição de defeito NÃO vale (isBugCondition retorna false), o módulo corrigido SHALL produzir o mesmo resultado que o módulo original, preservando os passos existentes, a stack atual do Módulo 02, a correção do quiz no servidor, os checks de CI, a política de credenciais e o fluxo de PR.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.6**

Property 3: Bug Condition - Documentação pública sem conteúdo do mantenedor

_For any_ documento público criado ou alterado pela correção (ADR, README, passos do módulo, template), o conteúdo SHALL estar em português do Brasil e SHALL NOT conter instrução de uso exclusivo do mantenedor (como `--admin`), profile SSO, ID de conta, credencial ou pendência administrativa.

**Validates: Requirements 2.7**

## Fix Implementation

### Changes Required

A mudança tem duas partes. A parte de diagnóstico produz artefatos descartáveis e evidências. A parte de decisão altera a documentação e, só no desfecho "volta", o conteúdo do módulo.

**Parte A: diagnóstico (todos os desfechos)**

**Arquivo novo**: `labs/lab-02/diagnostico-jdbc/cloudformation/diagnostico.yaml` (caminho proposto; ver nota abaixo). Removido do PR na tarefa 5.4 e recuperável pelo commit `42f161f`

**Mudanças**:
1. **Template de diagnóstico por IaC**: cria VPC de teste (ou usa subnets privadas parametrizadas), security group com regra de autorreferência e entrada 5432 só da origem do Glue, gateway endpoint do S3, RDS for PostgreSQL pequeno (menor classe, sem Multi-AZ, sem acesso público, armazenamento criptografado, sem retenção de backup além do mínimo), secret gerenciado pelo RDS, conexão JDBC do Glue, database de destino e role do crawler com privilégio mínimo (conexão, secret específico, JAR no S3).
   - Parâmetro `PasswordEncryption` (`md5` ou `scram-sha-256`) aplicado por parameter group, para variar só a autenticação.
   - Parâmetro opcional para o JAR do driver próprio e a classe, para a rodada de driver próprio.
   - Banco, secret, security group, endpoint, conexão e crawler com `DeletionPolicy: Delete`, sem snapshot final, para a exclusão da stack remover tudo. Tag `Project` e `Diagnostico=jdbc-crawler` em todos os recursos.
   - Respeita as regras de `.github/cfn-guard` e passa em cfn-lint.
2. **Dados de teste fictícios**: uma tabela pequena com dados fictícios, criada por um passo de carga documentado (RDS Data API não se aplica ao RDS comum, então o passo usa um cliente na própria VPC ou uma função Lambda temporária declarada no mesmo template). Sem dados reais.
3. **Rodadas, uma variável por vez**:
   - Rodada 0 (linha de base): RDS for PostgreSQL, `scram-sha-256`, driver padrão.
   - Rodada 1 (rede): `AWSSupport-TroubleshootGlueConnection` ou Reachability Analyzer da ENI do Glue até a porta 5432, mais Flow Logs da subnet.
   - Rodada 2 (autenticação): `md5`, driver padrão, mesma rede.
   - Rodada 3 (driver próprio): driver com JAR no S3, classe configurada, permissões da role conferidas.
4. **Registro de evidência**: para cada rodada, anotar o estado do crawler, a mensagem exata do erro lida inteira, o campo e o valor que explica o resultado (por exemplo `State`, `LastCrawl.ErrorMessage`) e o registro de onde veio. Sem cortar mensagens antes de ler uma completa.
5. **Limpeza e conferência**: excluir a stack, esperar `DELETE_COMPLETE`, depois conferir por tag e por nome, com todas as páginas, que não restam instância RDS, snapshots, secret, security group, endpoint, conexão, crawler, database do Glue, ENIs e Flow Logs. Conferir só na us-east-1 (não há replicação). Se a exclusão falhar, tratar como pendência e relatar o recurso que sobrou.

**Nota sobre o caminho**: o job `cloudformation` do CI valida `labs/**/cloudformation/*.yaml`, então o caminho proposto entra em cfn-lint e cfn-guard sem mudar o CI. Antes de criar o arquivo, confirmar que o catálogo de labs (`app/lab_catalog.py`) e o `cloudformation_service.py` não tratam esse template como parte do Módulo 02, para preservar o requisito 3.3.

**Parte B: decisão**

**Desfecho 1, a prática funciona (requisito 2.4)**:
- Criar um ADR novo que substitui o ADR-0012 (status do ADR-0012 passa a "Substituído por ADR-0013"; o índice `docs/adr/README.md` é atualizado). O número é ADR-0013.
- Adicionar o passo opcional de prática ao Módulo 02 seguindo o padrão do ADR-0011 (cenário, console, CLI, dicas, validador), com Aviso de custo e instrução de limpeza. A prática usa só o desenho validado (a configuração que funcionou, com a causa registrada).
- Atualizar o README: remover o item da seção "Melhorias futuras" e, se couber, listar a prática.
- Atualizar `labs/lab-02/metadata.json` e `docs/exam-coverage.json` se a cobertura das skills 2.2.5 e 1.2.2 passar a incluir prática.
- Fechar a issue #20 pelo PR.

**Desfecho 2, a prática não funciona (requisito 2.5)**:
- Criar um ADR que confirma a retirada, com a causa confirmada ou os achados descartados, e referencia o ADR-0012.
- Atualizar o item do README em "Melhorias futuras" para registrar a causa ou os achados, ou removê-lo se a decisão for definitiva.
- Nenhum passo novo é publicado e o módulo não muda.
- Fechar a issue #20 com o resumo dos achados.

**Em ambos os desfechos**:
- O texto público fica em português do Brasil e sem conteúdo do mantenedor (requisito 2.7). Os comandos de merge, o profile SSO, a porta local e as pendências administrativas ficam só no `local-mantenedor.md`, que não é versionado.
- A mudança chega por PR para aprovação do mantenedor, sem merge pelo agente e sem push a `release/*`.

### Dependências e ordem

1. Autorização do mantenedor para criar recursos cobrados e confirmação do teto de custo e do tempo máximo de vida dos recursos.
2. ADR-0012 já está na `release/v0.3.0`. Sem dependência de outro PR.
3. Diagnóstico, limpeza e conferência.
4. ADR e documentação, PR e aprovação.

## Testing Strategy

### Validation Approach

A estratégia tem duas fases: primeiro reproduzir a falha e coletar contraexemplos em rodadas controladas, depois verificar que o desfecho escolhido cumpre as propriedades e que o restante do módulo não mudou. Como o objeto da correção é um experimento na AWS e documentação, parte das verificações é manual e conduzida pelo mantenedor, e parte é automática no CI e na suíte local.

### Exploratory Bug Condition Checking

**Goal**: Reproduzir a falha e isolar a causa ANTES de decidir. Confirmar ou refutar as hipóteses. Se todas forem refutadas, registrar isso e re-hipotetizar com a evidência nova.

**Test Plan**: Subir o template de diagnóstico com autorização do mantenedor, rodar o crawler em cada rodada e ler o registro completo do erro. Rodar a rede por `AWSSupport-TroubleshootGlueConnection` ou Reachability Analyzer.

**Test Cases**:
1. **Linha de base (rodada 0)**: RDS for PostgreSQL com `scram-sha-256` e driver padrão (pode falhar com `Test connection failed`).
2. **Prova de rede (rodada 1)**: Reachability Analyzer da ENI do Glue até a porta 5432 e Flow Logs (confirma ou descarta a hipótese de rede).
3. **Autenticação (rodada 2)**: `md5` com driver padrão (se passar com `md5` e falhar com `scram-sha-256`, a hipótese 1 está confirmada).
4. **Driver próprio (rodada 3)**: JAR no S3, `JDBC_DRIVER_CLASS_NAME` correto e role com `s3:GetObject` (pode reproduzir `JDBC connection not found`).
5. **Caso limite, falha não reproduzida**: todas as rodadas passam. Registrar que a falha anterior não foi reproduzida e listar o que foi descartado.

**Expected Counterexamples**:
- O crawler falha com `Test connection failed` com `scram-sha-256` e passa com `md5`.
- `JDBC connection not found` aparece quando o nome da conexão ou a propriedade do driver não resolve.
- Possíveis causas: autenticação, rede (regra ou rota), driver próprio, role do crawler incompleta.

### Fix Checking

**Goal**: Verificar que, para toda execução em que a condição de defeito vale, o fluxo corrigido produz o comportamento esperado.

**Pseudocode:**
```
FOR ALL input WHERE isBugCondition(input) DO
  result := diagnoseAndRun'(input)
  ASSERT (result.tablesCataloged >= 1 OR result.withdrawalConfirmed = true)
         AND result.rootCauseRecorded = true
         AND result.networkProven = true
         AND result.adrWritten = true
         AND result.leftoverResources = 0
END FOR
```

### Preservation Checking

**Goal**: Verificar que, para toda entrada em que a condição de defeito NÃO vale, o módulo corrigido produz o mesmo resultado que o original.

**Pseudocode:**
```
FOR ALL input WHERE NOT isBugCondition(input) DO
  ASSERT originalModule(input) = fixedModule(input)
END FOR
```

**Testing Approach**: testes baseados em propriedades se aplicam à parte de código e de metadados (catálogo de labs, metadados, cobertura, correção do quiz), onde há entradas geradas. A parte do experimento na AWS não admite teste por propriedade e usa verificação manual com checklist.

**Test Plan**: Observar primeiro o comportamento atual (suíte atual passando, conteúdo de `step-01` a `step-11`, `step-15`, `step-16`, stack atual), depois garantir que continua igual depois da mudança.

**Test Cases**:
1. **Passos existentes**: comparar o conteúdo dos passos não alterados com o da `release/v0.3.0` (sem diferença no diff).
2. **Stack atual**: `labs/lab-02/cloudformation/stack.yaml` sem diferença, ou, no desfecho 1, sem banco nem recurso cobrado por hora na prática obrigatória.
3. **Quiz do `step-14`**: respostas continuam corrigidas no servidor (testes de `test_quiz.py` e `quiz.test.mjs`).
4. **Política do repositório**: testes de `tests/security/test_repository_policy.py` continuam passando, incluindo a busca por credenciais, IDs de conta e em dash nos ADRs.

### Unit Tests

- Testes existentes de `test_lab_catalog.py`, `test_module_metadata.py`, `test_exam_coverage.py` e `test_lab_assets.py` continuam passando.
- Se o desfecho 1 adicionar passo, testes de metadados e de cobertura passam a incluir o passo novo e seus arquivos (`scenario.md`, `console.md`, `cli.md`, dicas).
- Verificação de texto público: sem `--admin`, sem profile SSO, sem ID de conta e sem em dash nos documentos novos.

### Property-Based Tests

- Para qualquer conjunto de passos do módulo com `visited` gerado, o progresso salvo e recuperado permanece igual (já coberto por `test_progress_store_*`; rodar sem mudança).
- Para qualquer resposta de quiz gerada, a correção no servidor permanece a mesma (preservação do requisito 3.2).
- Para qualquer texto de ADR ou de passo novo, a busca por padrões proibidos (`--admin`, ID de conta de 12 dígitos, chave de acesso) não encontra ocorrência.

### Integration Tests

- Execução completa do diagnóstico (rodadas 0 a 3) com autorização do mantenedor, com o resultado de cada rodada registrado.
- Teardown: exclusão da stack até `DELETE_COMPLETE` e conferência por tag e por nome, lendo todas as páginas, na us-east-1 (sem replicação), sem sobras.
- No desfecho 1: percorrer a prática nova do começo ao fim como aluno (console e CLI), com validador e limpeza.
- CI da PR: `cloudformation` (cfn-lint e cfn-guard no template novo), testes, CodeQL e gitleaks verdes antes do pedido de aprovação ao mantenedor.
