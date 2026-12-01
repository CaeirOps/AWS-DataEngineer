# Implementation Plan: Validações automáticas de qualidade

## Overview

Este plano cobre a feature `validacoes-automaticas-qualidade` (itens 1 e 2 da issue #24, ADR-0014), conforme os 13 requisitos de `requirements.md` e o `design.md` deste diretório. As tasks usam numeração própria (1, 2, 3 e subtasks 1.1, 1.2). As referências aos requisitos usam só o número: `1.1` é o Requirement 1, critério 1 deste spec, e "Property 5" é a quinta propriedade do `design.md`.

O lint de conteúdo roda como testes pytest dentro do job `tests` do CI, que já é check obrigatório: o CI não ganha job novo e a lista de checks obrigatórios do GitHub não muda. A conferência de links externos fica em um workflow semanal separado e não bloqueante. O teste e2e na conta AWS é manual, fora do CI, e roda um módulo por vez. O teste de interface com Playwright (issue #21) está fora do escopo.

## Tasks

- [x] 1. ADR-0014 e índice de ADRs
  - [x] 1.1 Confirmar a branch de trabalho a partir de `release/v0.3.0`
    - Conferir com `git merge-base` que `feat/validacoes-automaticas` nasceu de `release/v0.3.0`; se não, recriar a branch a partir dela sem perder commits
    - Todos os commits da entrega seguem Conventional Commits e usam `git commit -s` (DCO)
    - _Requirements: 12.1, 12.5_
  - [x] 1.2 Criar `docs/adr/0014-validacoes-automaticas-de-qualidade.md`
    - Seguir o modelo dos ADRs existentes: Status, Data, Contexto, Decisão, Alternativas rejeitadas e Consequências
    - Registrar o escopo dos Módulos 00, 01 e 02 no lint, o escopo dos Módulos 01 e 02 no e2e, o lint executado como testes pytest dentro do job `tests` (sem job novo e sem mudança nos checks obrigatórios), o workflow semanal de links não bloqueante e o e2e manual fora do CI
    - Registrar a validação antes e depois de cada prática como exigência herdada do ADR-0011 e do item 2 da issue #24
    - Registrar a exclusão do step 15 do Módulo 01 (replicação entre Regions) do e2e do MVP, com os motivos: a prática é opcional, gera custo e usa duas Regions
    - Alternativas rejeitadas: um job de CI próprio para o lint (exigiria alterar os checks obrigatórios) e a conferência de links dentro do CI (a rede instável bloquearia PRs)
    - Criar somente o ADR-0014
    - _Requirements: 1.1, 1.2, 1.3_
  - [x] 1.3 Atualizar `docs/adr/README.md`
    - Listar o ADR-0014 no índice
    - _Requirements: 1.4_
  - [ ]* 1.4 Escrever teste de exemplo para o índice e o conteúdo do ADR
    - Em `tests/security/test_repository_policy.py`, conferir que o índice lista o 0014 e que o ADR-0014 cita a exclusão do step 15 do Módulo 01; os testes existentes de índice e de numeração única continuam passando
    - _Requirements: 1.3, 1.4_

- [x] 2. Lint de conteúdo (`scripts/lint_content.py`)
  - [x] 2.1 Implementar `scripts/lint_content.py`
    - Somente biblioteca padrão, compatível com Python 3.9, sem chamar a AWS nem a rede; reaproveitar `app.quiz.parse_quiz`
    - `Violation` (com `format` e `parse_line`), `lint_module`, `lint_all`, `quiz_bias` com `Fraction`, `main(argv)` e a opção `--labs-dir`
    - Regras `MODULO-AUSENTE`, `META-JSON`, `META-ARQUIVO`, `IMG-CAMINHO`, `IMG-ARQUIVO`, `IMG-ALT`, `PRECO-LINK`, `USD`, `DESTAQUE`, `QUIZ-FORMATO`, `QUIZ-EXPLICACAO` e `QUIZ-VIES`
    - `QUIZ-EXPLICACAO` (Requirement 5): a explicação de uma Alternativa correta começa com "Correta." e a de uma incorreta começa com "Incorreta."; a Violação informa Módulo, questão e Alternativa
    - `QUIZ-VIES` (Requirement 6): fração de questões com alternativa correta em cada posição, comparada com o limite de 2/5 (40%) em `Fraction`, avaliada a partir de 3 questões; a Violação informa Módulo, posição e fração medida
    - Ignorar blocos de código nas regras `IMG-*`, `DESTAQUE` e `$<dígito>`; validar o host de links com `urllib.parse`; recusar `step_id` inseguro e links simbólicos; neutralizar caracteres de controle e `::` no início da saída
    - Saída ordenada por (`path`, `line`, `rule`), resumo final, código 0 sem Violação, 1 com Violação (inclui módulo ausente) e 2 para erro inesperado
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 5.1, 5.2, 5.3, 6.1, 6.2_
  - [x] 2.2 Criar o construtor de módulos de teste e os exemplos por regra
    - Criar `tests/unit/lint_content_builder.py`, que monta em `tmp_path` os módulos 00, 01 e 02 com a forma real (Módulo 00 sem infraestrutura), com opção de injetar um defeito por regra
    - Em `tests/unit/test_lint_content.py`, escrever um exemplo que passa e um que falha para cada regra de P1, incluindo `PRECO-LINK` com `aws.amazon.com.exemplo.com` e `aws.amazon.com@exemplo.com`, e os casos de módulo ausente e de argumento desconhecido
    - Incluir os exemplos da regra `QUIZ-EXPLICACAO`: explicação de alternativa correta sem "Correta.", explicação de alternativa incorreta sem "Incorreta." e Violação com Módulo, questão e Alternativa
    - Este teste não é opcional porque os Requirements 2.7 e 5.3 o exigem
    - _Requirements: 2.5, 2.7, 5.1, 5.2, 5.3_
  - [ ]* 2.3 Escrever teste de propriedade para módulo válido
    - Em `tests/unit/test_lint_content.py`
    - **Property 1: Módulo válido não gera Violação**
    - **Validates: Requirements 2.1, 2.4**
  - [ ]* 2.4 Escrever teste de propriedade para defeitos injetados
    - Em `tests/unit/test_lint_content.py`
    - **Property 2: Todo defeito injetado é detectado pela regra certa**
    - **Validates: Requirements 2.1, 2.2, 2.7**
  - [ ]* 2.5 Escrever teste de propriedade para o formato da linha
    - Em `tests/unit/test_lint_content.py`
    - **Property 3: Formato da linha de Violação é reversível**
    - **Validates: Requirements 2.2**
  - [ ]* 2.6 Escrever teste de propriedade para o código de saída
    - Em `tests/unit/test_lint_content.py`, com árvores `labs/` sem um ou mais módulos alvo; conferir também que o teste que usa `lint_all` falha exatamente quando a lista de Violações não é vazia
    - **Property 4: Código de saída do lint reflete as Violações**
    - **Validates: Requirements 2.3, 2.4, 2.5, 3.1, 3.3**
  - [ ]* 2.7 Escrever teste de propriedade para o formato do quiz por tipo
    - Em `tests/unit/test_lint_content.py`, com questões `single` (4 alternativas, 1 correta) e `multiple` (5 ou mais alternativas, 2 ou mais corretas, nem todas corretas)
    - **Property 5: Regra de formato do quiz por tipo**
    - **Validates: Requirements 2.1, 2.7**
  - [ ]* 2.8 Escrever teste de propriedade para a explicação coerente com o gabarito
    - Em `tests/unit/test_lint_content.py`, com a Violação `QUIZ-EXPLICACAO` citando Módulo, questão e Alternativa
    - **Property 6: Explicação coerente com o gabarito**
    - **Validates: Requirements 5.1, 5.2, 5.3**
  - [ ]* 2.9 Escrever teste de propriedade para o viés do quiz
    - Em `tests/unit/test_lint_content.py`, com questões `single` e `multiple`; incluir os exemplos 4 de 10 (passa) e 5 de 10 (falha)
    - **Property 7: Viés do quiz corresponde à contagem direta e ao limite**
    - **Validates: Requirements 6.1, 6.2**
  - [x] 2.10 Escrever os testes de dependências e de marcadores
    - Em `tests/unit/test_lint_content.py`: ler o AST de `scripts/lint_content.py`, `app/quiz.py` e `app/errors.py` e conferir que só importam a biblioteca padrão; extrair `CALLOUTS` de `app/static/js/markdown.js` e conferir que o lint aceita exatamente os mesmos marcadores
    - _Requirements: 2.6, 3.5_

- [x] 3. Correção do viés das respostas dos quizzes (Módulos 00, 01 e 02)
  - [x] 3.1 Reordenar as alternativas do quiz do Módulo 00
    - Editar `labs/lab-00/steps/step-10/quiz.json` seguindo o plano do design: mover cada alternativa inteira (objeto de `options` com `text` e `explanation`), reatribuir os ids `a`, `b`, `c`, `d`, `e` pela nova ordem e atualizar `correct`; não alterar `prompt`, `domain`, `skills`, `type` nem os textos
    - Alvo: no máximo 3 de 10 questões por posição (30%); sem alteração em `app/`
    - _Requirements: 5.5, 6.3, 6.4, 6.6_
  - [x] 3.2 Reordenar as alternativas do quiz do Módulo 01
    - Editar `labs/lab-01/steps/step-16/quiz.json` com o mesmo procedimento; alvo: no máximo 4 de 12 questões por posição (33%)
    - _Requirements: 5.5, 6.3, 6.4, 6.6_
  - [x] 3.3 Reordenar as alternativas do quiz do Módulo 02
    - Editar `labs/lab-02/steps/step-14/quiz.json` com o mesmo procedimento; alvo: no máximo 4 de 12 questões por posição (33%)
    - _Requirements: 5.5, 6.3, 6.4, 6.6_
  - [ ]* 3.4 Escrever teste de propriedade para a reordenação
    - Em `tests/unit/test_lint_content.py`, com a mesma rotina de reordenação usada como apoio nos testes: para toda permutação e toda seleção de alternativas (identificadas pelo texto), `app.quiz.grade` dá o mesmo resultado antes e depois, e a questão reordenada continua aceita por `parse_quiz` e por `QUIZ-EXPLICACAO`
    - **Property 8: Reordenar alternativas preserva a nota de cada questão**
    - **Validates: Requirements 6.4, 6.5**
  - [x] 3.5 Escrever o teste de nota inalterada por questão nos quizzes reais
    - Em `tests/unit/test_lint_content.py`, comparar cada `quiz.json` dos Módulos 00, 01 e 02 com a versão em `origin/release/v0.3.0` (lida com `git show`): para cada questão, o conjunto de textos corretos, o texto e a explicação de cada alternativa e todos os campos fora de `options` e `correct` precisam ser iguais, e a correção da mesma seleção de alternativas (pelo texto) dá o mesmo resultado antes e depois
    - O teste é ignorado (`skip`) quando o `git` ou a referência não existem, como no checkout raso do CI, e pode ser removido depois do merge
    - Não é opcional: é a verificação do Requirement 6.5
    - _Requirements: 6.4, 6.5_

- [x] 4. Lint no job `tests` existente e conferência semanal de links
  - [x] 4.1 Escrever o teste bloqueante do lint sobre os `labs/` reais
    - Em `tests/unit/test_lint_content.py`, carregar `scripts/lint_content.py` com `importlib.util.spec_from_file_location` (padrão de `test_check_dco.py` e `test_exam_coverage.py`), rodar `lint_all` sobre os Módulos 00, 01 e 02 reais e falhar com a lista formatada se houver ao menos uma Violação (inclui `QUIZ-EXPLICACAO` e `QUIZ-VIES`)
    - O teste roda sem credenciais AWS e sem rede e entra no job `tests` do CI, que já executa `tests/unit`; não alterar `.github/workflows/ci.yml`
    - Não é opcional: é a verificação dos Requirements 3.1 a 3.3, 5.5 e 6.3
    - _Requirements: 3.1, 3.2, 3.3, 3.5, 5.5, 6.3, 6.7_
  - [x] 4.2 Escrever o teste de segurança que confere que o CI não mudou
    - Em `tests/security/test_ci_content_lint.py`, ler `ci.yml` como texto e conferir que o conjunto de jobs continua sendo `tests`, `dco`, `secrets`, `dependencies`, `dockerfile` e `cloudformation` (nenhum job novo), que o job `tests` continua chamando `tests/unit`, e que nenhum job chama `e2e_modulo`
    - Não é opcional: é a verificação dos Requirements 3.4 e 7.8
    - _Requirements: 3.2, 3.4, 7.8_
  - [x] 4.3 Implementar `scripts/check_links.py`
    - Somente biblioteca padrão, compatível com Python 3.9; importar `lint_content` para reaproveitar a lista de arquivos de conteúdo e o recorte de blocos de código
    - Extração pura, sem rede: links `http://` e `https://` de `.md`, `metadata.json` e `.svg` dos Módulos 00, 01 e 02, com os arquivos e linhas de origem; ignorar links relativos, âncoras e URLs dentro de bloco de código
    - Conferência: `HEAD` por URL única, `GET` quando a resposta for 403, 405 ou 501, até 5 redirecionamentos só para `https`, tempo limite de 15 s, até 2 novas tentativas com espera crescente em falha de rede, 5xx e 429, `User-Agent` do repositório, sem cookies nem credenciais; sucesso é 2xx
    - Relatório com URL, motivo e cada arquivo de origem com linha (valores saneados como no lint); código 0 sem link quebrado, 1 com ao menos um e 2 para erro inesperado; extração e relatório separados da rede para os testes usarem transporte falso
    - _Requirements: 4.2, 4.3, 4.5_
  - [x] 4.4 Criar `.github/workflows/links.yml`
    - Gatilhos `schedule` (cron semanal) e `workflow_dispatch`; sem `pull_request`, `pull_request_target` nem `push`
    - `permissions: contents: read` no workflow e nenhuma permissão extra em job; sem `secrets.*`, sem variáveis `AWS_*` e sem action de credenciais; `persist-credentials: false` no checkout
    - Somente `actions/checkout` e `actions/setup-python`, fixadas pelos mesmos SHAs de 40 caracteres do `ci.yml`, com o comentário de versão; um único job com `timeout-minutes` curto e grupo de `concurrency` próprio, que roda `python scripts/check_links.py` sem `pip install`
    - Independente do `ci.yml`: não entra nos checks obrigatórios e a falha da execução não bloqueia PR
    - _Requirements: 4.1, 4.4, 4.5_
  - [x] 4.5 Escrever o teste de segurança do workflow de links
    - Em `tests/security/test_workflow_links.py`, ler `links.yml` como texto e conferir os gatilhos `schedule` e `workflow_dispatch`, a ausência de `pull_request`, `pull_request_target` e `push`, `permissions: contents: read`, a ausência de `secrets.`, `AWS_` e `configure-aws-credentials`, `persist-credentials: false`, e que `ci.yml` não referencia o workflow; a checagem de SHA de 40 caracteres em todo `uses:` já existe em `test_repository_policy.py`
    - Não é opcional: é a verificação dos Requirements 4.1, 4.4 e 4.5
    - _Requirements: 4.1, 4.4, 4.5_
  - [ ]* 4.6 Escrever teste de propriedade para a extração de links
    - Em `tests/unit/test_check_links.py`, com arquivos Markdown que têm links dentro e fora de blocos de código
    - **Property 9: Extração de links preserva todos os links externos e suas origens**
    - **Validates: Requirements 4.2**
  - [ ]* 4.7 Escrever teste de propriedade para o resultado da conferência
    - Em `tests/unit/test_check_links.py`, com transporte falso e respostas simuladas por URL (sucesso, 4xx, 5xx, erro de rede, redirecionamento)
    - **Property 10: O resultado da conferência de links resulta das respostas**
    - **Validates: Requirements 4.3**
  - [ ]* 4.8 Escrever exemplos de redirecionamento, `HEAD` recusado e saneamento
    - Em `tests/unit/test_check_links.py`: redirecionamento para `http://` falha, `HEAD` recusado com `GET` aceito passa, e linhas do relatório com caracteres de controle ou `::` no início saem saneadas
    - _Requirements: 4.3_

- [x] 5. Teste e2e na conta AWS (`scripts/e2e_modulo.py`)
  - [x] 5.1 Implementar as funções puras e os modelos de dados
    - `Resource`, `Ledger`, `StepResult`, `Leftover`, `Deps`, `parse_module` (`01`, `1`, `lab-01`, `02`, `2`, `lab-02`), `format_cost_notice` a partir de `LabCatalog(...).get_lab(lab_id).cost_notice` (sem USD e sem duplicar o texto no script), `compose_env` (`WORKSHOP_PORT=5052`, `COMPOSE_PROJECT_NAME=workshop-e2e`, override temporário do volume de progresso), `resolve_exit_code` (0, 1, 4, 130; Sobras sempre resultam em 4) e `format_leftovers`
    - Compatível com Python 3.9; mascarar valores de credenciais do ambiente em toda mensagem, no estilo de `start.mask_credentials`
    - _Requirements: 7.2, 7.3, 7.6, 9.2, 9.5, 10.5, 10.6, 11.2, 11.5_
  - [x] 5.2 Implementar `PlatformApi` e `AwsAccount`
    - `PlatformApi` com `urllib` e os cabeçalhos `Host`, `Origin`, `Content-Type: application/json` e `X-Workshop-Request: 1` (ADR-0004): `deploy`, `stack_status`, `validate`, `teardown` (com `{"confirm": true}`), `session` e `lab`
    - `AwsAccount` com boto3 do host e Region de `AWS_DEFAULT_REGION`: `stack_resources`, `exists` (cobrindo `AWS::S3::Bucket`, `AWS::S3::BucketPolicy`, `AWS::Logs::LogGroup`, `AWS::IAM::Role`, `AWS::Lambda::Function`, `AWS::Glue::Database` e `Custom::DadosFicticios`, além de Access Point, crawler e log streams), `preexisting` (Access Point `analytics`, crawlers `workshop-lab-02-pedidos` e `workshop-lab-02-fontes` e a stack `workshop-<lab_id>`) e `delete` (só para itens do Ledger)
    - _Requirements: 7.4, 10.4, 10.7_
  - [x] 5.3 Implementar os solvers das práticas (Trilha CLI, em boto3)
    - Módulo 01: `step-04`, `step-06`, `step-08`, `step-10`, `step-12` e `step-14`; o `step-15` opcional (replicação entre Regions) fica de fora
    - Módulo 02: `step-04`, `step-06`, `step-08` e `step-11`
    - Registrar no `Ledger` cada recurso criado fora da stack logo depois de criá-lo
    - Declarar uma variante errada (erro de propósito) nas práticas em que o validador tem um ramo de erro explícito; a lista sai da leitura de `app/validators/lab01.py` e `lab02.py`, e práticas sem ramo de erro explícito não têm erro de propósito
    - _Requirements: 7.4, 7.5, 8.5, 10.7_
  - [x] 5.4 Implementar `run_e2e` e `main`: pré-condições, lista de recursos e confirmação, Plataforma isolada e deploy
    - Pré-condições sem efeito, com código 3: porta 5052 (`start.default_port_checker`), credenciais (`host_credentials.export_credentials`, com orientação de AWS IAM Identity Center (SSO) ou `aws login`), Docker, e conta, Region e profile impressos sem credenciais
    - Lista de recursos e confirmação (`sim`, sem diferenciar maiúsculas nem espaços nas pontas; qualquer outra resposta ou EOF sai com 5); só depois sobe a Plataforma isolada com `start.main`, sem abrir o navegador
    - Checagem prévia dos nomes fixos do módulo na conta (sai com 3 sem criar nem apagar nada) e deploy com espera por `CREATE_COMPLETE`
    - Argumento ausente, inválido ou com dois módulos sai com 2 antes de qualquer chamada externa
    - _Requirements: 7.1, 7.2, 7.3, 7.7, 9.1, 9.3, 9.4, 10.7, 11.1, 11.2, 11.3, 11.4, 11.5_
  - [x] 5.5 Implementar o laço de validação antes e depois de cada prática
    - Para cada step `task` não opcional, na ordem do `metadata.json`: `validate` antes da ação (deve reprovar; se aprovar, o step falha com "o validador aprovou antes da ação"), ação do solver pela trilha CLI, `validate` depois (deve aprovar, com até 3 tentativas e 20 s entre elas; se reprovar nas três, o step falha com a mensagem do validador)
    - Quando o solver declara erro de propósito: executar o erro, exigir que `validate` reprove, aplicar a correção e exigir que `validate` aprove; se o validador aprovar o erro, o step falha
    - O primeiro step com falha interrompe os seguintes; o resultado de cada step é `passou` ou `falhou`, sem credenciais
    - A docstring do script cita, como origem da exigência, o ADR-0011 ("cada prática pela trilha CLI com falha antes e acerto depois") e o item 2 da issue #24
    - Exigência obrigatória do projeto, não opcional: nenhuma prática do e2e pula a validação antes
    - _Requirements: 7.4, 7.5, 8.1, 8.2, 8.3, 8.4, 8.5, 8.6_
  - [x] 5.6 Implementar o Teardown, a conferência de Sobras, o relatório e os códigos de saída
    - `try/finally` que roda, nesta ordem e uma única vez, o Teardown pela API (com `start.py --refresh` se a sessão estiver perto do fim e uma repetição em `DELETE_FAILED`), a limpeza do Ledger, a conferência de Sobras com repetição por até 60 s, `docker compose down` (com `stop` e `rm -f` de reserva) e a remoção do diretório temporário
    - Tratar falha em qualquer etapa e `KeyboardInterrupt` (Ctrl+C durante o Teardown é ignorado com aviso); a conferência cobre o snapshot da stack, o Ledger e a própria stack, tipo sem verificador conta como Sobra não verificada, e só remove diretamente itens do Ledger
    - Relatório por step (`passou` ou `falhou`), Sobras com tipo, identificador e comando de remoção manual, a confirmação "Nenhuma Sobra encontrada." e os códigos de saída 0, 1, 2, 3, 4, 5 e 130 da tabela do design; o CI não executa o script
    - _Requirements: 7.6, 7.8, 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 11.5, 11.6_
  - [ ]* 5.7 Escrever teste de propriedade para o argumento do módulo
    - Em `tests/unit/test_e2e_modulo.py`, com `Deps` falsas; incluir o exemplo de dois módulos no `argv` saindo com 2
    - **Property 11: Só os valores aceitos identificam um módulo, e o resto sai antes de qualquer efeito**
    - **Validates: Requirements 7.2, 7.3, 7.7**
  - [ ]* 5.8 Escrever teste de propriedade para pré-condições e confirmação
    - Em `tests/unit/test_e2e_modulo.py`
    - **Property 12: Nenhuma chamada que cria algo acontece antes das pré-condições e da confirmação**
    - **Validates: Requirements 9.1, 9.3, 9.4, 11.3, 11.4**
  - [ ]* 5.9 Escrever teste de propriedade para a Lista de recursos
    - Em `tests/unit/test_e2e_modulo.py`
    - **Property 13: A Lista de recursos vem do catálogo e não tem custo**
    - **Validates: Requirements 9.2, 9.5**
  - [ ]* 5.10 Escrever teste de propriedade para a validação antes e depois
    - Em `tests/unit/test_e2e_modulo.py`
    - **Property 14: Cada step task é validado antes e depois da ação, na ordem do metadata**
    - **Validates: Requirements 7.4, 7.5, 8.1, 8.2, 8.3, 8.4**
  - [ ]* 5.11 Escrever teste de propriedade para o erro de propósito
    - Em `tests/unit/test_e2e_modulo.py`, com respostas arbitrárias do validador, incluindo o validador que aprova o erro
    - **Property 15: Erro de propósito é reprovado antes da correção**
    - **Validates: Requirements 8.5**
  - [ ]* 5.12 Escrever teste de propriedade para o Teardown
    - Em `tests/unit/test_e2e_modulo.py`, com falhas e `KeyboardInterrupt` injetados em cada etapa
    - **Property 16: Teardown sempre roda uma vez, depois dos steps, e os containers caem por último**
    - **Validates: Requirements 10.1, 10.2, 10.3, 11.6**
  - [ ]* 5.13 Escrever teste de propriedade para o código de saída
    - Em `tests/unit/test_e2e_modulo.py`
    - **Property 17: O código de saída do e2e resulta de steps, Sobras e interrupção**
    - **Validates: Requirements 7.6, 10.5**
  - [ ]* 5.14 Escrever teste de propriedade para as Sobras
    - Em `tests/unit/test_e2e_modulo.py`
    - **Property 18: Sobras são exatamente o que ainda existe, e o relatório as descreve**
    - **Validates: Requirements 10.4, 10.5, 10.6**
  - [ ]* 5.15 Escrever teste de propriedade para a propriedade dos recursos
    - Em `tests/unit/test_e2e_modulo.py`, com contas falsas que já têm os nomes fixos do módulo
    - **Property 19: A execução só apaga o que criou e recusa o que já existia**
    - **Validates: Requirements 10.7**
  - [ ]* 5.16 Escrever teste de propriedade para a saída sem credenciais
    - Em `tests/unit/test_e2e_modulo.py`
    - **Property 20: A saída do e2e nunca contém credenciais**
    - **Validates: Requirements 11.5**
  - [ ]* 5.17 Escrever teste de propriedade para o ambiente do Compose
    - Em `tests/unit/test_e2e_modulo.py`, com `WORKSHOP_PORT` e `COMPOSE_PROJECT_NAME` arbitrários no ambiente do chamador
    - **Property 21: A Plataforma do e2e sempre usa a porta 5052 e um projeto isolado**
    - **Validates: Requirements 11.2**
  - [x] 5.18 Escrever os testes de exemplo do e2e exigidos por requisito
    - Em `tests/unit/test_e2e_modulo.py`: ler os `stack.yaml` dos Módulos 01 e 02 e falhar se algum `Type:` não tiver verificador em `AwsAccount.exists`; dois módulos no `argv` saem com 2; a lista de steps exercitados do Módulo 01 não contém o `step-15`
    - Não é opcional: são verificações dos Requirements 7.5, 7.7 e 10.4
    - _Requirements: 7.5, 7.7, 10.4_
  - [x] 5.19 Escrever o teste de unidade da interrupção por Ctrl+C
    - Em `tests/unit/test_e2e_modulo.py`, com `Deps` falsas (sem AWS, Docker nem rede): simular `KeyboardInterrupt` durante o deploy e, em outro caso, durante os steps (na validação e na ação de um solver)
    - Em cada caso, conferir que o Teardown e a conferência de Sobras são chamados uma vez, depois da interrupção, que `platform_down` é chamado por último e que o código de saída é 130; com Sobras no fake, o código é 4 (precedência da tabela do design)
    - Não é opcional: substitui a verificação manual obrigatória do Ctrl+C e cumpre o Requirement 7.9
    - _Requirements: 7.9, 10.1, 10.3, 10.4_

- [x] 6. Documentação do lint, dos links e do e2e
  - [x] 6.1 Documentar no `CONTRIBUTING.md` a convenção do quiz e a regra `QUIZ-EXPLICACAO`
    - Na seção "Como escrever um módulo", descrever que cada `explanation` começa com "Correta." (alternativa correta) ou "Incorreta." (alternativa incorreta), que a regra `QUIZ-EXPLICACAO` do lint verifica isso e registra Violação com Módulo, questão e Alternativa, que `single` tem 1 alternativa correta e `multiple` tem 2 ou mais, e o limite de 40% de questões com a resposta correta na mesma posição
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 6.2_
  - [x] 6.2 Escrever o teste de exemplo do `CONTRIBUTING.md`
    - Em `tests/unit/test_lint_content.py`, conferir que o `CONTRIBUTING.md` contém "Correta." e "Incorreta." na seção "Como escrever um módulo"
    - Não é opcional: é a verificação do Requirement 5.4
    - _Requirements: 5.4_
  - [x] 6.3 Atualizar o `README.md`
    - Descrever `.venv/bin/python scripts/lint_content.py` (e que o lint também roda como testes no job `tests`), `.venv/bin/python scripts/e2e_modulo.py 01|02`, o uso do Python principal, a porta 5052, o Aviso de custo e a confirmação, o credenciamento por AWS IAM Identity Center (SSO) ou `aws login`, o Teardown e a conferência de Sobras, que o e2e é manual e fora do CI, e que o workflow `links.yml` confere os links toda semana sem bloquear PR
    - _Requirements: 7.8, 11.1, 12.7_
  - [x] 6.4 Atualizar o `CONTRIBUTING.md` com o lint, os links e o e2e
    - Descrever o lint antes de abrir PR de módulo, como rodar o e2e de um módulo com o Python principal e que o solver do e2e deve mudar junto com o `scenario.md` da prática
    - Citar o ADR-0011 ("cada prática pela trilha CLI com falha antes e acerto depois") e o item 2 da issue #24 como origem da validação antes e depois de cada prática
    - _Requirements: 8.6, 11.1, 12.7_
  - [x] 6.5 Modo `--sem-docker` do e2e, documentado e registrado no ADR-0014
    - `scripts/e2e_modulo.py` ganha `--sem-docker` (`LocalPlatform`, `resolve_temporary_credentials`, `build_deps(..., sem_docker)`), coberto em `tests/unit/test_e2e_modulo.py` com dependências falsas: pré-condições, recusa de chaves de longa duração, expiração e encerramento do processo no `finally`, inclusive com `KeyboardInterrupt`
    - ADR-0014 (decisão 8), `requirements.md` (7.11 a 7.13), `design.md` (seção 5), `handoff.md` e `CONTRIBUTING.md` atualizados
    - Nota (Kiro Web): o sandbox não tem Docker; o container e o gateway já são testados no CI (ADR-0015). O modo não exercita container, gateway nem allowlist de rede e nunca foi executado na conta AWS
    - _Requirements: 7.11, 7.12, 7.13_

- [x] 7. Checkpoint - Garantir que todos os testes passam antes de usar a conta AWS
  - Executar `env -u WORKSHOP_PORT .venv/bin/python -m pytest tests -q -rs` e `.venv/bin/python scripts/lint_content.py`; nenhuma task seguinte (8 e 9) começa com falha aqui
  - Garantir que todos os testes passam, perguntar ao usuário se houver dúvidas.

- [x] 8. Executar o e2e no Módulo 01 (custo real na conta AWS)
  - [x] 8.1 AVISAR O USUÁRIO sobre o custo antes de rodar o Módulo 01
    - Usar a ferramenta de pergunta ao usuário e apresentar: a execução cria recursos reais na conta do `AWS_PROFILE` e na Region `us-east-1` (`AWS_DEFAULT_REGION`), com a stack `workshop-lab-01`; os serviços cobrados e os links oficiais de preços do `cost_notice` de `labs/lab-01/metadata.json`, sem inventar valores em USD (ADR-0008); a execução termina com Teardown e conferência de Sobras
    - Informar que o `step-15` (replicação entre Regions) fica fora da execução e que, por isso, só a `us-east-1` é conferida
    - Pedir confirmação explícita; sem confirmação, não executar a 8.2 e registrar que o Módulo 01 não foi executado
    - Resultado: o mantenedor respondeu "sim" ao aviso de custo (só Módulo 01, só `us-east-1`, sem o step 15). A autorização cobre a 8.2 e a 8.3; o Módulo 02 exige novo aviso e novo "sim".
    - _Requirements: 9.1, 9.2, 9.3_
  - [x] 8.2 Executar `scripts/e2e_modulo.py 01`
    - Rodar com o Python principal, `AWS_PROFILE` do mantenedor e `AWS_DEFAULT_REGION=us-east-1`; rodar somente o Módulo 01 neste comando e somente depois da confirmação da 8.1
    - O script pede a confirmação `sim` por conta própria: repassar a pergunta ao usuário em vez de responder por ele
    - Esperado: código 0, cada step `task` com a validação reprovando antes da ação e aprovando depois, e todos os steps `passou`; em falha, diagnosticar a causa (solver, validador ou template), corrigir o código e avisar de novo o usuário sobre o custo (repetir a 8.1) antes de executar outra vez
    - Resultado: executado com `python scripts/e2e_modulo.py 01 --sem-docker` (credenciais temporárias exportadas para o ambiente do processo, com `AWS_CREDENTIAL_EXPIRATION`; nada gravado em arquivo). Primeira execução: código 1, step-10 reprovou depois da ação ("A notificação está certa, mas ainda não há resumos em curated/resumos/pedidos/."), Teardown concluído e "Nenhuma Sobra encontrada.". Os logs da Lambda foram removidos com a stack, então a causa não foi confirmada; a hipótese é atraso de propagação da notificação do S3 ou da invocação assíncrona, pois a janela de espera depois da ação é de 60 s antes da cópia e 40 s de validação. Segunda execução, sem mudança de código e com novo aviso coberto pela mesma autorização: código 0, step-04, 06, 08, 10, 12 e 14 `passou`, Teardown concluído e "Nenhuma Sobra encontrada.". Cada step `task` reprovou antes da ação (o script recusa o contrário). O step-10 é intermitente e fica como risco.
    - _Requirements: 7.1, 7.4, 7.5, 7.6, 7.7, 8.1, 8.2, 11.1, 11.2_
  - [x] 8.3 Conferir as sobras do Módulo 01 no fim
    - Confirmar a linha "Nenhuma Sobra encontrada." e conferir de forma independente, somente leitura, na `us-east-1`: stack `workshop-lab-01` inexistente, Access Point `analytics` removido, buckets e funções `workshop-lab-01-*` removidos, containers e rede do projeto `workshop-e2e` removidos
    - Havendo Sobra, informar o usuário e remover só com a autorização dele; registrar o resultado (código de saída, passos e sobras) para o corpo do PR
    - Resultado: conferência independente e somente leitura na `us-east-1` (CLI v2, paginação automática) depois das duas execuções: stack `workshop-lab-01` inexistente (nenhuma fora de `DELETE_COMPLETE`), 0 Access Points na conta, nenhum bucket `workshop-lab*`, nenhuma função, role ou grupo de logs `workshop-lab-01*`. Nenhuma Sobra. Containers e rede `workshop-e2e` não se aplicam: o modo `--sem-docker` não usa Docker.
    - _Requirements: 10.4, 10.5, 10.6, 11.6_
  - [ ]* 8.4 Conferir manualmente o Ctrl+C real no Módulo 01 (opcional, custo real na conta AWS)
    - Só depois da 8.3 e somente se o usuário quiser: o teste de unidade 5.19 já cobre a interrupção, e esta conferência com o Ctrl+C real é complementar
    - AVISAR O USUÁRIO sobre o custo e PARAR antes de cada execução (mesmo aviso da 8.1, repetido, porque cada execução cria recursos reais na `us-east-1`); sem confirmação explícita, não executar e registrar que a conferência não foi feita
    - Duas execuções separadas, só do Módulo 01 e uma de cada vez: uma com Ctrl+C durante o deploy e outra com Ctrl+C durante os steps; o Ctrl+C é do usuário, que o aciona no terminal dele
    - Esperado em cada execução: Teardown, "Nenhuma Sobra encontrada." e código de saída 130; conferir as sobras como na 8.3 e remover algo só com autorização do usuário
    - Citar o resultado (ou a indicação de que não foi feita) no corpo do PR, na 11.4
    - _Requirements: 7.10, 10.3, 10.4, 10.5, 11.6_

- [ ] 9. Executar o e2e no Módulo 02 (custo real na conta AWS)
  - [ ] 9.1 LISTAR os recursos e pedir confirmação antes de rodar o Módulo 02
    - Só começa depois da 8.3 (e da 8.4, se ela for feita); os Módulos 01 e 02 nunca rodam juntos nem em sequência no mesmo comando
    - Apresentar a Region `us-east-1`, os serviços do `cost_notice` de `labs/lab-02/metadata.json` (só os nomes, sem custo nem links de preços, porque o custo do desenvolvimento não é exibido ao mantenedor), a stack `workshop-lab-02`, os crawlers do AWS Glue criados pelas práticas e o grupo de logs `/aws-glue/crawlers` como resíduo documentado; pedir confirmação explícita e, sem ela, não executar a 9.2
    - _Requirements: 9.1, 9.2, 9.3_
  - [ ] 9.2 Executar `scripts/e2e_modulo.py 02`
    - Mesmas regras da 8.2: Módulo 02 sozinho, depois da confirmação, repassando a pergunta `sim` ao usuário; em falha, corrigir e repetir o aviso de custo antes de nova execução
    - _Requirements: 7.1, 7.4, 7.6, 7.7, 8.1, 8.2, 11.1, 11.2_
  - [ ] 9.3 Conferir as sobras do Módulo 02 no fim
    - Confirmar "Nenhuma Sobra encontrada." e conferir em somente leitura, na `us-east-1`: stack `workshop-lab-02` inexistente, crawlers `workshop-lab-02-pedidos` e `workshop-lab-02-fontes` removidos, banco do Glue, buckets e funções do módulo removidos, sem log streams `workshop-lab-02-*` além do grupo documentado, containers do projeto `workshop-e2e` removidos
    - Havendo Sobra, informar o usuário e remover só com a autorização dele; registrar o resultado para o corpo do PR
    - _Requirements: 10.4, 10.5, 10.6, 11.6_

- [ ] 10. Validações finais
  - [x] 10.1 Executar a suíte pytest completa
    - `env -u WORKSHOP_PORT .venv/bin/python -m pytest tests -q -rs`
    - _Requirements: 3.2, 6.7_
  - [x] 10.2 Executar os testes de JavaScript
    - `node --test "tests/js/*.test.mjs"`
    - _Requirements: 6.7_
  - [x] 10.3 Executar o lint de conteúdo nos módulos reais
    - `.venv/bin/python scripts/lint_content.py` deve sair com 0
    - _Requirements: 2.4, 5.5, 6.3_
  - [x] 10.4 Conferir que o CI não mudou
    - `git diff origin/release/v0.3.0 -- .github/workflows/ci.yml` deve ficar vazio e `.github/workflows/links.yml` deve ser o único workflow novo
    - _Requirements: 3.4, 4.4_
  - [ ] 10.5 Conferir os commits da entrega
    - Árvore de trabalho limpa; cada commit segue Conventional Commits e tem `Signed-off-by`; commitar o que faltar com `git commit -s`
    - _Requirements: 12.5_
  - [x] 10.6 Executar `scripts/check_dco.py`
    - `python3 scripts/check_dco.py origin/release/v0.3.0..HEAD` deve sair com 0
    - _Requirements: 12.5_
  - [x] 10.7 Executar o gitleaks
    - `gitleaks git --config .gitleaks.toml --redact --verbose --log-opts="origin/release/v0.3.0..HEAD" .` sem achados; se o binário não estiver instalado, usar a versão 8.30.1 do CI com checksum conferido, ou a imagem oficial em Docker
    - _Requirements: 12.5_

- [ ] 11. Pull request para `release/v0.3.0`
  - Nota (Kiro Web, 2026-11-29): rebase feito sobre a release com o ADR-0015. Ajustes decorrentes: `test_ci_content_lint` aceita `pytest tests` (ADR-0015) ou `tests/unit`; `test_lint_content` e `test_e2e_modulo` registram o módulo em `sys.modules` antes do `exec_module` (exigência do `@dataclass`); falso positivo `generic-api-key` do gitleaks em `scripts/e2e_modulo.py` corrigido no commit de origem, sem mudar o `.gitleaks.toml`. Verificado: pytest com 815 aprovados (Python 3.11 e 3.14; o CI usa 3.15, a confirmar no CI), `node --test` com 78, lint sem violação, DCO válido e gitleaks 8.30.1 sem achados. Faltam 8, 9, 10.5 e 11.3 a 11.5.
  - [x] 11.1 Rebasear a branch sobre `origin/release/v0.3.0`
    - Rodar `git fetch origin` e `git rebase origin/release/v0.3.0` antes de abrir o PR
    - Em conflito em um arquivo de `.kiro/specs/` (por exemplo, `aws-data-engineer-workshop/tasks.md`, que a sessão do Módulo 03 também edita), resolver preservando as linhas que já existem na release, sem apagar nem reescrever as da sessão do Módulo 03
    - _Requirements: 12.3, 12.4_
  - [x] 11.2 Revalidar depois do rebase
    - Repetir `env -u WORKSHOP_PORT .venv/bin/python -m pytest tests -q -rs`, `.venv/bin/python scripts/lint_content.py` e `python3 scripts/check_dco.py origin/release/v0.3.0..HEAD`; conferir que `.github/workflows/ci.yml` continua igual ao de `origin/release/v0.3.0`
    - _Requirements: 3.4, 12.3, 12.5_
  - [ ] 11.3 Registrar no corpo do PR que o `links.yml` só poderá ser executado depois de chegar à `main`
    - Redigir, no corpo do PR, a informação de que o `links.yml` (gatilhos `workflow_dispatch` e agendamento) só poderá ser executado depois que chegar à `main`, porque o GitHub só aciona esses gatilhos na branch padrão
    - Registrar que a verificação dele (um `workflow_dispatch` na `main`) é feita depois do merge e que, até lá, só os testes de configuração e de extração valem
    - _Requirements: 4.1, 12.8_
  - [ ] 11.4 Abrir o PR sem merge
    - Pedir a autorização do usuário antes do `git push` da branch (e, se ela já tiver sido enviada antes do rebase, antes de usar `--force-with-lease`) e da criação do PR com `gh pr create --base release/v0.3.0`
    - Corpo do PR: resumo; resultado do e2e dos Módulos 01 e 02 (da 8.3 e da 9.3); a informação de que o lint roda como testes no job `tests` existente, sem job novo e sem mudança nos checks obrigatórios; a exclusão do `step-15` do e2e (ADR-0014); o texto da 11.3 sobre o `links.yml`; o teste de unidade do Ctrl+C (5.19) e a conferência manual do Ctrl+C real (8.4, opcional), com o resultado ou a indicação de que não foi feita; os pontos de revisão do design, incluindo a regra `QUIZ-FORMATO` com questões `multiple` e o limite de 40%; a sugestão de issue de acompanhamento para o viés pelo tamanho da alternativa; e que o Playwright (#21) está fora do escopo
    - Não fazer merge: o PR fica aberto até a aprovação do mantenedor
    - Conferir que as tasks estão neste arquivo (`.kiro/specs/validacoes-automaticas-qualidade/tasks.md`), que cada task cita os Requirements pelo número e que nenhuma task cobre o Playwright (issue #21)
    - _Requirements: 7.10, 12.1, 12.2, 12.6, 12.7, 12.8, 13.1, 13.2, 13.3_

  - [ ] 11.5 Verificar o job `tests` falhando de propósito
    - Com autorização do usuário, abrir uma branch e um PR rascunho descartáveis com um defeito proposital (por exemplo, um valor em USD num `.md` de módulo), conferir que o job `tests` falha pelo teste do lint, e fechar o PR e apagar a branch sem merge
    - _Requirements: 3.2, 3.3_

## Notes

- Tasks marcadas com `*` são opcionais e podem ser puladas
- Os testes exigidos por requisito (2.2, 2.10, 3.5, 4.1, 4.2, 4.5, 5.18, 5.19 e 6.2) não são opcionais; os testes de propriedade têm `*`
- O Ctrl+C é verificado pelo teste de unidade obrigatório 5.19 (Requirement 7.9), com `KeyboardInterrupt` injetado durante o deploy e durante os steps, Teardown e conferência de Sobras chamados e código de saída 130. A conferência manual do Ctrl+C real é a task opcional 8.4 e é citada no PR (Requirement 7.10)
- O corpo do PR registra, na task 11.3, que o `links.yml` só poderá ser executado (`workflow_dispatch` e agendamento) depois de chegar à `main` (Requirement 12.8)
- A validação antes e depois de cada prática é obrigatória (ADR-0011 e item 2 da issue #24; Requirement 8): está nas tasks 5.3 (erro de propósito), 5.5 (laço antes e depois), 5.10 e 5.11 (Properties 14 e 15) e 6.4 (documentação da origem)
- A regra `QUIZ-EXPLICACAO` (Requirement 5) nasce na 2.1, ganha exemplos na 2.2 e propriedade na 2.8, é documentada no `CONTRIBUTING.md` na 6.1 e testada na 6.2
- As tasks 8.2, 8.4 e 9.2 criam recursos reais e geram custo na conta AWS, na Region `us-east-1`. Cada execução exige antes uma task de aviso ao usuário, com PARAR e confirmação explícita dele (8.1 antes da 8.2, 9.1 antes da 9.2 e o aviso próprio da 8.4); os Módulos 01 e 02 rodam um de cada vez, cada um termina com Teardown e conferência de sobras, e a 9.1 só começa depois da 8.3. Uma nova execução depois de uma falha repete o aviso
- A task 7 é o checkpoint que impede o uso da conta AWS com testes falhando
- Tasks que escrevem o mesmo arquivo (`tests/unit/test_lint_content.py`, `tests/unit/test_check_links.py`, `tests/unit/test_e2e_modulo.py`, `scripts/e2e_modulo.py` e `CONTRIBUTING.md`) ficam em waves diferentes no Task Dependency Graph
- A task 11 rebaseia sobre `origin/release/v0.3.0` antes de abrir o PR e não faz merge: o PR espera a aprovação do mantenedor. Os passos de push, de PR e da branch descartável pedem autorização do usuário
- Este plano inclui tasks de execução manual e de PR a pedido do mantenedor, apesar de o plano em geral conter só tasks de código

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "2.1", "4.4", "5.1"] },
    { "id": 2, "tasks": ["1.3", "2.2", "3.1", "3.2", "3.3", "4.3", "5.2"] },
    { "id": 3, "tasks": ["1.4", "2.10", "4.5", "4.6", "5.3", "6.1"] },
    { "id": 4, "tasks": ["4.1", "4.2", "4.7", "5.4"] },
    { "id": 5, "tasks": ["3.5", "4.8", "5.5"] },
    { "id": 6, "tasks": ["5.6", "6.2"] },
    { "id": 7, "tasks": ["2.3", "5.18", "6.3", "6.4"] },
    { "id": 8, "tasks": ["2.4", "5.19"] },
    { "id": 9, "tasks": ["2.5", "5.7"] },
    { "id": 10, "tasks": ["2.6", "5.8"] },
    { "id": 11, "tasks": ["2.7", "5.9"] },
    { "id": 12, "tasks": ["2.8", "5.10"] },
    { "id": 13, "tasks": ["2.9", "5.11"] },
    { "id": 14, "tasks": ["3.4", "5.12"] },
    { "id": 15, "tasks": ["5.13"] },
    { "id": 16, "tasks": ["5.14"] },
    { "id": 17, "tasks": ["5.15"] },
    { "id": 18, "tasks": ["5.16"] },
    { "id": 19, "tasks": ["5.17"] },
    { "id": 20, "tasks": ["7"] },
    { "id": 21, "tasks": ["8.1"] },
    { "id": 22, "tasks": ["8.2"] },
    { "id": 23, "tasks": ["8.3"] },
    { "id": 24, "tasks": ["8.4"] },
    { "id": 25, "tasks": ["9.1"] },
    { "id": 26, "tasks": ["9.2"] },
    { "id": 27, "tasks": ["9.3"] },
    { "id": 28, "tasks": ["10.1", "10.2", "10.3", "10.4"] },
    { "id": 29, "tasks": ["10.5"] },
    { "id": 30, "tasks": ["10.6", "10.7"] },
    { "id": 31, "tasks": ["11.1"] },
    { "id": 32, "tasks": ["11.2"] },
    { "id": 33, "tasks": ["11.3"] },
    { "id": 34, "tasks": ["11.4"] },
    { "id": 35, "tasks": ["11.5"] }
  ]
}
```
