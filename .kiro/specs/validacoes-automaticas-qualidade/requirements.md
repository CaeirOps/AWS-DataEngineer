# Requirements Document

## Introduction

Este documento cobre os itens 1 e 2 da issue #24 da Plataforma de workshop DEA-C01: o Lint de conteúdo dos módulos e o Teste e2e na conta AWS. A decisão está registrada no ADR-0014.

O Lint de conteúdo é um script que lê os arquivos de conteúdo dos Módulos 00, 01 e 02. Ele é chamado por testes pytest que rodam dentro do job `tests` do CI, que já é um check obrigatório. Assim, o lint bloqueia o merge desde o primeiro dia, sem criar job novo nem alterar os checks obrigatórios do GitHub. A mesma entrega corrige o viés nas respostas corretas do quiz desses módulos e passa a verificá-lo. A conferência de links externos fica em um workflow semanal separado, que não bloqueia PR.

O Teste e2e é um script em `scripts/`, executado manualmente por quem mantém o repositório. Ele percorre as práticas dos Módulos 01 e 02, um módulo de cada vez, contra a conta AWS do executor. Em cada prática, o script valida pela trilha CLI antes da ação (esperando falha) e depois da ação (esperando acerto). Cada execução termina com teardown e conferência de sobras, e começa com a lista dos serviços e recursos que serão criados, seguida de confirmação explícita. O custo do desenvolvimento não é exibido ao mantenedor (ADR-0014). O Aviso de custo do produto, mostrado ao usuário final, não muda (ADR-0008).

Fora do escopo: o teste de interface com Playwright (issue #21), os demais itens da issue #24, os Módulos 03 em diante, a execução do Teste e2e no CI e o step 15 opcional do Módulo 01 (replicação entre Regions).

As tasks desta entrega ficam no `tasks.md` deste spec (`.kiro/specs/validacoes-automaticas-qualidade/tasks.md`). O PR será aberto para `release/v0.3.0` e não será integrado sem aprovação do mantenedor.

## Premissas

Os pontos abaixo ficaram em aberto na fase de esclarecimento. Cada um vale como premissa explícita até o mantenedor revisá-lo, exceto quando indicado como aprovado.

- **P1 (regras do Lint de conteúdo):** o conjunto de regras é: (a) cada `metadata.json` é JSON válido e referencia somente arquivos de step existentes; (b) toda imagem aponta para `assets/` do próprio módulo, em SVG ou PNG, com texto alternativo não vazio (Requirement 4.8 do spec existente); (c) todo link de preços usa somente endereços `https://aws.amazon.com/`; (d) nenhum conteúdo contém valor em USD (ADR-0008); (e) todo Destaque usa um dos quatro rótulos permitidos: "Na prova", "Custo", "Boas práticas" e "Atenção"; (f) toda questão do quiz segue o formato do parser: questão `single` tem exatamente uma alternativa correta e questão `multiple` tem duas ou mais alternativas corretas (Requirement 17.1 do spec existente), e toda alternativa correta existe entre as alternativas; (g) a regra QUIZ-EXPLICACAO, descrita no Requirement 5. Regras novas entram por mudança no código do lint, com teste.
- **P2 (limite do viés do quiz, aprovado):** o viés é medido pela posição da alternativa correta. O limite é de no máximo 40% das questões de um mesmo módulo com a resposta correta na mesma posição. Outros indícios de viés, como o tamanho da alternativa, não fazem parte desta entrega.
- **P3 (conta e Region do Teste e2e):** o Teste e2e usa o profile definido em `AWS_PROFILE` e a Region de `AWS_DEFAULT_REGION`, como `start.py`. O executor é dono da conta e autoriza a criação e a remoção de recursos nela.
- **P4 (nome do spec):** a feature chama-se `validacoes-automaticas-qualidade`, e as tasks ficam no `tasks.md` deste mesmo spec. A decisão anterior mandava registrá-las no spec `aws-data-engineer-workshop`; ela foi revista e não vale mais.

## Glossary

- **Plataforma**: a aplicação local de workshop descrita no spec `aws-data-engineer-workshop`.
- **Módulo**: unidade de conteúdo em `labs/lab-NN/`, com `metadata.json`, steps, assets e templates do CloudFormation.
- **Módulos_Alvo_Lint**: os Módulos 00, 01 e 02 (`labs/lab-00`, `labs/lab-01`, `labs/lab-02`).
- **Módulos_Alvo_E2E**: os Módulos 01 e 02.
- **Lint_de_Conteúdo**: script Python que verifica os arquivos de conteúdo dos Módulos_Alvo_Lint conforme as regras da premissa P1.
- **Violação**: uma ocorrência que descumpre uma regra do Lint_de_Conteúdo, identificada por arquivo, linha quando existir, regra e mensagem.
- **Quiz**: a Verificação de conhecimento de um Módulo, corrigida no servidor (ADR-0009).
- **Alternativa**: uma opção de resposta de uma questão do Quiz, composta por texto, explicação e marcação de correta ou incorreta.
- **Viés_do_Quiz**: concentração da alternativa correta na mesma posição, medida conforme a premissa P2.
- **QUIZ-EXPLICACAO**: regra do Lint_de_Conteúdo que exige que a explicação de cada Alternativa comece com "Correta." quando a Alternativa é correta e com "Incorreta." quando é incorreta.
- **CI**: o workflow `.github/workflows/ci.yml` do GitHub Actions.
- **Job_Tests**: o job `tests` do CI, já configurado como check obrigatório do GitHub.
- **Workflow_de_Links**: workflow semanal separado do CI que confere os links externos do conteúdo e não bloqueia PR.
- **Teste_E2E**: script em `scripts/` que executa as práticas de um Módulo_Alvo_E2E na conta AWS do executor.
- **Prática**: step `task` de um Módulo que cria ou altera recursos na conta AWS e tem validador na Plataforma.
- **Prática_Opcional_Excluída**: o step 15 do Módulo 01, que trata da replicação entre Regions.
- **Executor**: pessoa que roda o Teste_E2E manualmente na própria máquina.
- **Lista_de_Recursos**: texto do e2e com a Region, os serviços, a stack e os recursos fora da stack que a execução cria. Não mostra custo nem links de preços. O Aviso de custo do produto (serviços e links oficiais de preços, sem valores em USD, ADR-0008) é outro texto e não muda.
- **Teardown**: remoção de todos os recursos criados pelo Teste_E2E em um Módulo.
- **Sobras**: recursos criados pelo Teste_E2E que continuam existindo na conta após o Teardown.
- **Python_Principal**: o interpretador Python do ambiente virtual do repositório principal (`.venv/bin/python`).
- **Release_Ativa**: a branch `release/v0.3.0`.
- **Mantenedor**: pessoa responsável pelo repositório, que aprova o PR.

## Requirements

### Requirement 1: Registro da decisão em ADR

**User Story:** Como mantenedor, quero a decisão sobre o lint e o teste e2e registrada em um ADR, para que o critério de qualidade fique rastreável.

#### Acceptance Criteria

1. THE Plataforma SHALL conter o arquivo `docs/adr/0014-validacoes-automaticas-de-qualidade.md` no formato dos ADRs existentes, com Status, Data, Contexto, Decisão, Alternativas rejeitadas e Consequências.
2. THE ADR-0014 SHALL registrar o escopo dos Módulos_Alvo_Lint, o escopo dos Módulos_Alvo_E2E, a execução do Lint_de_Conteúdo dentro do Job_Tests, o Workflow_de_Links não bloqueante e o caráter manual do Teste_E2E.
3. THE ADR-0014 SHALL registrar a exclusão da Prática_Opcional_Excluída do Teste_E2E do MVP e os motivos: a prática é opcional, gera custo e usa duas Regions.
4. THE índice `docs/adr/README.md` SHALL listar o ADR-0014.

### Requirement 2: Lint de conteúdo dos módulos

**User Story:** Como mantenedor, quero que o conteúdo dos Módulos 00, 01 e 02 seja verificado automaticamente, para que erros de conteúdo não cheguem à release.

#### Acceptance Criteria

1. WHEN o Executor roda `.venv/bin/python scripts/lint_content.py`, THE Lint_de_Conteúdo SHALL verificar todos os arquivos de conteúdo de cada um dos Módulos_Alvo_Lint conforme as regras da premissa P1.
2. WHEN o Lint_de_Conteúdo encontra uma Violação, THE Lint_de_Conteúdo SHALL imprimir uma linha com arquivo, linha quando existir, identificador da regra e mensagem.
3. IF o Lint_de_Conteúdo encontra ao menos uma Violação, THEN THE Lint_de_Conteúdo SHALL encerrar com código de saída diferente de zero.
4. WHEN o Lint_de_Conteúdo não encontra Violação, THE Lint_de_Conteúdo SHALL encerrar com código de saída 0.
5. IF um dos Módulos_Alvo_Lint não existir no diretório `labs/`, THEN THE Lint_de_Conteúdo SHALL encerrar com código de saída diferente de zero e informar o Módulo ausente.
6. THE Lint_de_Conteúdo SHALL usar somente a biblioteca padrão do Python, sem chamar a AWS nem a rede.
7. THE Lint_de_Conteúdo SHALL ter testes automatizados em `tests/` com um exemplo que passa e um exemplo que falha para cada regra da premissa P1.

### Requirement 3: Lint bloqueante pelo job de testes existente

**User Story:** Como mantenedor, quero que o lint bloqueie o merge pelo check obrigatório que já existe, para que a proteção valha desde o primeiro dia sem alterar a configuração do GitHub.

#### Acceptance Criteria

1. THE suíte de testes em `tests/` SHALL conter testes pytest que executam o Lint_de_Conteúdo sobre os Módulos_Alvo_Lint e falham quando o lint registra ao menos uma Violação.
2. WHEN um push ou um pull request aciona o CI, THE Job_Tests SHALL executar os testes do Lint_de_Conteúdo junto com o restante da suíte.
3. IF o Lint_de_Conteúdo registrar uma Violação, THEN THE Job_Tests SHALL terminar como falho.
4. THE entrega SHALL manter o CI sem job novo e sem alteração na lista de checks obrigatórios do GitHub.
5. THE testes do Lint_de_Conteúdo SHALL rodar sem credenciais AWS e sem acesso à rede.

### Requirement 4: Conferência semanal de links externos

**User Story:** Como mantenedor, quero que os links externos do conteúdo sejam conferidos toda semana, para que links quebrados sejam detectados sem travar PRs.

#### Acceptance Criteria

1. THE Plataforma SHALL conter um Workflow_de_Links em `.github/workflows/` acionado por agendamento semanal e por acionamento manual.
2. WHEN o Workflow_de_Links roda, THE Workflow_de_Links SHALL conferir os links externos dos arquivos de conteúdo dos Módulos_Alvo_Lint.
3. IF um link externo não responder com sucesso, THEN THE Workflow_de_Links SHALL marcar a execução como falha e listar o link e o arquivo de origem.
4. THE Workflow_de_Links SHALL ficar fora da lista de checks obrigatórios e SHALL ser independente do CI.
5. THE Workflow_de_Links SHALL rodar sem credenciais AWS.

### Requirement 5: Regra QUIZ-EXPLICACAO

**User Story:** Como estudante, quero que cada explicação do quiz diga logo se a alternativa está correta ou incorreta, para que eu entenda o motivo sem ambiguidade.

#### Acceptance Criteria

1. WHEN o Lint_de_Conteúdo verifica uma Alternativa correta, THE Lint_de_Conteúdo SHALL exigir que a explicação comece com "Correta.".
2. WHEN o Lint_de_Conteúdo verifica uma Alternativa incorreta, THE Lint_de_Conteúdo SHALL exigir que a explicação comece com "Incorreta.".
3. IF a explicação de uma Alternativa não começar com o prefixo exigido, THEN THE Lint_de_Conteúdo SHALL registrar uma Violação da regra QUIZ-EXPLICACAO com Módulo, questão e Alternativa.
4. THE CONTRIBUTING SHALL descrever, na seção "Como escrever um módulo", a convenção de começar cada explicação com "Correta." ou "Incorreta.".
5. THE Quizzes dos Módulos_Alvo_Lint SHALL passar pela regra QUIZ-EXPLICACAO sem Violação.

### Requirement 6: Correção do viés das respostas do quiz

**User Story:** Como estudante, quero que a resposta correta do quiz não siga um padrão previsível, para que eu estude o conteúdo em vez de adivinhar pela posição.

#### Acceptance Criteria

1. WHEN o Lint_de_Conteúdo verifica o Quiz de um Módulo_Alvo_Lint, THE Lint_de_Conteúdo SHALL calcular a fração de questões com a alternativa correta em cada posição.
2. IF a fração de questões com a resposta correta na mesma posição superar o limite da premissa P2 em um Módulo, THEN THE Lint_de_Conteúdo SHALL registrar uma Violação que informe o Módulo, a posição e a fração medida.
3. THE Plataforma SHALL conter, nos Módulos_Alvo_Lint, Quizzes que não geram Violação de Viés_do_Quiz.
4. WHEN a posição de uma Alternativa correta é alterada para corrigir o Viés_do_Quiz, THE Plataforma SHALL mover a Alternativa inteira, com texto e explicação, e atualizar o campo `correct` da questão.
5. THE suíte de testes SHALL conter um teste que confirma que a nota de cada questão reordenada não mudou, comparando a correção da mesma seleção de Alternativas antes e depois da reordenação.
6. THE Quiz corrigido SHALL continuar sendo avaliado no servidor, sem expor o gabarito ao navegador antes da resposta (ADR-0009).
7. THE suíte de testes da Plataforma SHALL continuar passando após a correção do Viés_do_Quiz.

### Requirement 7: Script de teste e2e na conta AWS

**User Story:** Como mantenedor, quero um script de ponta a ponta que percorra as práticas na conta AWS, para que eu detecte templates e validadores quebrados antes da release.

#### Acceptance Criteria

1. THE Teste_E2E SHALL ser um script em `scripts/`, executado por linha de comando pelo Executor.
2. THE Teste_E2E SHALL aceitar como argumento obrigatório o número de um único Módulo entre os Módulos_Alvo_E2E.
3. IF o argumento não identificar um dos Módulos_Alvo_E2E, THEN THE Teste_E2E SHALL encerrar com código de saída diferente de zero, antes de criar qualquer recurso, e listar os valores aceitos.
4. WHEN o Executor roda o Teste_E2E para um Módulo, THE Teste_E2E SHALL executar as Práticas do Módulo e acionar a validação de cada step `task` pela API da Plataforma.
5. THE Teste_E2E SHALL excluir a Prática_Opcional_Excluída da execução.
6. WHEN o Teste_E2E termina, THE Teste_E2E SHALL imprimir, por step, o resultado (passou ou falhou), e SHALL encerrar com código 0 somente se todos os steps passaram e o Teardown não deixou Sobras.
7. THE Teste_E2E SHALL processar um Módulo por execução, sem executar os dois Módulos_Alvo_E2E em paralelo nem em sequência no mesmo comando.
8. THE CI SHALL excluir o Teste_E2E da execução automática.
9. THE suíte de testes SHALL conter um teste de unidade obrigatório, com dependências falsas (sem AWS, Docker nem rede), que simula `KeyboardInterrupt` durante o deploy e durante os steps do Teste_E2E e confirma que o Teardown e a conferência de Sobras são chamados e que o código de saída é 130.
10. WHERE o Executor quiser conferir o Ctrl+C real, THE conferência manual SHALL ser opcional (durante o deploy e durante os steps de um Módulo_Alvo_E2E) e SHALL ser citada no corpo do PR, com o resultado ou com a indicação de que não foi feita.
11. WHERE o Executor passar `--sem-docker` (ADR-0014, decisão 8), THE Teste_E2E SHALL subir a aplicação como processo local (`app.server:create_app`) somente em `127.0.0.1:5052`, sem `start.py` nem Docker Compose, e SHALL chamar a mesma API com os mesmos cabeçalhos; o modo Docker SHALL continuar sendo o padrão.
12. WHERE `--sem-docker` estiver ativo, THE Teste_E2E SHALL aceitar somente credenciais temporárias (`AWS_SESSION_TOKEN` ou um provedor que renova a sessão), SHALL recusar chaves de longa duração com código de saída 3 antes de criar qualquer recurso (ADR-0002) e SHALL definir `WORKSHOP_CREDENTIALS_EXPIRATION` a partir da expiração real das credenciais, sem valor fixo.
13. THE suíte de testes SHALL cobrir o modo `--sem-docker` com dependências falsas (sem AWS, Docker nem rede): as pré-condições, a recusa de chaves de longa duração, a expiração e o encerramento do processo no `finally`, inclusive com `KeyboardInterrupt`.

### Requirement 8: Validação antes e depois de cada prática

**User Story:** Como mantenedor, quero que o teste prove que cada validador detecta o erro e aprova o acerto, para que um validador que aprova qualquer coisa seja detectado.

#### Acceptance Criteria

1. WHEN o Teste_E2E executa uma Prática pela trilha CLI, THE Teste_E2E SHALL acionar a validação antes da ação da Prática e confirmar que o resultado é falha.
2. WHEN o Teste_E2E conclui a ação da Prática pela trilha CLI, THE Teste_E2E SHALL acionar a validação novamente e confirmar que o resultado é acerto.
3. IF a validação aprovar a Prática antes da ação, THEN THE Teste_E2E SHALL registrar o step como falho com a indicação de que o validador aprova sem a ação.
4. IF a validação reprovar a Prática depois da ação, THEN THE Teste_E2E SHALL registrar o step como falho com a mensagem retornada pelo validador.
5. WHERE a Prática define um erro de propósito, THE Teste_E2E SHALL executar o erro, confirmar que a validação reprova e confirmar que a validação aprova após a correção.
6. THE documentação do Teste_E2E SHALL citar como fontes desta exigência o ADR-0011 ("cada prática pela trilha CLI com falha antes e acerto depois") e o item 2 da issue #24.

### Requirement 9: Lista de recursos e confirmação antes do teste e2e

**User Story:** Como executor, quero saber quais serviços e recursos serão criados antes de qualquer criação, para que eu decida se rodo o teste.

#### Acceptance Criteria

1. WHEN o Executor roda o Teste_E2E com um Módulo válido, THE Teste_E2E SHALL exibir a Lista_de_Recursos do Módulo antes de criar qualquer recurso na conta AWS.
2. THE Lista_de_Recursos exibida pelo Teste_E2E SHALL conter a Region, os serviços, a stack e os recursos criados fora da stack, sem valores em USD, sem estimativa de custo e sem links de preços.
3. WHEN a Lista_de_Recursos é exibida, THE Teste_E2E SHALL pedir confirmação explícita do Executor antes de prosseguir.
4. IF o Executor não confirmar, THEN THE Teste_E2E SHALL encerrar com código de saída diferente de zero sem criar recurso algum.
5. THE Teste_E2E SHALL obter os nomes dos serviços da mesma fonte usada pela Plataforma (`cost_notice` carregado por `LabCatalog`), sem duplicar a lista no script.

### Requirement 10: Teardown e conferência de sobras

**User Story:** Como executor, quero que o teste remova o que criou e confira se sobrou algo, para que eu não pague por recursos esquecidos.

#### Acceptance Criteria

1. WHEN as Práticas de um Módulo terminam, com sucesso ou com falha, THE Teste_E2E SHALL executar o Teardown dos recursos criados.
2. IF um step falhar durante a execução, THEN THE Teste_E2E SHALL executar o Teardown antes de encerrar.
3. IF o Executor interromper o script com Ctrl+C, THEN THE Teste_E2E SHALL executar o Teardown antes de encerrar.
4. WHEN o Teardown termina, THE Teste_E2E SHALL conferir na conta AWS se algum recurso criado continua existindo, usando a lista de recursos do Módulo.
5. IF a conferência encontrar Sobras, THEN THE Teste_E2E SHALL imprimir o tipo e o identificador de cada Sobra, informar como removê-la manualmente e encerrar com código de saída diferente de zero.
6. WHEN a conferência não encontra Sobras, THE Teste_E2E SHALL imprimir a confirmação de que nenhuma Sobra foi encontrada.
7. THE Teste_E2E SHALL remover somente recursos que ele mesmo criou, identificados por nome ou tag do Módulo e da execução.

### Requirement 11: Ambiente de execução do teste e2e

**User Story:** Como executor, quero um ambiente de execução previsível, para que o teste não conflite com outras ferramentas da minha máquina.

#### Acceptance Criteria

1. THE documentação do Teste_E2E SHALL instruir a execução com o Python_Principal.
2. WHEN o Teste_E2E sobe a Plataforma, THE Teste_E2E SHALL usar a porta 5052 do host, definida por `WORKSHOP_PORT=5052`.
3. IF a porta 5052 estiver ocupada, THEN THE Teste_E2E SHALL encerrar com código de saída diferente de zero e informar o conflito, antes de criar qualquer recurso.
4. IF as credenciais do profile em `AWS_PROFILE` forem inválidas, expiradas ou de longa duração, THEN THE Teste_E2E SHALL encerrar com código de saída diferente de zero e orientar o uso de AWS IAM Identity Center (SSO) ou `aws login`, antes de criar qualquer recurso.
5. THE Teste_E2E SHALL imprimir somente a conta, a Region e o profile em uso, sem imprimir credenciais.
6. WHEN o Teste_E2E termina, THE Teste_E2E SHALL encerrar os containers que ele subiu.

### Requirement 12: Entrega por PR na release

**User Story:** Como mantenedor, quero que a entrega siga o gitflow do projeto, para que nada entre na release sem a minha aprovação.

#### Acceptance Criteria

1. THE entrega SHALL ser feita em uma branch criada a partir da Release_Ativa.
2. THE PR da entrega SHALL ter a Release_Ativa como branch de destino.
3. WHEN o PR é aberto, THE entrega SHALL ser rebaseada sobre `origin/release/v0.3.0`.
4. IF o rebase gerar conflito em um arquivo de `.kiro/specs/` (por exemplo, `aws-data-engineer-workshop/tasks.md`, que a sessão do Módulo 03 também edita), THEN THE entrega SHALL resolver o conflito preservando as linhas que já existem na Release_Ativa, sem apagar nem reescrever as da sessão do Módulo 03.
5. THE commits da entrega SHALL seguir Conventional Commits e conter `Signed-off-by` (DCO).
6. WHILE o Mantenedor não tiver aprovado o PR, THE PR SHALL permanecer sem merge.
7. THE documentação do repositório (README e CONTRIBUTING) SHALL descrever como rodar o Lint_de_Conteúdo e o Teste_E2E.
8. THE corpo do PR SHALL registrar que o Workflow_de_Links só poderá ser executado (por `workflow_dispatch` e por agendamento) depois de chegar à branch padrão (`main`), e que a verificação dele acontece depois dessa chegada.

### Requirement 13: Registro das tasks no spec da feature

**User Story:** Como mantenedor, quero as tasks desta entrega no `tasks.md` deste spec, para que requisitos, design e plano da feature fiquem juntos.

#### Acceptance Criteria

1. THE tasks da entrega SHALL ser registradas em `.kiro/specs/validacoes-automaticas-qualidade/tasks.md`, com numeração própria (tasks 1, 2, 3 e subtasks 1.1, 1.2).
2. THE tasks SHALL referenciar os Requirements deste documento pelo número (por exemplo, `7.9`).
3. THE tasks SHALL deixar fora o teste de interface com Playwright (issue #21).
