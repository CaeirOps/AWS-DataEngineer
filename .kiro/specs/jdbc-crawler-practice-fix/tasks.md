# Implementation Plan

- [x] 1. Obter autorização do mantenedor e o teto de custo (portão antes de qualquer recurso AWS)
  - **PORTÃO**: nenhuma tarefa abaixo que crie recurso na conta AWS pode começar antes desta tarefa terminar
  - Pedir ao mantenedor autorização explícita e por escrito para criar recursos cobrados por hora (RDS for PostgreSQL, ENIs, Flow Logs, secret)
  - Registrar com o mantenedor, antes de começar: o teto de custo em dólares, o tempo máximo de vida dos recursos, a Region (somente us-east-1, sem replicação)
  - Estimar o custo do diagnóstico (menor classe de RDS, sem Multi-AZ, rodadas 0 a 3) e conferir que cabe no teto
  - Confirmar que as credenciais temporárias estão válidas. Se tiverem expirado, parar e pedir ao mantenedor que renove. Não tentar contornar o erro
  - Registrar a autorização e o teto no corpo do PR (sem profile, ID de conta ou credencial)
  - Se o mantenedor não autorizar, parar. Só as tarefas locais (sem AWS) podem seguir
  - _Requirements: 2.6, 3.6_

- [ ] 2. Escrever o teste de exploração da condição de defeito
  - **Property 1: Bug Condition** - Crawler JDBC catalogado ou retirada confirmada com causa registrada
  - **IMPORTANTE**: escrever este teste ANTES de qualquer correção ou decisão
  - **PRÉ-REQUISITO**: tarefa 1 concluída (autorização e teto de custo registrados)
  - **OBJETIVO**: reproduzir a falha e coletar contraexemplos que isolem a causa
  - **Abordagem escopada**: o defeito é determinístico na configuração testada, então a propriedade cobre os casos concretos: driver padrão com `scram-sha-256`, driver padrão com `md5` e driver próprio
  - Condição de defeito (design): `isBugCondition(X)` verdadeira quando `X.sourceType = JDBC`, `X.connectionInVpc = true`, `X.driver` é `DEFAULT` ou `CUSTOM` e `X.causeConfirmed = false`
  - Comportamento esperado (design): `tablesCataloged >= 1` ou `withdrawalConfirmed = true`, com `rootCauseRecorded`, `networkProven`, `adrWritten` e `leftoverResources = 0`
  - [x] 2.1 Criar o template de diagnóstico separado do módulo
    - Criar `labs/lab-02/diagnostico-jdbc/cloudformation/diagnostico.yaml` com VPC de teste (ou subnets privadas parametrizadas), security group com autorreferência e entrada 5432 só da origem do Glue, gateway endpoint do S3, RDS for PostgreSQL pequeno (sem Multi-AZ, sem acesso público, criptografado), secret gerenciado pelo RDS, conexão JDBC, database de destino e role do crawler com privilégio mínimo
    - Parâmetro `PasswordEncryption` (`md5` ou `scram-sha-256`) por parameter group, e parâmetros opcionais para `JDBC_DRIVER_JAR_URI` e `JDBC_DRIVER_CLASS_NAME`
    - `DeletionPolicy: Delete`, sem snapshot final, e as tags `Project` e `Diagnostico=jdbc-crawler` em todos os recursos
    - Dados de teste fictícios, sem dado real, com passo de carga documentado
    - Antes de criar o arquivo, conferir que `app/lab_catalog.py` e `app/cloudformation_service.py` não tratam o template como parte do Módulo 02
    - Validar localmente com cfn-lint e com as regras de `.github/cfn-guard` (sem criar recurso)
    - _Requirements: 2.1, 2.2, 2.6, 3.3, 3.4_
  - [-] 2.2 Executar as rodadas, uma variável por vez, na conta autorizada
    - Rodada 0 (linha de base): `scram-sha-256`, driver padrão
    - Rodada 1 (rede): `AWSSupport-TroubleshootGlueConnection` ou VPC Reachability Analyzer da ENI do Glue até a porta 5432, mais Flow Logs da subnet
    - Rodada 2 (autenticação): `md5`, driver padrão, mesma rede
    - Rodada 3 (driver próprio): JAR no S3, classe configurada, `glue:GetConnection` e `s3:GetObject` da role conferidos
    - Acompanhar o custo contra o teto da tarefa 1. Se o teto for atingido, parar e iniciar a limpeza (tarefa 4)
    - _Requirements: 1.1, 1.2, 1.3, 2.1, 2.2, 2.3_
  - [ ] 2.3 Registrar a evidência de cada rodada
    - Ler inteira a mensagem de erro e o registro do crawler antes de interpretar (sem cortar a mensagem nem selecionar campos antes)
    - Anotar, por rodada: estado do crawler, mensagem exata, campo e valor que explicam o resultado (por exemplo `State` e `LastCrawl.ErrorMessage`) e o registro de onde vieram
    - Marcar como confirmada só a causa que os dados lidos mostram. O restante fica como não verificado, com o próximo passo
    - Se todas as hipóteses forem refutadas, registrar isso e re-hipotetizar com a evidência nova
    - _Requirements: 1.3, 2.3_
  - **RESULTADO ESPERADO**: o teste FALHA em ao menos uma rodada (por exemplo `Test connection failed` com `scram-sha-256`). Isso confirma que o defeito existe
  - Documentar os contraexemplos. Se a falha não for reproduzida, registrar isso e o que foi descartado
  - **NÃO corrigir o teste nem o código quando falhar**
  - _Requirements: 1.1, 1.2, 1.3, 2.3_

- [x] 3. Escrever os testes de preservação (ANTES da correção)
  - **Property 2: Preservation** - Módulo 02 e política do repositório inalterados
  - **IMPORTANTE**: seguir a metodologia de observação primeiro. Estas tarefas não criam recurso AWS e podem rodar sem a autorização da tarefa 1
  - Observar no código atual, para entradas em que `isBugCondition` é falsa: a suíte atual passa, `step-01` a `step-11`, `step-15` e `step-16` têm o conteúdo da `release/v0.3.0`, `labs/lab-02/cloudformation/stack.yaml` não tem banco nem recurso cobrado por hora, e o quiz do `step-14` é corrigido no servidor
  - Escrever testes baseados em propriedades que fixam o comportamento observado:
    - Para qualquer conjunto de passos visitados gerado, o progresso salvo e recuperado permanece igual
    - Para qualquer resposta de quiz gerada, a correção no servidor permanece a mesma
    - Para qualquer passo não alterado do módulo, o conteúdo é idêntico ao da `release/v0.3.0`
    - O `stack.yaml` do Módulo 02 não contém recurso de banco nem recurso cobrado por hora
  - Rodar no código ANTES da correção: `.venv/bin/python -m pytest tests -q`, incluindo `test_lab_catalog.py`, `test_module_metadata.py`, `test_exam_coverage.py`, `test_lab_assets.py`, `test_quiz.py` e `tests/security/test_repository_policy.py`, além de `quiz.test.mjs`
  - **RESULTADO ESPERADO**: os testes PASSAM (confirma a linha de base a preservar)
  - Marcar como concluída quando os testes estiverem escritos, executados e passando
  - Feito em `tests/unit/test_preservation_lab02.py` (7 testes, 4 deles baseados em propriedades). Resultado no código atual: suíte completa com 728 passed e 11 skipped (os 11 exigem Docker), `node --test` com 78 passed. O teste de conteúdo dos passos compara com `origin/release/v0.3.0` (ou `PRESERVATION_BASE_REF`) e é pulado se a referência não existir, o que acontece no checkout raso do job de pytest do CI
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

- [ ] 4. Limpeza obrigatória e conferência na us-east-1
  - **PORTÃO**: executar sempre que a tarefa 2.2 criar recurso, com sucesso ou com falha, e antes de qualquer decisão ou documentação. Executar também se o teto de custo for atingido ou o tempo máximo de vida expirar
  - [ ] 4.1 Excluir a stack e esperar `DELETE_COMPLETE`
    - Excluir a stack de diagnóstico. Se `DELETE_FAILED`, ler os eventos, tratar o recurso que travou (por exemplo ENI do Glue ou security group em uso) e repetir
    - _Requirements: 2.6_
  - [ ] 4.2 Conferir que não sobrou nada na us-east-1
    - Buscar por tag `Diagnostico=jdbc-crawler` e por nome, lendo todas as páginas de cada resultado: instância RDS, snapshots (inclusive automáticos), secret (inclusive agendado para exclusão), security group, VPC endpoint, conexão, crawler e database do Glue, ENIs, Flow Logs, regra de Reachability Analyzer, objetos de teste no S3 e funções Lambda temporárias
    - _Requirements: 2.6, 3.6_
  - [ ] 4.3 Registrar o resultado da limpeza
    - Listar a Region e os escopos conferidos, o número de páginas lidas e o resultado (`leftoverResources = 0`)
    - Se algum recurso restar, relatar o recurso, a Region e o custo por hora, e avisar o mantenedor antes de seguir. Nunca declarar zero sobras com resultado parcial
    - Se uma chamada falhar com credencial expirada ou `AccessDenied`, relatar o erro e o que ele bloqueia. Não substituir por outra checagem
    - _Requirements: 2.6_

- [ ] 5. Correção: decisão e documentação do diagnóstico da prática JDBC

  - [ ] 5.1 Decidir o desfecho com base na evidência
    - **PRÉ-REQUISITO**: tarefa 4 concluída com `leftoverResources = 0`
    - Desfecho 1 (a prática funciona): ao menos uma tabela catalogada com a configuração validada e a causa registrada
    - Desfecho 2 (a prática não funciona): retirada confirmada, com a causa ou os achados descartados
    - Apresentar a evidência e a recomendação ao mantenedor. Se a escolha for ambígua, perguntar antes de seguir
    - _Bug_Condition: isBugCondition(X) onde X.sourceType = JDBC, X.connectionInVpc = true, X.driver ∈ {DEFAULT, CUSTOM} e X.causeConfirmed = false_
    - _Expected_Behavior: tablesCataloged >= 1 OR withdrawalConfirmed = true, com rootCauseRecorded, networkProven, adrWritten e leftoverResources = 0_
    - _Preservation: Módulo 02 atual, stack atual, quiz, CI e fluxo de PR inalterados_
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5_

  - [ ] 5.2 Confirmar a situação do ADR-0012 antes de numerar o ADR novo
    - Confirmar que o ADR-0012 está na `release/v0.3.0` e que o ADR novo é o ADR-0013
    - _Requirements: 2.4, 2.5_

  - [ ] 5.3 Escrever o ADR (os dois desfechos)
    - Desfecho 1: ADR novo que substitui o ADR-0012. O status do ADR-0012 passa a "Substituído por ADR-0013" e o índice `docs/adr/README.md` é atualizado
    - Desfecho 2: ADR que confirma a retirada, referencia o ADR-0012 e registra a causa confirmada ou os achados descartados
    - Citar o campo e o valor que explicam o resultado e a rodada de onde vieram
    - Em português do Brasil, sem travessão (em dash), sem ID de conta, sem credencial e sem instrução exclusiva do mantenedor
    - _Requirements: 2.3, 2.4, 2.5, 2.7_

  - [ ] 5.4 Atualizar o README e o conteúdo do módulo conforme o desfecho
    - Desfecho 1: adicionar o passo opcional ao Módulo 02 no padrão do ADR-0011 (`scenario.md`, `console.md`, `cli.md`, dicas, validador), com Aviso de custo e instrução de limpeza, usando só a configuração validada. Atualizar `labs/lab-02/metadata.json` e `docs/exam-coverage.json` se a cobertura das skills 2.2.5 e 1.2.2 mudar. Remover o item da seção "Melhorias futuras" do README
    - Desfecho 2: atualizar o item de "Melhorias futuras" com a causa ou os achados, ou removê-lo se a decisão for definitiva. Nenhum passo novo e nenhuma mudança no módulo
    - Manter o template de diagnóstico no repositório só se o mantenedor decidir; caso contrário, removê-lo do PR
    - _Requirements: 2.4, 2.5, 2.7, 3.1, 3.2, 3.3_

  - [ ] 5.5 Escrever o teste de texto público
    - **Property 3: Bug Condition** - Documentação pública sem conteúdo do mantenedor
    - Teste baseado em propriedade: para qualquer ADR, README, passo ou template criado ou alterado, não ocorrem `--admin`, profile SSO, ID de conta de 12 dígitos, chave de acesso, travessão nem pendência administrativa
    - Conferir que o texto está em português do Brasil
    - Rodar o teste e confirmar que passa nos documentos novos
    - _Requirements: 2.7_

  - [ ] 5.6 Verificar que o teste de exploração agora passa
    - **Property 1: Expected Behavior** - Crawler JDBC catalogado ou retirada confirmada com causa registrada
    - **IMPORTANTE**: reexecutar o MESMO teste da tarefa 2. Não escrever um teste novo
    - Conferir, com a evidência da tarefa 2 e da tarefa 4: tabela catalogada ou retirada confirmada, causa registrada, rede provada, ADR escrito e zero sobras
    - Se algum ponto exigir nova rodada na AWS, voltar à tarefa 1 e obter nova autorização e novo teto
    - **RESULTADO ESPERADO**: o teste PASSA (confirma que o defeito está resolvido)
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6_

  - [ ] 5.7 Verificar que os testes de preservação continuam passando
    - **Property 2: Preservation** - Módulo 02 e política do repositório inalterados
    - **IMPORTANTE**: reexecutar os MESMOS testes da tarefa 3. Não escrever testes novos
    - Conferir que `step-01` a `step-11`, `step-15` e `step-16` não têm diff, que `stack.yaml` não mudou (ou, no desfecho 1, não tem banco nem recurso cobrado por hora na prática obrigatória) e que a suíte completa passa
    - **RESULTADO ESPERADO**: os testes PASSAM (confirma ausência de regressão)
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

- [ ] 6. Checkpoint - Garantir que todos os testes passam
  - Garantir que a suíte local completa e os testes do `quiz.test.mjs` passam
  - Validar localmente cfn-lint e cfn-guard em qualquer template novo mantido no PR
  - Perguntar ao usuário se surgir dúvida

- [ ] 7. Entregar por PR e deixá-lo aberto até a aprovação do mantenedor
  - [ ] 7.1 Preparar a branch e o PR
    - Usar a branch `fix/20-jdbc-modulo-02` (criada a partir da `release/v0.3.0`) e commitar só os arquivos desta mudança, adicionados pelo nome. Não fazer push a `release/*`. O PR tem como destino a `release/v0.3.0`
    - Abrir o PR com o modelo de `.github/pull_request_template.md`, em português do Brasil, com: resumo do diagnóstico, causa confirmada (ou o que foi descartado), desfecho escolhido, resultado da limpeza na us-east-1 e custo gasto contra o teto
    - Usar `Closes #20` no corpo do PR
    - Sem `--admin`, profile SSO, ID de conta ou pendência administrativa no texto do PR
    - _Requirements: 2.4, 2.5, 2.7, 3.6_
  - [ ] 7.2 Aguardar os checks do PR
    - Esperar `cloudformation` (cfn-lint e cfn-guard), testes, CodeQL e gitleaks ficarem verdes. Se algum falhar, corrigir com novo commit e esperar de novo
    - _Requirements: 3.4_
  - [ ] 7.3 Pedir a aprovação e deixar o PR aberto
    - Avisar o mantenedor de que o PR está pronto e com checks verdes, e esperar a aprovação
    - **NÃO fazer o merge.** O merge e o fechamento da issue ficam com o mantenedor, depois da aprovação
    - Informar o link do PR e o estado dos checks no relatório final
    - _Requirements: 3.6_
