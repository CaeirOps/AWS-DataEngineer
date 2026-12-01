# ADR-0014: Validações automáticas de qualidade: lint de conteúdo e teste e2e

- **Status:** Aceito
- **Data:** 2026-11-23

## Contexto
A issue #24 pede validações automáticas para o conteúdo e para as práticas. Hoje os erros de conteúdo (imagem sem texto alternativo, Destaque com rótulo inválido, quiz fora do formato, link de preço fora de `aws.amazon.com`) só aparecem na revisão manual. Um validador que aprova qualquer coisa só aparece quando alguém executa a prática na conta.

Uma inspeção dos quizzes dos Módulos 00, 01 e 02 mostrou outro problema: nos Módulos 01 e 02, 100% das questões têm a resposta correta na primeira posição, e no Módulo 00 são 70%. O estudante consegue acertar pela posição, sem estudar o conteúdo.

O ADR-0011 já exige que cada prática seja testada pela trilha CLI com falha antes e acerto depois. Esta decisão torna essa exigência executável, e o item 2 da issue #24 pede o mesmo.

Restrições:
- O job `tests` do CI já é check obrigatório do GitHub. Criar um job novo exigiria alterar a lista de checks obrigatórios.
- A rede é instável e não pode bloquear Pull Requests.
- O teste na conta AWS cria recursos reais, tem custo e exige a autorização de quem é dono da conta.

## Decisão
1. **Lint de conteúdo nos Módulos 00, 01 e 02.** Um script em `scripts/lint_content.py`, só com a biblioteca padrão, sem AWS e sem rede, verifica `metadata.json` e os arquivos de step, as imagens locais com texto alternativo, os links de preços (somente `https://aws.amazon.com/`), a ausência de valores de custo (ADR-0008), os rótulos de Destaque, o formato do quiz, a explicação de cada alternativa (começa com "Correta." ou "Incorreta.") e o viés do quiz (no máximo 40% das questões de um módulo com a resposta correta na mesma posição).
2. **O lint roda como testes pytest dentro do job `tests` existente.** O teste carrega o script e falha quando há ao menos uma violação. O CI não ganha job novo e os checks obrigatórios do GitHub não mudam. O mesmo script também roda por linha de comando.
3. **Conferência de links externos em workflow semanal separado.** O workflow `links.yml` roda por agendamento e por acionamento manual, sem credenciais AWS, e não bloqueia PR. Uma falha aparece como execução com erro e lista o link e o arquivo de origem.
4. **Teste e2e manual nos Módulos 01 e 02.** Um script em `scripts/e2e_modulo.py`, executado por quem mantém o repositório, percorre as práticas de um único módulo por execução, contra a conta do próprio executor. Ele lista os serviços e recursos que vai criar, sem custo nem links de preços (o mantenedor não precisa ver o custo do desenvolvimento), pede confirmação explícita, faz o Teardown e confere se sobrou algo. O CI não executa o script. O Módulo 00 não entra, porque é teórico e não tem infraestrutura.
5. **Validação antes e depois de cada prática.** Para cada step `task`, o e2e aciona o validador antes da ação (deve reprovar) e depois dela (deve aprovar). Onde o validador tem um ramo de erro explícito, o e2e também executa o erro de propósito e confirma a reprovação antes da correção. A exigência vem do ADR-0011 e do item 2 da issue #24.
6. **O step 15 do Módulo 01 fica fora do e2e do MVP.** É a replicação entre Regions. A prática é opcional, gera custo e usa duas Regions, o que aumenta o custo e a superfície de sobras (bucket em outra Region e uma role fora da stack).
7. **Correção do viés dos quizzes.** A mesma entrega reordena as alternativas dos três quizzes para cumprir o limite, movendo cada alternativa inteira (texto e explicação) e atualizando `correct`, sem alterar a nota de nenhuma questão.
8. **Modo `--sem-docker` do e2e, usado no Kiro Web.** O sandbox do Kiro Web não tem Docker. O e2e ganha a opção `--sem-docker`, que sobe a aplicação como processo local (`app.server:create_app`), só em `127.0.0.1:5052`, sem `start.py` nem Docker Compose, e chama a mesma API com os mesmos cabeçalhos. O modo Docker continua sendo o padrão. O container e o gateway de saída já são testados no CI (ADR-0015; `tests/security/test_container_credentials.py` e `tests/security/test_egress.py`), então o e2e no Kiro Web não precisa repetir essa cobertura. Nesse modo só valem credenciais temporárias (ADR-0002): `AWS_SESSION_TOKEN` junto com as chaves, ou um provedor que renova a sessão (SSO ou `aws login`). Chaves de longa duração são recusadas. `WORKSHOP_CREDENTIALS_EXPIRATION` vem da expiração real das credenciais (`AWS_CREDENTIAL_EXPIRATION` no ambiente ou a expiração devolvida pelo provedor), sem valor fixo, e credencial já expirada é recusada. Com chaves no ambiente, o cliente boto3 do host usa as mesmas chaves validadas e ignora `AWS_PROFILE`, para que host e Plataforma local usem a mesma identidade. Nesse caminho a sessão não é renovada, e o script avisa na partida, junto do aviso do modo, que a execução precisa caber na validade das chaves.

## Alternativas rejeitadas
- Um job de CI próprio para o lint: exigiria alterar os checks obrigatórios do GitHub, uma ação fora do repositório. Rodar o lint como testes no job `tests` dá o mesmo bloqueio sem essa mudança.
- A conferência de links dentro do CI: a rede instável e servidores que limitam requisições bloqueariam PRs por motivos alheios ao conteúdo do PR.
- Rodar o e2e no CI: exigiria credenciais AWS no GitHub, criaria recursos e custo a cada PR e contraria o princípio de privilégio mínimo.
- Rodar os dois módulos no mesmo comando do e2e: aumenta o custo e o risco de sobras numa única execução, e dificulta o diagnóstico.
- Embaralhar as alternativas na hora de servir o quiz: não corrige o conteúdo medido pelo lint e torna o quiz irreproduzível.
- Incluir o step 15 do Módulo 01 no e2e: ver a decisão 6.
- Tornar `--sem-docker` o padrão ou aceitar chaves de longa duração para facilitar o uso: enfraqueceria o ADR-0002. O modo Docker segue como padrão porque é o que exercita o container e o gateway.

## Consequências
- O merge de conteúdo dos Módulos 00, 01 e 02 passa a ser bloqueado pelo check `tests` quando houver violação do lint. Novas regras entram por mudança no script, com teste.
- Todo módulo novo com prática precisa de um solver no e2e, que deve mudar junto com o `scenario.md` da prática.
- O e2e depende da autorização do executor em cada execução e gera custo real na conta dele. Por isso é manual.
- O workflow de links só pode ser executado depois de chegar à branch padrão (`main`), e a verificação dele acontece depois dessa chegada.
- A replicação entre Regions do Módulo 01 continua sem teste automatizado. Se for incluída depois, um ADR novo substitui este ponto.
- Outros indícios de viés do quiz, como o tamanho da alternativa correta, não são medidos nesta entrega e ficam para uma issue de acompanhamento.
- O e2e com `--sem-docker` não exercita container, gateway nem allowlist de rede. Ele não substitui os testes de segurança do CI e não prova que o modo Docker funciona.
- Em `--sem-docker`, o processo da aplicação roda com as credenciais temporárias do executor, sem o isolamento do container. O processo escuta só em `127.0.0.1:5052`, usa um diretório temporário e é encerrado no `finally`, inclusive com Ctrl+C.
