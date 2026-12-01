# Passagem de trabalho: validações automáticas de qualidade

Nota para quem retomar esta frente sem o histórico da conversa. Complementa o `requirements.md`, o `design.md` e o `tasks.md` desta pasta e o ADR-0014. Issue de origem: #24, itens 1 e 2. O item 3 (Playwright, issue #21) está fora do escopo.

## Onde parou

- Tasks 1 a 7 concluídas e commitadas na branch `feat/validacoes-automaticas`, criada a partir de `release/v0.3.0`. O checkpoint da task 7 passou: `pytest tests` com 812 aprovados e 11 ignorados, `node --test` com 78 aprovados e o lint de conteúdo sem violação nos Módulos 00, 01 e 02.
- O e2e ganhou o modo `--sem-docker` (task 6.5, ADR-0014 decisão 8), porque o sandbox do Kiro Web não tem Docker. O modo Docker segue como padrão. Para rodar sem Docker: `.venv/bin/python scripts/e2e_modulo.py 01 --sem-docker`, com credenciais temporárias. Com chaves no ambiente, exige `AWS_SESSION_TOKEN` e `AWS_CREDENTIAL_EXPIRATION` (expiração real); sem chaves, usa o profile SSO ou `aws login`. Chaves de longa duração são recusadas (ADR-0002). Com chaves no ambiente o host ignora `AWS_PROFILE` e a sessão não é renovada (a execução precisa caber na validade das chaves; o aviso sai na partida). O modo foi verificado só com dependências falsas e um teste manual de `/health` com credenciais fictícias; o processo real em `127.0.0.1:5052` não foi exercitado contra a AWS, e container, gateway e allowlist de rede só são cobertos pelo CI.
- Tasks 8.1, 8.2 e 8.3 concluídas (Módulo 01, `us-east-1`, `--sem-docker`). A primeira execução saiu com código 1: o step-10 reprovou depois da ação e a causa não foi confirmada (logs da Lambda removidos com a stack). A segunda, sem mudança de código, saiu com código 0 e os seis steps `passou`. As duas terminaram com Teardown e "Nenhuma Sobra encontrada.", e a conferência independente e somente leitura também não achou sobras. O Módulo 02 (tasks 9.x) não foi executado e exige novo aviso de custo e novo "sim".
- As tasks opcionais (testes de propriedade 2.3 a 2.9, 3.4, 4.6 a 4.8 e 5.7 a 5.17, e a conferência manual de Ctrl+C 8.4) não foram feitas.
- O PR está em rascunho. O rebase sobre `origin/release/v0.3.0` fica para a task 11.1 e ainda não foi feito.

## Decisões e onde estão registradas

| Decisão | Registro |
|---|---|
| Esta frente usa só o ADR-0014. O número 0013 está reservado para o bugfix do JDBC (issue #20), que corre em outra frente. Não usar o 0013 e não citá-lo no ADR-0014 nem no índice. | Esta nota |
| O lint de conteúdo roda como testes pytest no job `tests`, que já é check obrigatório. Não há job novo nem mudança nos checks obrigatórios do GitHub. | ADR-0014, decisão 2; `requirements.md`, Requirement 3 |
| A conferência de links externos fica num workflow semanal separado, que não bloqueia PR. Ele só poderá ser executado depois de chegar à `main`, e o PR precisa dizer isso. | ADR-0014, decisão 3 e consequências; `requirements.md`, Requirement 12.8; task 11.3 |
| O e2e é manual, fica fora do CI, cobre só os Módulos 01 e 02 e roda um módulo por execução. | ADR-0014, decisão 4; `requirements.md`, Requirement 7 |
| Em cada prática, o validador deve reprovar antes da ação e aprovar depois. Isso é requisito obrigatório, vindo do ADR-0011 e do item 2 da issue #24. | ADR-0014, decisão 5; `requirements.md`, Requirement 8 |
| O step 15 do Módulo 01 (replicação entre Regions) fica fora do e2e do MVP: é opcional, gera custo e usa duas Regions. | ADR-0014, decisão 6 |
| Os quizzes são reordenados movendo cada alternativa inteira (texto e explicação), com `correct` atualizado e a nota de cada questão intacta. O limite é 40% por posição. | ADR-0014, decisões 1 e 7; `requirements.md`, Requirement 6; testes em `tests/unit/test_lint_content.py` |
| Cada explicação do quiz começa com "Correta." ou "Incorreta." (regra `QUIZ-EXPLICACAO`). Questão `single` tem uma correta e `multiple` tem duas ou mais. | ADR-0014, decisão 1; `CONTRIBUTING.md`, "Como escrever um módulo"; `requirements.md`, Requirement 5 |
| A interrupção por Ctrl+C é coberta por teste de unidade obrigatório (task 5.19). A conferência com Ctrl+C real é opcional (task 8.4). | `requirements.md`, Requirements 7.9 e 7.10; `tasks.md` |
| Antes de cada execução na AWS, o e2e lista os serviços e recursos que serão criados e o trabalho para até a confirmação do mantenedor, sem exibir custo do desenvolvimento. Região `us-east-1`, um módulo por vez, com Teardown e conferência de Sobras. | `requirements.md`, Requirement 9; tasks 8.1 e 9.1 |
| As tasks desta frente ficam no `tasks.md` desta pasta. O `tasks.md` do spec principal só tem uma linha apontando para cá. | `requirements.md`, Requirement 13 |
| O PR vai para `release/v0.3.0`, faz rebase sobre ela só na task 11.1 (sem apagar linhas da frente do Módulo 03 no `tasks.md`) e não recebe merge sem a aprovação do mantenedor. | `requirements.md`, Requirement 12; tasks 11.1 a 11.4 |

## Pendências que dependem do mantenedor

- Autorizar a execução do e2e no Módulo 02 (task 9.1) depois de nova lista de recursos e nova confirmação. O Módulo 01 já foi executado e conferido.
- Decidir se abre uma issue de acompanhamento sobre outro indício de viés dos quizzes: a alternativa correta é a mais longa em 17 das 24 questões `single`. O lint não mede isso hoje.
- Decidir se a conferência manual de Ctrl+C (task 8.4) será feita.

## Riscos para quem retomar

- O e2e precisa de Docker (ou de `--sem-docker`), da porta 5052 livre e de credenciais AWS válidas por AWS IAM Identity Center (SSO) ou `aws login`. Uma sessão sem acesso à conta do mantenedor não consegue executar as tasks 8 e 9. Nesse caso, o mantenedor roda o script na máquina dele e a sessão registra o resultado.
- Os solvers do e2e (`scripts/e2e_modulo.py`) só foram verificados com fakes. Pontos que só a conta confirma: o Glue aceitar `TablePrefix=""` na criação do crawler do step 06 do Módulo 02, o `update_crawler` trocar `TablePrefix` e `Schedule` sem erro, e, no step 10 do Módulo 01, a espera de 60 s depois de criar a notificação: ela falhou uma vez de 2 execuções reais e passou na repetição. Se voltar a falhar, capturar o log do grupo `/aws/lambda/workshop-lab-01-indexador` durante a execução (a stack o remove no Teardown) antes de mexer na espera. Uma falha pode ser do solver, do validador ou do template. Diagnosticar antes de repetir e avisar o custo de novo.
- O grupo de logs `/aws-glue/crawlers` pode ficar como resíduo documentado depois do Módulo 02.
- O `gitleaks` não está instalado na máquina do mantenedor. A task 10.7 precisa do binário da versão usada no CI ou da imagem oficial em Docker.
- O validador de formato aceita o `tasks.md` desta pasta sem erros. Ele não aceita o `tasks.md` do spec principal (IDs com letra), o que já era assim antes desta frente.
- Se as ferramentas de status de task falharem, edite as caixas do `tasks.md` à mão: `[x]` concluída, `[-]` em andamento, `[ ]` pendente.
