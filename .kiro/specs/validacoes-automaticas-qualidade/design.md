# Design Document

## Overview

Esta entrega acrescenta validações automáticas à Plataforma de workshop DEA-C01 (itens 1 e 2 da issue #24, ADR-0014), em três partes:

1. **Lint de conteúdo** (`scripts/lint_content.py`): módulo Python, só com a biblioteca padrão, que lê o conteúdo dos Módulos 00, 01 e 02 e aplica as regras de P1. Os testes pytest em `tests/unit/` importam esse módulo e falham quando há Violação. Como o job `tests` do CI já executa `tests/unit` e é check obrigatório, o lint bloqueia o merge sem criar job novo e sem alterar a lista de checks obrigatórios do GitHub.
2. **Conferência semanal de links externos** (`scripts/check_links.py` e `.github/workflows/links.yml`): workflow separado, agendado, não bloqueante, sem credenciais.
3. **Teste e2e** (`scripts/e2e_modulo.py`): script manual que percorre as práticas de um único Módulo (01 ou 02) na conta AWS do executor. Lista os serviços e recursos que serão criados, pede confirmação, valida cada prática antes e depois da ação pela API da Plataforma, faz o Teardown e confere se sobrou algo.

A mesma entrega corrige o viés de posição das respostas corretas nos quizzes dos três módulos, passa a medi-lo no lint e documenta no CONTRIBUTING a convenção "Correta." e "Incorreta." das explicações.

O design foi feito depois de inspecionar o conteúdo real do repositório (seção "Achados da inspeção"). Três achados orientam as decisões:

- O viés é muito maior do que o limite de P2 permite. Dois dos três quizzes têm 100% das respostas na primeira posição.
- Os quizzes têm questões de múltipla escolha (`multiple`). O lint reaproveita `app.quiz.parse_quiz`, que já define o formato: `single` com 1 alternativa correta e `multiple` com 2 ou mais.
- Os validadores exigem nomes fixos (Access Point `analytics`, crawlers `workshop-lab-02-pedidos` e `workshop-lab-02-fontes`). O e2e não consegue marcar esses recursos com um identificador próprio da execução. A garantia de "só remove o que criou" vem de uma checagem prévia (a conta não pode ter esses nomes) mais um registro do que a execução criou.

### Decisões de design

| Tema | Decisão | Motivo |
|---|---|---|
| Onde o lint roda | Como testes pytest em `tests/unit/`, dentro do job `tests` | Reaproveita o check obrigatório existente. Nenhum job novo e nenhuma mudança nas regras de proteção da branch (Requirements 3.1 a 3.4). |
| Onde fica a lógica do lint | Permanece em `scripts/lint_content.py`, importado pelos testes com `importlib.util.spec_from_file_location` | É o padrão já usado por `test_check_dco.py` e `test_exam_coverage.py`. O mesmo arquivo serve ao comando manual `python scripts/lint_content.py` (Requirement 2.1). |
| Links externos | Workflow semanal separado, com script próprio só da biblioteca padrão | A rede é instável e não pode bloquear PR nem rodar nos testes (Requirements 3.5 e 4.4). |
| Formato do quiz no lint | Reaproveitar `app.quiz.parse_quiz` | Uma só definição do formato. O módulo só usa a biblioteca padrão. |
| Medida do viés | Fração de questões em que a posição *p* contém uma alternativa correta, para cada *p* | Atende o Requirement 6.1 e cobre `multiple` sem regra à parte. |
| Correção do viés | Edição única do conteúdo: cada alternativa inteira (texto e explicação) muda de posição, os ids são reatribuídos por posição e `correct` é atualizado | O lint mede o arquivo. Embaralhar na hora de servir não corrigiria o conteúdo e tornaria o quiz irreproduzível. |
| Prática do e2e | Trilha CLI, em Python com boto3 | O validador ignora a Trilha (`path` é descartado). A Trilha Console não é automatizável. |
| Validação antes e depois | Obrigatória em todo step `task` (ADR-0011 e issue #24, item 2) | É exigência de projeto, não escolha de design. Está no Requirement 8. |
| Prática opcional (step 15 do Módulo 01) | Fora do e2e, registrada no ADR-0014 | Cria bucket em outra Region e uma role fora da stack. Aumenta o custo e a superfície de Sobras (Requirements 1.3 e 7.5). |
| Isolamento da Plataforma no e2e | Projeto Compose próprio (`workshop-e2e`) e diretório de progresso temporário | Evita recriar os containers que o executor já usa e evita gravar no `progress.json` dele. |
| Teardown | Pela API da Plataforma (`/api/teardown`), a mesma rota do botão "Finalizar Lab" | O e2e testa o caminho real. Remoção direta só vale para o que o próprio script criou fora da stack. |

## Achados da inspeção

### Viés das respostas dos quizzes

Medição feita sobre `labs/lab-00/steps/step-10/quiz.json`, `labs/lab-01/steps/step-16/quiz.json` e `labs/lab-02/steps/step-14/quiz.json`. As posições são contadas a partir de 1. Em questões `multiple`, cada posição com alternativa correta conta uma vez.

| Módulo | Questões | `single` | `multiple` | Posição 1 | Posição 2 | Posição 3 | Posição 4 | Maior fração | Limite (40%) |
|---|---|---|---|---|---|---|---|---|---|
| 00 | 10 | 7 | 3 | 7 (70%) | 4 (40%) | 2 (20%) | 0 | 70% | Excede |
| 01 | 12 | 8 | 4 | 12 (100%) | 4 (33%) | 0 | 0 | 100% | Excede |
| 02 | 12 | 9 | 3 | 12 (100%) | 3 (25%) | 0 | 0 | 100% | Excede |

Detalhes:

- Nos Módulos 01 e 02, toda questão `single` tem a resposta correta na posição 1 (8 de 8 e 9 de 9). No Módulo 00, são 4 de 7 na posição 1, 1 na posição 2 e 2 na posição 3. A posição 4 nunca é a correta.
- As 10 questões `multiple` dos três módulos têm exatamente as posições 1 e 2 corretas.
- As alternativas usam os ids `a`, `b`, `c`, `d` (e `e`) na ordem do arquivo. O frontend não mostra letras: usa o `id` só como valor do campo. Reordenar não quebra a interface.
- As explicações de todas as alternativas começam com "Correta." ou "Incorreta." e essa marca está coerente com `correct` nas 34 questões. Nenhum texto cita a posição de outra alternativa ("a anterior", "acima", "alternativa B").
- O gabarito não é guardado em nenhum outro arquivo. O progresso guarda só a nota. O Simulado guarda ids de questão, não de alternativa.

Fora do escopo de P2: a alternativa correta é a mais longa em 17 das 24 questões `single` (4 de 7, 6 de 8 e 7 de 9). O design não corrige nem mede esse indício. Ele deve virar uma issue de acompanhamento, aberta pelo mantenedor.

### Conteúdo e regras de P1

Varredura de `labs/` contra as regras (a) a (e):

- Todos os steps declarados em cada `metadata.json` têm os arquivos esperados (`content.md`, `scenario.md`, `<trilha>.md`, `hint-<trilha>.md` ou `quiz.json`). Nenhum arquivo ausente.
- Há 76 Destaques, todos com um dos quatro marcadores: 16 `[!COST]`, 20 `[!EXAM]`, 21 `[!TIP]` e 19 `[!WARNING]`.
- Há 11 imagens em Markdown, todas com caminho `assets/<nome>.svg` e texto alternativo preenchido.
- Os links de preços (`pricing_url` nos `metadata.json` e um link no step 16 do Módulo 02) apontam para `https://aws.amazon.com/`.
- Nenhum valor em USD no conteúdo.
- O Módulo 00 é teórico (`has_infrastructure: false`, sem `cost_notice`, sem `cloudformation/`). O lint precisa aceitar essa forma.

Conclusão: com o conteúdo atual, as regras (a) a (e) não geram Violação. Só o viés do quiz falha.

### Pontos de integração

- O job `tests` do `ci.yml` executa `python -m pytest tests/unit tests/security -q`. Um teste novo em `tests/unit/` entra na suíte bloqueante sem mexer no workflow.
- Os testes carregam scripts de `scripts/` por `importlib.util.spec_from_file_location` (precedente: `tests/security/test_check_dco.py`, `tests/unit/test_exam_coverage.py`).
- O arquivo `tests/security/test_repository_policy.py` já exige que todo `uses:` dos workflows esteja fixado por SHA de 40 caracteres. O workflow novo herda essa checagem.
- A API exige, em `POST`, os cabeçalhos `Host` e `Origin` de `127.0.0.1` ou `localhost` na porta publicada, `Content-Type: application/json` e `X-Workshop-Request: 1` (ADR-0004).
- `docker-compose.yml` não usa `container_name`. Com `COMPOSE_PROJECT_NAME` próprio, os containers e as redes do e2e não colidem com os do estudante. O volume `./progress:/app/progress` é fixo, então o e2e o sobrescreve com um arquivo Compose temporário.
- O container usa `AWS_DEFAULT_REGION` (padrão `us-east-1`) e os validadores calculam os nomes a partir dela. O boto3 do host precisa usar a mesma Region.
- A stack se chama `workshop-<lab_id>` e recebe as tags `Project=aws-data-engineer-workshop` e `Lab=<lab_id>`. Os nomes dos serviços da Lista de recursos do e2e vêm de `cost_notice` em `labs/<lab_id>/metadata.json`, carregado por `LabCatalog`.
- `start.py` expõe `main(env, run, browser_open, ...)` com injeção de dependências, `default_port_checker` e usa `host_credentials.export_credentials`. O e2e reaproveita essas peças.

## Architecture

### Lint de conteúdo

```mermaid
flowchart TD
    A["lint_content.py<br/>lint_all()"] --> B{"Módulo existe<br/>em labs/?"}
    B -- não --> V["Violação MODULO-AUSENTE"]
    B -- sim --> C["Ler metadata.json"]
    C --> D["Regra a: JSON e arquivos de step"]
    C --> E["Quiz: app.quiz.parse_quiz<br/>(regra f) + QUIZ-EXPLICACAO"]
    E --> F["Viés: fração por posição<br/>(P2)"]
    C --> G["Varrer .md, .json e .svg do módulo"]
    G --> H["Regras b, c, d, e"]
    D --> R["Lista de Violações<br/>ordenada"]
    F --> R
    H --> R
    V --> R
    R --> T["pytest: falha se a lista não é vazia<br/>(job tests do CI)"]
    R --> S["Linha de comando:<br/>código 1 se há Violação"]
```

O mesmo módulo atende dois usos: os testes chamam `lint_all` e falham quando a lista não está vazia; o Executor roda `python scripts/lint_content.py` para ver as linhas de Violação e o código de saída.

### CI e workflow de links

- `ci.yml` não muda: continua com os mesmos jobs (`tests`, `dco`, `secrets`, `dependencies`, `dockerfile`, `cloudformation`). Não há job `content-lint`.
- `links.yml` é um workflow à parte, com gatilhos `schedule` (semanal) e `workflow_dispatch`. Nunca roda em `pull_request`, e por isso não gera check no PR e não entra nos checks obrigatórios.

```mermaid
flowchart TD
    S["schedule semanal ou workflow_dispatch"] --> K["checkout (SHA fixo, sem credenciais)"]
    K --> P["setup-python (SHA fixo)"]
    P --> L["python scripts/check_links.py"]
    L --> X["Extrai links https externos<br/>dos .md, metadata.json e .svg<br/>dos Módulos 00, 01 e 02"]
    X --> Q["Confere cada link único<br/>(HEAD, depois GET)"]
    Q --> R{"Algum link falhou?"}
    R -- sim --> F["Lista link e arquivo de origem<br/>e termina com código 1 (execução falha)"]
    R -- não --> O["Resumo e código 0"]
```

### Teste e2e

```mermaid
flowchart TD
    A["e2e_modulo.py &lt;módulo&gt;"] --> B{"Argumento válido?"}
    B -- não --> E2["Sai com 2"]
    B -- sim --> C["Pré-condições sem efeito:<br/>porta 5052, credenciais, Docker, conta"]
    C -- falha --> E3["Sai com 3"]
    C --> D["Lista de recursos + confirmação"]
    D -- não confirmou --> E5["Sai com 5"]
    D --> F["Sobe a Plataforma isolada<br/>(projeto workshop-e2e, porta 5052)"]
    F --> G["Checagem prévia: nomes fixos<br/>do módulo não existem na conta"]
    G -- existem --> E3
    G --> H["Deploy da stack e espera"]
    H --> I["Para cada step task:<br/>validar (falha esperada), ação, validar (acerto esperado)"]
    I --> J["Teardown (sempre)"]
    J --> K["Conferência de Sobras"]
    K --> L["Derruba os containers e apaga o temporário"]
    L --> M["Relatório e código de saída"]
    H -. falha ou Ctrl+C .-> J
    I -. falha ou Ctrl+C .-> J
```

Tudo depois de "Sobe a Plataforma" fica dentro de um `try/finally` que executa, nesta ordem, Teardown, conferência de Sobras e `docker compose down`. As pré-condições e o aviso vêm antes de qualquer chamada que crie algo, na conta ou no Docker.

## Components and Interfaces

### 1. `scripts/lint_content.py`

Somente biblioteca padrão. Compatível com o Python 3.9 do host (README), sem sintaxe mais nova. Importa `app.quiz` (também só biblioteca padrão) e não chama a AWS nem a rede (Requirements 2.6 e 3.5).

**Interface pública.** Os nomes abaixo são o contrato usado pelos testes e pela linha de comando.

| Elemento | Papel |
|---|---|
| `Violation` (imutável, ordenável) | Campos `path` (relativo à raiz, com `/`), `line` (1-based ou vazio), `rule` e `message`. Tem `format()`, que gera a linha de saída `caminho:linha: [REGRA] mensagem`. |
| `parse_line` | Inverso de `format`, usado nos testes. |
| `lint_module(labs_dir, lab_id)` | Lista de Violações de um módulo. |
| `lint_all(labs_dir, modules)` | Lista de Violações dos Módulos_Alvo_Lint, ordenada por (`path`, `line`, `rule`). |
| `quiz_bias(questions)` | Mapa posição (1-based) para fração (`Fraction`). |
| `main(argv)` | Imprime as linhas e o resumo e devolve o código de saída. |

`TARGET_MODULES` é `lab-00`, `lab-01` e `lab-02`. A única opção da linha de comando é `--labs-dir` (padrão: `labs/` da raiz do repositório), para os testes.

**Uso dentro dos testes.** `tests/unit/test_lint_content.py` carrega o script por `spec_from_file_location`, chama `lint_all` sobre os `labs/` reais e falha com a lista formatada se houver Violação. É esse teste que bloqueia o merge pelo job `tests`. Os testes não precisam de credenciais AWS nem de rede.

#### Regras

Cada regra tem um identificador estável, usado na saída e nos testes.

| Regra | P1 | Verificação | Arquivo da Violação |
|---|---|---|---|
| `MODULO-AUSENTE` | | O diretório `labs/<lab_id>` não existe. | `labs/<lab_id>` |
| `META-JSON` | a | `metadata.json` existe, é UTF-8 e JSON válido, e tem `steps` como lista de objetos com `step_id` seguro. | `metadata.json` (linha do erro de JSON) |
| `META-ARQUIVO` | a | Cada step referencia só arquivos que existem: `info`, `deploy`, `teardown` e `completion` usam `content.md`. `task` usa `scenario.md` e, para cada Trilha em `paths`, `<trilha>.md` e `hint-<trilha>.md`. `quiz` usa `quiz.json`. Módulo com `has_infrastructure: true` exige `cloudformation/stack.yaml`. | arquivo ausente |
| `IMG-CAMINHO` | b | O destino de `![alt](destino)` casa com `assets/<nome>.svg` ou `.png`, com o mesmo padrão de nome de `markdown.js` e da rota de assets. | `.md` e linha |
| `IMG-ARQUIVO` | b | O arquivo `assets/<nome>` existe no próprio módulo. | `.md` e linha |
| `IMG-ALT` | b | O texto alternativo não é vazio nem só espaços. | `.md` e linha |
| `PRECO-LINK` | c | Todo `pricing_url` de `cost_notice` e todo link Markdown cujo destino contenha `/pricing` ou cujo rótulo contenha "preço" usa `https` e host exatamente `aws.amazon.com`, sem usuário nem porta. | `metadata.json` ou `.md` |
| `USD` | d | Nenhum valor em USD em `.md`, `.json` ou `.svg`. | arquivo e linha |
| `DESTAQUE` | e | Toda linha `> [!MARCADOR]` fora de bloco de código usa `EXAM` ("Na prova"), `COST` ("Custo"), `TIP` ("Boas práticas") ou `WARNING` ("Atenção"). A comparação diferencia maiúsculas, como o renderizador. | `.md` e linha |
| `QUIZ-FORMATO` | f | `app.quiz.parse_quiz` aceita o `quiz.json`. A mensagem repete a do parser. Em termos de conteúdo: questão `single` tem 4 alternativas e exatamente 1 correta; questão `multiple` tem 5 ou mais alternativas, 2 ou mais corretas e nem todas corretas; todo id em `correct` existe entre as alternativas. | `quiz.json` |
| `QUIZ-EXPLICACAO` | g | A explicação de cada alternativa começa com "Correta." quando o id está em `correct` e com "Incorreta." quando não está. A Violação informa Módulo, questão e Alternativa (Requirement 5.3). | `quiz.json` |
| `QUIZ-VIES` | P2 | Para cada posição, a fração de questões do módulo com alternativa correta nela é no máximo 2/5. | `quiz.json` |

Notas das regras:

- **Padrões de `USD`.** Valor é um número ligado a `USD`, `US$`, `$` ou às palavras "dólar", "dólares" e "dollars", em qualquer ordem (por exemplo `US$ 12`, `$0.023`, `12 USD`, `10 dólares`). O padrão `$<dígito>` não vale dentro de bloco de código nem de código inline, onde `$1` e `${VAR}` são comuns no shell. A palavra "USD" sozinha não é valor e não gera Violação (ADR-0008).
- **Blocos de código.** As regras `IMG-*`, `DESTAQUE` e `$<dígito>` ignoram trechos entre cercas de três crases e entre crases simples. Assim, os exemplos de sintaxe nos módulos de teoria não geram falso positivo.
- **`PRECO-LINK`.** `https://aws.amazon.com.exemplo.com/` e `https://aws.amazon.com@exemplo.com/` falham, porque a comparação é feita sobre o host analisado por `urllib.parse`, não por prefixo de texto.
- **`META-ARQUIVO`.** Segue o contrato de `LabCatalog`. A relação inversa (pasta de step que o metadata não cita, como o `step-13` retirado do Módulo 02) fica fora do escopo.
- **`QUIZ-EXPLICACAO`.** É a regra (g) de P1 e o Requirement 5. A convenção é documentada no CONTRIBUTING (seção "Como escrever um módulo", subseção do formato do quiz): cada `explanation` começa com "Correta." ou "Incorreta.", conforme a alternativa. Um teste de exemplo confere que o CONTRIBUTING contém os dois prefixos (Requirement 5.4).
- **Caminhos seguros.** `step_id` precisa casar com `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$` e todo arquivo resolvido precisa ficar dentro do diretório do módulo, sem seguir link simbólico. Um PR não pode fazer o lint ler arquivos fora do repositório.
- **Texto das mensagens.** As mensagens não repetem trechos do arquivo além do mínimo (nome da regra, posição, fração). Caracteres de controle e quebras de linha em valores interpolados são trocados por espaço. Uma linha de saída sempre começa com um caminho, nunca com `::`, para o log do CI não interpretar texto do PR como comando de workflow.

#### Viés do quiz (P2)

- O cálculo junta todos os steps `quiz` do módulo (hoje há um por módulo).
- Para cada questão, descobre a posição (1-based) de cada id em `correct` e conta cada posição distinta uma vez. A fração da posição é essa contagem dividida pelo total de questões do módulo.
- O limite é 2/5, comparado com `Fraction`, sem ponto flutuante. Em 10 questões, 4 por posição (40%) passa e 5 (50%) falha. Em 12 questões, 4 passa e 5 (41,7%) falha.
- Cada posição acima do limite gera uma Violação com Módulo, posição e fração medida, por exemplo: `lab-01: 100% das questões (12 de 12) têm alternativa correta na posição 1; limite 40%`.
- Com menos de 3 questões o limite é impossível de cumprir (1 questão dá 100%). A regra não é avaliada nesse caso. Nenhum módulo atual está nessa faixa.

#### Saída e código de saída (linha de comando)

- Cada Violação é uma linha em `stdout`, ordenada por (`path`, `line`, `rule`), para a saída ser determinística.
- A última linha resume: `Lint de conteúdo: N violações em M arquivos.` ou `Lint de conteúdo: nenhuma violação em 3 módulos.`
- Código 0 sem Violação. Código 1 com ao menos uma Violação, incluindo `MODULO-AUSENTE`. Código 2 para argumento desconhecido ou erro inesperado (a exceção é mostrada e o script nunca termina com 0 por engano).
- Um arquivo ilegível ou com bytes inválidos vira Violação, não um traceback.

### 2. Correção do viés nos quizzes

Mudança de conteúdo nos três `quiz.json`, feita uma vez, sem código de produção novo e sem alterar nada em `app/`.

Procedimento por questão:

1. Escolher a posição-alvo da alternativa correta (ou o par de posições, nas questões `multiple`) conforme o plano abaixo.
2. Mover cada alternativa inteira. O objeto com `text` e `explanation` anda junto, sem editar nenhum dos dois textos.
3. Reatribuir os ids pela nova ordem (`a`, `b`, `c`, `d`, `e`) e atualizar `correct` para os novos ids.
4. Não alterar `prompt`, `domain`, `skills`, `type` nem os textos.

Alvos: no máximo 3 questões por posição no Módulo 00 (30%) e no máximo 4 nos Módulos 01 e 02 (33%). A margem sobre o limite de 40% evita que a próxima questão acrescentada reprove o lint. O plano abaixo é uma sugestão, gerada para ficar sem padrão repetitivo. Posições a partir de 1.

| Questão | Módulo 00 | Módulo 01 | Módulo 02 |
|---|---|---|---|
| q1 | 2 | 1 | 4 |
| q2 | 4 | 1 e 3 | 3 |
| q3 | 4 e 5 | 3 | 1 e 5 |
| q4 | 3 | 2 | 3 |
| q5 | 1 e 4 | 2 e 5 | 2 |
| q6 | 1 | 1 | 2 e 4 |
| q7 | 2 | 3 | 1 |
| q8 | 3 | 2 | 2 |
| q9 | 2 | 4 | 1 |
| q10 | 1 e 3 | 2 e 5 | 1 e 5 |
| q11 | | 4 | 3 |
| q12 | | 1 e 5 | 4 |
| Contagem por posição | 1:3, 2:3, 3:3, 4:3, 5:1 | 1:4, 2:4, 3:3, 4:2, 5:3 | 1:4, 2:3, 3:3, 4:3, 5:2 |

O plano precisa respeitar o tipo de cada questão: as `multiple` têm 5 alternativas e as `single` têm 4, então a posição 5 só existe nas `multiple`. O número de questões `single` e `multiple` de cada módulo e o domínio de cada uma não mudam.

**Garantia de que a nota não muda.** A nota de uma questão depende de qual alternativa (identificada pelo texto) o estudante marca. Dois testes cobrem isso (Requirement 6.5):

- Um teste de propriedade aplica permutações arbitrárias a questões geradas, com a mesma rotina de reordenação usada como apoio nos testes, e confere que, para toda seleção de alternativas (identificadas pelo texto), `app.quiz.grade` devolve o mesmo resultado antes e depois.
- Um teste de conteúdo compara cada `quiz.json` do diretório de trabalho com a versão em `origin/release/v0.3.0` (lida com `git show`). Para cada questão, o conjunto de textos corretos, o texto e a explicação de cada alternativa e todos os campos fora de `options` e `correct` precisam ser iguais. O teste é ignorado (`skip`) quando o `git` ou a referência não existem, como no checkout raso do CI. Ele prova a correção feita neste PR e pode ser removido depois do merge.

O servidor continua a corrigir pelos ids (`app.quiz.grade`) e `public_questions` continua a omitir `correct` e `explanation` (ADR-0009, Requirement 6.6). A suíte completa continua passando (Requirement 6.7).

### 3. Lint dentro do job `tests` (sem mudança no CI)

- O arquivo `.github/workflows/ci.yml` não é alterado. O comando do job `tests` já cobre `tests/unit` e `tests/security`.
- O teste `tests/unit/test_lint_content.py` roda o lint sobre os `labs/` reais. Se `lint_all` devolver uma Violação, o teste falha, o job `tests` termina como falho e o merge fica bloqueado pelo check obrigatório que já existe (Requirements 3.1 a 3.3).
- Um teste em `tests/security/test_ci_content_lint.py` lê `ci.yml` como texto e confere que o conjunto de jobs é o esperado (sem `content-lint` nem qualquer job novo), que o job `tests` continua chamando `tests/unit`, e que nenhum job chama `e2e_modulo` (Requirements 3.4 e 7.8).
- **Ação do mantenedor, fora do repositório:** nenhuma. A configuração de checks obrigatórios do GitHub não muda.
- `.github/` e `scripts/` estão no CODEOWNERS, então este PR exige a revisão do mantenedor.

### 4. Conferência semanal de links (`links.yml` e `scripts/check_links.py`)

**Workflow `.github/workflows/links.yml`.**

| Item | Definição |
|---|---|
| Nome | "Links externos" |
| Gatilhos | `schedule` com cron semanal e `workflow_dispatch`. Sem `pull_request`, `pull_request_target` nem `push`. |
| Permissões | `permissions: contents: read` no nível do workflow, sem permissões extras em nenhum job. |
| Credenciais | Nenhum `secrets.*`, nenhuma variável `AWS_*`, nenhuma action de credenciais. `persist-credentials: false` no checkout. |
| Actions | Somente `actions/checkout` e `actions/setup-python`, fixadas pelos mesmos SHAs de 40 caracteres do `ci.yml`, com o comentário de versão. |
| Execução | `timeout-minutes` curto, grupo de `concurrency` próprio sem `cancel-in-progress` ambíguo, um único job que roda `python scripts/check_links.py`. Sem `pip install`. |
| Relação com o CI | Independente do `ci.yml`. Não entra nos checks obrigatórios e, como não roda em PR, não bloqueia nada. |
| Aviso de falha | A execução falha e o GitHub avisa por e-mail quem a agendou. O workflow não abre issue nem comenta (isso exigiria `issues: write`). A lista dos links quebrados aparece no log. |

**Script `scripts/check_links.py`.** Somente biblioteca padrão. Importa `lint_content` para reaproveitar a lista de arquivos de conteúdo e o recorte de blocos de código, sem duplicar regra.

| Etapa | Comportamento |
|---|---|
| Extração (pura, sem rede) | Para cada arquivo `.md`, `metadata.json` e `.svg` dos Módulos_Alvo_Lint, junta os destinos `http://` e `https://` de links Markdown, de autolinks e de campos de URL do `metadata.json`. Guarda, para cada URL, os arquivos e as linhas de origem. Ignora links relativos, âncoras e URLs de exemplo dentro de bloco de código. |
| Conferência (rede) | Uma requisição `HEAD` por URL única. Se o servidor responder 403, 405 ou 501, tenta `GET`. Segue até 5 redirecionamentos, só para `https`. Tempo limite de 15 s por requisição, no máximo 2 novas tentativas com espera crescente em falha de rede ou resposta 5xx e 429. Cabeçalho `User-Agent` identifica o repositório. Sem cookies, sem credenciais. |
| Resultado | Sucesso é resposta 2xx depois dos redirecionamentos. Qualquer outra coisa, inclusive `http://` sem redirecionamento para `https`, é link quebrado. |
| Relatório | Uma linha por link quebrado, com URL, motivo (código HTTP ou erro) e cada arquivo de origem com linha. Valores interpolados passam pelo mesmo saneamento de controle e de `::` do lint. A última linha resume o total. |
| Código de saída | 0 sem link quebrado. 1 com ao menos um. 2 para erro inesperado. |

A extração e o relatório ficam em funções separadas da rede, para os testes usarem um transporte falso. Nenhum teste da suíte acessa a rede.

### 5. `scripts/e2e_modulo.py`

Compatível com o Python 3.9 do host. Usa a biblioteca padrão mais o `boto3`, que o Python_Principal já tem (`requirements.txt`). Importa `start` e `host_credentials` da raiz do repositório.

Uso, sempre com o Python_Principal (Requirement 11.1):

- `.venv/bin/python scripts/e2e_modulo.py 01`
- `.venv/bin/python scripts/e2e_modulo.py 02`

Valores aceitos: `01`, `1`, `lab-01`, `02`, `2`, `lab-02`. Não há opção para pular a confirmação. O CI não executa o script (Requirement 7.8).

#### Modo `--sem-docker`

`python scripts/e2e_modulo.py 01 --sem-docker` troca só a Plataforma. O restante do fluxo (`run_e2e`, solvers, Teardown, conferência de Sobras) é o mesmo. O modo Docker continua sendo o padrão. A decisão está no ADR-0014 (decisão 8). Com chaves no ambiente, o cliente boto3 do host recebe as mesmas credenciais validadas que o processo filho (sem `AWS_PROFILE`), e `refresh` não reinicia o filho: avisa que a execução precisa caber na validade das chaves. Sem teste automatizado: o launcher real e o ramo Windows.

- `build_deps(lab_id, env, sem_docker)` monta `Deps` com `LocalPlatform` no lugar de `IsolatedPlatform`, sem checar o Docker, e `NO_DOCKER_NOTICE` avisa que container e gateway não são exercitados.
- `resolve_temporary_credentials(env, profile, export, now)`: com chaves no ambiente, exige `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` e `AWS_CREDENTIAL_EXPIRATION` (a expiração real, sem valor presumido); sem `AWS_SESSION_TOKEN`, recusa como chave de longa duração (ADR-0002). Sem chaves, usa `host_credentials.export_credentials(profile)` (SSO ou `aws login`). Credencial expirada é recusada. Os erros saem com código 3.
- `LocalPlatform` inicia `app.server:create_app` com `werkzeug.serving.make_server('127.0.0.1', 5052, ...)`, nunca em `0.0.0.0`. O ambiente do filho é mínimo (`PATH`, `HOME`, proxy e CA), mais `WORKSHOP_PORT`, `WORKSHOP_PROGRESS_FILE` em diretório temporário, `AWS_DEFAULT_REGION`, arquivos de credenciais e config apontando para `os.devnull`, metadados EC2 desligados e as variáveis de `host_credentials.to_environment`, que inclui `WORKSHOP_CREDENTIALS_EXPIRATION`.
- A prontidão vem de `GET /health` com limite de 60 s. Se o processo morrer ou o limite estourar, o filho é parado e as últimas linhas do log saem mascaradas.
- O filho roda com `start_new_session` (em Windows, novo grupo de processos), então o Ctrl+C do terminal atinge só o script. `down()` é idempotente: `terminate`, depois `kill` se passar de 10 s, e remove o diretório temporário. O `finally` de `run_e2e` o chama, inclusive após `KeyboardInterrupt`.
- `refresh()` resolve as credenciais de novo e reinicia o processo, sem derrubar o servidor atual se a renovação falhar. Com chaves no ambiente não há renovação: `main` emite `NO_REFRESH_NOTICE` na partida, junto de `NO_DOCKER_NOTICE`, e `refresh()` repete o aviso sem reiniciar o filho.

#### Códigos de saída

| Código | Significado |
|---|---|
| 0 | Todos os steps passaram, o Teardown terminou e não há Sobras. |
| 1 | Algum step falhou ou o deploy falhou. O Teardown foi feito e não há Sobras. |
| 2 | Argumento inválido ou uso incorreto. Nada foi criado. |
| 3 | Pré-condição não atendida: porta 5052 ocupada, credenciais inválidas, Docker ausente, a Plataforma não subiu, ou nomes do módulo já existentes na conta. Nada foi criado. |
| 4 | Há Sobras, ou não foi possível conferir. Tem precedência sobre 1 e 130. |
| 5 | O executor não confirmou a criação dos recursos. Nada foi criado. |
| 130 | Interrompido com Ctrl+C. O Teardown foi feito e não há Sobras. |

#### Estrutura e injeção de dependências

Para testar sem AWS nem Docker, o fluxo é uma função `run_e2e(lab_id, deps)` e toda a E/S entra por um objeto de dependências. `main(argv)` monta as dependências reais.

| Dependência | Papel |
|---|---|
| `out`, `ask` | Saída de texto e leitura da confirmação (EOF vale como resposta vazia). |
| `check_port`, `export_credentials`, `docker_available`, `caller_identity` | Pré-condições sem efeito. `export_credentials` é o de `host_credentials`. |
| `platform_up`, `platform_down` | Subir e derrubar a Plataforma isolada, com `start.main`. |
| `api` (`PlatformApi`) | Chamadas HTTP à Plataforma com os cabeçalhos da ADR-0004: `deploy`, `stack_status`, `validate`, `teardown`, `session` e `lab`. |
| `aws` (`AwsAccount`) | boto3 do host, Region fixa: `stack_resources`, `exists`, `preexisting` e `delete`. |
| `solvers` | Mapa de step para a ação de referência, com o Ledger. |
| `clock`, `sleep` | Tempo e espera, trocáveis nos testes. |

Funções puras de apoio, testáveis sem E/S: `parse_module` (argumento para `lab-NN` ou vazio), `format_resource_plan`, `compose_env`, `resolve_exit_code` e `format_leftovers`.

Tipos de dados:

| Tipo | Campos |
|---|---|
| `Resource` | `kind` (stack, s3-bucket, lambda, iam-role, log-group, glue-database, glue-crawler, s3-access-point, log-streams), `ident` e `region`. |
| `Ledger` | Lista dos `Resource` que a execução criou fora da stack. O solver registra cada item logo depois de criá-lo. |
| `StepResult` | `step_id`, `passed` e `message` (sem credenciais; vazia quando passou). |
| `Leftover` | `resource` e `verified` (falso quando o tipo não tem verificador). |

#### Sequência de `run_e2e`

1. **Pré-condições sem efeito** (código 3):
   - Porta 5052 livre (Requirement 11.3). Ocupada: informa a porta e o conflito.
   - Credenciais do profile em `AWS_PROFILE`. Credenciais ausentes, expiradas ou de longa duração viram uma mensagem que orienta AWS IAM Identity Center (SSO) ou `aws login` (Requirement 11.4). Nenhum valor de credencial é impresso.
   - Docker disponível.
   - Identidade da conta pelo STS e Region de `AWS_DEFAULT_REGION` (padrão `us-east-1`). Imprime só conta, Region e profile (Requirement 11.5).
2. **Lista de recursos e confirmação** (código 5): `format_resource_plan` monta o texto com a Region, os nomes dos serviços de `LabCatalog(labs_dir).get_lab(lab_id).cost_notice` (a mesma fonte da Plataforma, Requirement 9.5), a stack `workshop-<lab_id>`, os recursos de `FIXED_NAMES` criados fora da stack e, no Módulo 02, o resíduo `/aws-glue/crawlers`. O texto não tem custo, USD nem links de preços (Requirement 9.2). O Aviso de custo do produto não muda (ADR-0008). Depois pergunta `Digite "sim" para criar esses recursos:`. Só a resposta `sim` (comparada depois de `strip()` e `lower()`) prossegue. Qualquer outra, resposta vazia ou EOF encerra com 5 (Requirements 9.3 e 9.4).
3. **Sobe a Plataforma isolada.** `compose_env` copia o ambiente do chamador, define `WORKSHOP_PORT=5052`, `COMPOSE_PROJECT_NAME=workshop-e2e`, `AWS_PROFILE`, `AWS_DEFAULT_REGION` e um `COMPOSE_FILE` com um override temporário que troca só o volume de progresso. Chama `start.main` sem abrir o navegador. Falha: código 3. Daqui em diante tudo roda dentro do `try/finally` de limpeza (Requirement 11.2).
4. **Checagem prévia de propriedade.** `aws.preexisting(lab_id)` procura os nomes fixos que a prática vai criar fora da stack: Access Point `analytics` (Módulo 01) e crawlers `workshop-lab-02-pedidos` e `workshop-lab-02-fontes` (Módulo 02). Procura também a stack `workshop-<lab_id>`. Se algo existir, o script sai com 3 e lista os itens e como removê-los. Isso garante que o Teardown nunca apague um recurso do estudante com o mesmo nome (Requirement 10.7).
5. **Deploy.** `api.deploy(lab_id)`, depois consulta `stack_status` a cada 10 s até `CREATE_COMPLETE` (limite de 20 min). Estados de falha ou o limite viram falha de deploy.
6. **Steps `task` não opcionais**, na ordem do `metadata.json`. O step opcional `step-15` do Módulo 01 é pulado (Requirement 7.5). Para cada step, em sequência:
   1. **Validação antes** (Requirement 8.1). `validate` com resultado esperado `passed == false`. Se passar, o step falha com a indicação "o validador aprovou antes da ação" (Requirement 8.3).
   2. **Erro de propósito**, quando a prática define um (Requirement 8.5): o solver executa a variante errada, a validação precisa reprovar, e só então o solver aplica a correção.
   3. **Ação.** O solver executa a prática pela trilha CLI com boto3 e registra no Ledger cada recurso criado fora da stack.
   4. **Validação depois** (Requirement 8.2). `validate` com resultado esperado `passed == true`, com até 3 tentativas e 20 s entre elas (propagação de notificação do S3, estado de crawler). Se reprovar nas três, o step falha com a mensagem retornada pelo validador (Requirement 8.4).
   5. O resultado do step é `passou` ou `falhou`, sem credenciais.
   O primeiro step que falhar interrompe os seguintes, porque os steps do Módulo 02 dependem uns dos outros.
7. **Teardown e conferência** (seção abaixo).
8. **Relatório** (Requirement 7.6): uma linha por step (`step-04  passou`), o resultado do Teardown, as Sobras ou a confirmação "Nenhuma Sobra encontrada.", e o código de saída.

A documentação do e2e (docstring do script, README e CONTRIBUTING) cita, como origem da exigência de validar antes e depois, o ADR-0011 ("cada prática pela trilha CLI com falha antes e acerto depois") e o item 2 da issue #24 (Requirement 8.6).

#### Solvers (referência de cada prática, Trilha CLI)

| Módulo | Step | Ação do solver |
|---|---|---|
| 01 | step-04 | Copia cada objeto de `entrada/` do bucket raw para `pedidos/dt=<data>/pedidos-<data>.csv` ou `clientes/<cliente>.json` e apaga o original. |
| 01 | step-06 | Habilita o versionamento do bucket raw. |
| 01 | step-08 | Aplica a regra de ciclo de vida de `pedidos/` do `scenario.md`: Standard-IA aos 30 dias, Glacier Instant Retrieval aos 90, expiração aos 365, versões antigas aos 30. |
| 01 | step-10 | Configura a notificação de eventos (criação, prefixo `pedidos/`, sufixo `.csv`, destino Lambda `workshop-lab-01-indexador`, com a permissão de invocação) e copia `dt=2026-03-10` para `dt=2026-03-11`. |
| 01 | step-12 | Apaga `clientes/cliente-0042.json` sem versão (delete marker) e depois apaga todas as versões e o marker. |
| 01 | step-14 | Cria o Access Point `analytics` no bucket curated e a política com `s3:GetObject` só em `resumos/*` para a role `workshop-lab-01-analista-<region>`. |
| 02 | step-04 | Cria o crawler `workshop-lab-02-pedidos` (sob demanda), executa e espera `READY`. |
| 02 | step-06 | Cria o crawler `workshop-lab-02-fontes` (três fontes, prefixo `raw_`, agenda diária, esquema só em log). |
| 02 | step-08 | Copia o objeto de `dt=2026-03-10` para `dt=2026-03-11` e registra a partição sem crawler. |
| 02 | step-11 | Grava `fornecedores/estoque-2026-03-10.csv`, executa o crawler, muda a política para `UPDATE_IN_DATABASE`, executa de novo. |

**Erros de propósito.** Cada solver declara, quando faz sentido, uma variante errada que o validador correspondente reprova explicitamente (por exemplo, uma política do Access Point com escopo largo demais ou uma regra de ciclo de vida com prefixo errado). A lista final sai da leitura dos ramos de erro de `app/validators/lab01.py` e `lab02.py` durante a implementação. Práticas sem ramo de erro explícito no validador não têm erro de propósito.

Os solvers são a "solução de referência" do módulo. Quando um `scenario.md` mudar, o solver correspondente precisa mudar junto. O e2e detecta o descompasso, porque o validador reprovaria.

#### Teardown e conferência de Sobras

Executado sempre, uma vez, no `finally` (Requirements 10.1 a 10.3):

1. Passa a ignorar Ctrl+C, com a mensagem "Teardown em andamento, aguarde. Interromper agora pode deixar recursos na conta."
2. Antes do Teardown, tira o **snapshot da stack** (tipo e id físico de cada recurso, inclusive as roles e as funções com nome gerado). Se a stack não existir, o snapshot é vazio.
3. Se a sessão da Plataforma estiver expirada ou com menos de 10 minutos, executa `start.py --refresh` para o container receber credenciais novas.
4. Chama `api.teardown(lab_id)` e consulta `stack_status` a cada 10 s até a stack sumir (HTTP 404) ou chegar a `DELETE_COMPLETE` (limite de 30 min). Em `DELETE_FAILED`, repete `api.teardown` uma vez, como o step 15 do Módulo 02 orienta o estudante.
5. **Limpeza do Ledger.** Para cada item do Ledger que ainda existe, `aws.delete(item)`. O Ledger só contém o que o solver registrou como criado fora da stack. Nada além disso é apagado diretamente.
6. **Conferência** (Requirement 10.4). O conjunto verificado é o snapshot da stack mais o Ledger mais a própria stack. Cada item passa por `aws.exists`, com repetições a cada 5 s por até 60 s, porque IAM e S3 propagam a exclusão com atraso. O que ainda existir é uma Sobra. Um item de tipo sem verificador conta como Sobra "não verificada" (falha fechada).
7. Os resíduos documentados em `residual_resources` que não são recursos da conta (arquivos locais) ficam fora. O grupo de logs `/aws-glue/crawlers` do Módulo 02 é residual esperado: o script confere apenas que não restam *streams* de log com o prefixo `workshop-lab-02-` e imprime o grupo como "residual documentado".
8. `format_leftovers` imprime, para cada Sobra, o tipo, o identificador e um comando de remoção manual (por exemplo `aws s3control delete-access-point --account-id <conta> --name analytics`), e o script sai com 4 (Requirement 10.5). Sem Sobras, imprime a confirmação "Nenhuma Sobra encontrada." (Requirement 10.6).
9. Em qualquer desfecho, `platform_down()` roda depois do Teardown: `docker compose -p workshop-e2e down --remove-orphans` e, se falhar, `stop` seguido de `rm -f`. O diretório temporário é apagado (Requirement 11.6).

#### Falhas e Ctrl+C

`SIGINT` vira `KeyboardInterrupt` no fluxo principal. O `finally` descrito acima roda em qualquer ponto: durante o deploy, entre steps ou dentro de um solver. Depois do Teardown, o código é 130, ou 4 se houver Sobras. Um segundo Ctrl+C durante o Teardown é ignorado com aviso, para não deixar a conta pela metade. Se o processo for morto à força (`kill -9`), o próximo `run_e2e` encontra os recursos na checagem prévia, recusa a execução e informa como removê-los.

**Verificação do Ctrl+C.** O comportamento é coberto por um teste de unidade obrigatório (Requirement 7.9), sem AWS, Docker nem rede: com `Deps` falsas, o teste injeta `KeyboardInterrupt` durante o deploy e, em outro caso, durante os steps (na validação e na ação de um solver). Em cada caso confere que o Teardown e a conferência de Sobras são chamados uma vez, depois da interrupção, que `platform_down` vem por último e que o código de saída é 130 (e 4 quando o fake registra Sobras). A conferência com Ctrl+C real na conta AWS é opcional (Requirement 7.10) e, se feita, é citada no corpo do PR.

### 6. Documentação, ADR e entrega

- **ADR-0014** (`docs/adr/0014-validacoes-automaticas-de-qualidade.md`), no modelo do `docs/adr/README.md`, com Status, Data, Contexto, Decisão, Alternativas rejeitadas e Consequências. Registra: o escopo dos Módulos_Alvo_Lint e Módulos_Alvo_E2E; o lint executado como testes pytest dentro do job `tests` (sem job novo); o Workflow_de_Links semanal, não bloqueante; o caráter manual do e2e; a validação antes e depois como exigência herdada do ADR-0011 e da issue #24; e a exclusão do step 15 do Módulo 01 do e2e, com os motivos (prática opcional, gera custo e usa duas Regions) (Requirements 1.1 a 1.3). Alternativas rejeitadas: job `content-lint` próprio (exigiria alterar os checks obrigatórios) e links conferidos no CI (rede instável bloquearia PR).
- **Índice** `docs/adr/README.md`: ganha a linha do ADR-0014 (Requirement 1.4). O teste existente já confere que todo ADR está no índice.
- **CONTRIBUTING**: na seção "Como escrever um módulo", descreve a convenção "Correta."/"Incorreta." no início de cada `explanation`, a regra de que `single` tem 1 correta e `multiple` tem 2 ou mais, e o limite de viés por posição. Descreve também como rodar o lint e o e2e (Requirements 5.4 e 12.7).
- **README**: os dois comandos, com o Python_Principal, a porta 5052, a lista de recursos, a confirmação e o fato de o e2e ser manual e fora do CI (Requirement 12.7).
- **Fluxo do PR** (Requirement 12):
  1. A branch sai da Release_Ativa (`release/v0.3.0`) e o PR a tem como destino.
  2. Ao abrir o PR, a branch é rebaseada sobre `origin/release/v0.3.0`.
  3. Se o rebase conflitar em um arquivo de `.kiro/specs/` (por exemplo, `aws-data-engineer-workshop/tasks.md`, que a sessão do Módulo 03 também edita), o conflito é resolvido mantendo as linhas que já existem na release, sem apagar nem reescrever as da sessão do Módulo 03.
  4. Commits em Conventional Commits, em português, com `git commit -s`, adicionando arquivos pelo caminho.
  5. O corpo do PR registra que o `links.yml` só poderá ser executado (por `workflow_dispatch` e por agendamento) depois de chegar à `main`, porque o GitHub só aciona esses gatilhos na branch padrão; a verificação dele é feita depois do merge (Requirement 12.8). Também cita se a conferência manual do Ctrl+C real foi feita (Requirement 7.10).
  6. O PR fica sem merge até a aprovação do mantenedor.
- **Tasks**: registradas em `.kiro/specs/validacoes-automaticas-qualidade/tasks.md`, neste spec, com referência aos Requirements deste documento pelo número e sem o teste de interface com Playwright (issue #21) (Requirement 13). A decisão anterior, de registrá-las no spec `aws-data-engineer-workshop`, foi revista.

## Error Handling

### Lint

| Situação | Tratamento |
|---|---|
| Módulo ausente | Violação `MODULO-AUSENTE`, código 1 na linha de comando e falha do teste no pytest. |
| `metadata.json` inválido ou ilegível | Violação `META-JSON`. As verificações que dependem dele são puladas, e as independentes (varredura de `.md`, `.svg`) continuam. |
| `quiz.json` inválido | Violação `QUIZ-FORMATO` com a mensagem do parser. O viés e a explicação desse quiz não são calculados. |
| Arquivo com bytes inválidos | Violação na regra do arquivo, sem traceback. |
| `step_id` com `..` ou `/`, ou link simbólico | Violação `META-ARQUIVO`. O arquivo não é lido. |
| Exceção inesperada | Mensagem em `stderr` e código 2 na linha de comando. Nunca 0. |

### Conferência de links

| Situação | Tratamento |
|---|---|
| Link com resposta fora de 2xx, tempo esgotado ou erro de TLS | Entra no relatório com motivo e arquivo de origem. Código 1. |
| Falha transitória (5xx, 429, rede) | Até 2 novas tentativas com espera crescente. Persistindo, vira link quebrado. |
| Redirecionamento para `http://` ou mais de 5 redirecionamentos | Link quebrado. |
| Arquivo ilegível | Registrado no relatório como falha de leitura. Os demais arquivos continuam. |
| Exceção inesperada | Mensagem em `stderr` e código 2. |

### E2E

| Situação | Tratamento | Código |
|---|---|---|
| Argumento inválido, ausente ou dois módulos | Lista `01` e `02` e sai. Nenhuma chamada externa. | 2 |
| Porta 5052 ocupada | Informa o conflito e sugere liberar a porta. | 3 |
| Credenciais ausentes, expiradas ou de longa duração | Orienta AWS IAM Identity Center (SSO) ou `aws login`. | 3 |
| Docker ausente ou parado | Orienta `python check_requirements.py`. | 3 |
| Recursos do módulo já existem | Lista cada item e o comando de remoção. Não apaga nada. | 3 |
| Executor não confirma, ou EOF no `stdin` | Sai sem criar nada. | 5 |
| Deploy falha ou excede o limite | Registra o motivo de `stack_status`, faz o Teardown. | 1 |
| Validador aprova antes da ação | Registra o step como falho ("aprovou antes da ação"), interrompe os próximos, faz o Teardown. | 1 |
| Validador reprova depois da ação | Registra o step como falho com a mensagem do validador, interrompe os próximos, faz o Teardown. | 1 |
| Exceção em um solver | Registra o erro (sem credenciais), faz o Teardown. | 1 |
| Credenciais da Plataforma vencem no meio | Antes do Teardown, executa `start.py --refresh`. Se não conseguir renovar, confere as Sobras com o boto3 do host e orienta o `delete-stack` manual. | 4 |
| Credenciais do host também vencidas | Não consegue conferir. Imprime a lista de recursos esperados e orienta renovar o login e conferir. | 4 |
| Teardown termina em `DELETE_FAILED` duas vezes | Mostra o motivo, lista as Sobras. | 4 |
| Ctrl+C | Teardown, conferência, `down`. | 130 ou 4 |
| `docker compose down` falha | Tenta `stop` e `rm -f`. Se ainda falhar, avisa o projeto `workshop-e2e` para o executor remover. Não muda o código de saída. | |

Toda mensagem do e2e passa por um mascaramento que remove os valores de credenciais do ambiente, no mesmo estilo de `start.mask_credentials`.

## Data Models

Os tipos do e2e (`Resource`, `Ledger`, `StepResult`, `Leftover`) estão descritos na seção do script. O lint usa `Violation`. A resposta de `POST /api/validate` é lida com `passed`, `message` e `hint`, e os campos desconhecidos são ignorados.

Os tipos de recurso que `AwsAccount.exists` sabe verificar precisam cobrir todos os `Type:` dos `stack.yaml` dos Módulos 01 e 02 (`AWS::S3::Bucket`, `AWS::S3::BucketPolicy`, `AWS::Logs::LogGroup`, `AWS::IAM::Role`, `AWS::Lambda::Function`, `AWS::Glue::Database` e `Custom::DadosFicticios`). Políticas e recursos customizados desaparecem junto com o recurso pai e usam o verificador do pai. Um teste lê os templates e falha se surgir um tipo sem tratamento.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

As propriedades cobrem a lógica própria (lint, viés, extração de links, orquestração do e2e com dependências falsas). Não há propriedade para o CI, o workflow, os ADRs, a documentação nem chamadas reais à AWS: para esses itens valem exemplos, verificação textual e a execução manual.

### Property 1: Módulo válido não gera Violação

For any módulo gerado que cumpre as regras de P1 (metadata com arquivos existentes, imagens locais com texto alternativo, links de preços em `https://aws.amazon.com/`, nenhum valor em USD, Destaques permitidos, quiz no formato, explicações coerentes e distribuição dentro do limite), o Lint_de_Conteúdo não deve retornar nenhuma Violação.

**Validates: Requirements 2.1, 2.4**

### Property 2: Todo defeito injetado é detectado pela regra certa

For any módulo válido e qualquer defeito de uma regra de P1 (JSON inválido, arquivo de step ausente, imagem fora de `assets/` ou sem texto alternativo ou inexistente, link de preços fora de `aws.amazon.com`, valor em USD, marcador de Destaque desconhecido, quiz fora do formato), o Lint_de_Conteúdo deve retornar ao menos uma Violação com o identificador da regra e o caminho do arquivo que recebeu o defeito.

**Validates: Requirements 2.1, 2.2, 2.7**

### Property 3: Formato da linha de Violação é reversível

For any Violação com caminho, linha opcional, regra e mensagem, interpretar a linha impressa por `format` deve reproduzir a mesma Violação (caminho, linha, regra e mensagem).

**Validates: Requirements 2.2**

### Property 4: Código de saída do lint reflete as Violações

For any árvore `labs/` gerada, incluindo árvores sem um ou mais módulos alvo, o Lint_de_Conteúdo deve encerrar com código 0 se e somente se a lista de Violações é vazia, e com código diferente de zero em todos os outros casos. Um módulo ausente deve produzir uma Violação que cita o módulo. O teste pytest que usa `lint_all` falha exatamente quando a lista não é vazia.

**Validates: Requirements 2.3, 2.4, 2.5, 3.1, 3.3**

### Property 5: Regra de formato do quiz por tipo

For any questão gerada, o lint deve aceitá-la se e somente se ela é `single` com exatamente 1 alternativa correta, ou `multiple` com 2 ou mais alternativas corretas (e nem todas corretas), e todo id em `correct` existe entre as alternativas. Qualquer outra combinação deve gerar Violação `QUIZ-FORMATO` citando o quiz.

**Validates: Requirements 2.1, 2.7**

### Property 6: Explicação coerente com o gabarito

For any quiz válido e qualquer alternativa, o lint deve registrar Violação `QUIZ-EXPLICACAO` se e somente se a explicação não começa com "Correta." quando a alternativa é correta, ou não começa com "Incorreta." quando é incorreta. A Violação deve citar o Módulo, a questão e a Alternativa.

**Validates: Requirements 5.1, 5.2, 5.3**

### Property 7: Viés do quiz corresponde à contagem direta e ao limite

For any quiz com questões `single` e `multiple`, a fração de cada posição calculada por `quiz_bias` deve ser igual a (nº de questões com alternativa correta nessa posição) / (nº de questões), e o lint deve registrar uma Violação de viés, com módulo, posição e fração, se e somente se alguma fração for maior que 2/5. Em particular, 4 de 10 não é Violação e 5 de 10 é.

**Validates: Requirements 6.1, 6.2**

### Property 8: Reordenar alternativas preserva a nota de cada questão

For any questão válida, qualquer permutação das suas alternativas movendo cada alternativa inteira (texto e explicação) com os ids reatribuídos por posição e `correct` atualizado, e qualquer seleção de alternativas identificadas pelo texto, `grade` deve dar o mesmo resultado antes e depois. A questão reordenada deve continuar aceita por `parse_quiz` e pela regra `QUIZ-EXPLICACAO`, e o multiconjunto de (texto, explicação, é correta) deve ser o mesmo.

**Validates: Requirements 6.4, 6.5**

### Property 9: Extração de links preserva todos os links externos e suas origens

For any conjunto de arquivos de conteúdo com links `https://` e `http://` colocados dentro e fora de blocos de código, a extração deve devolver exatamente os links fora de blocos de código, cada um com todos os arquivos e linhas em que aparece, e nenhum link relativo.

**Validates: Requirements 4.2**

### Property 10: O resultado da conferência de links resulta das respostas

For any mapa de respostas simuladas por URL (sucesso, 4xx, 5xx, erro de rede, redirecionamento), o código de saída da conferência deve ser 0 se e somente se todas as URLs terminam em 2xx, e o relatório deve listar exatamente as URLs que falharam, cada uma com seus arquivos de origem.

**Validates: Requirements 4.3**

### Property 11: Só os valores aceitos identificam um módulo, e o resto sai antes de qualquer efeito

For any texto de argumento, `parse_module` deve retornar `lab-01` ou `lab-02` se e somente se o texto estiver em {`01`, `1`, `lab-01`, `02`, `2`, `lab-02`}. For any argumento fora desse conjunto, ausente ou com mais de um módulo, o Teste_E2E deve terminar com código 2, listar `01` e `02`, e não fazer nenhuma chamada à AWS, ao Docker nem à Plataforma.

**Validates: Requirements 7.2, 7.3, 7.7**

### Property 12: Nenhuma chamada que cria algo acontece antes das pré-condições e da confirmação

For any combinação de resultados das pré-condições (porta ocupada, credenciais inválidas, de longa duração ou expiradas, Docker ausente) e de respostas do executor ao aviso (qualquer texto diferente de `sim`, vazio ou EOF), o Teste_E2E deve terminar com código diferente de zero e não deve registrar nenhuma chamada de subida da Plataforma, de deploy nem de criação de recursos. A confirmação só deve ser aceita para a resposta `sim`, ignorando maiúsculas e espaços nas pontas. O aviso deve ser exibido antes da primeira chamada que cria algo.

**Validates: Requirements 9.1, 9.3, 9.4, 11.3, 11.4**

### Property 13: A Lista de recursos vem do catálogo e não tem custo

For any `cost_notice` com lista de serviços, o texto de `format_resource_plan` deve conter o nome e o link de preços de cada serviço, nenhum valor em USD (pelos mesmos padrões da regra `USD` do lint) e nenhum link fora de `https://aws.amazon.com/`. For any módulo do catálogo, o texto deve ser gerado só a partir do `cost_notice` carregado por `LabCatalog`.

**Validates: Requirements 9.2, 9.5**

### Property 14: Cada step task é validado antes e depois da ação, na ordem do metadata

For any lista de steps do módulo, o Teste_E2E deve exercitar somente os steps `task` não opcionais (o step 15 do Módulo 01 nunca), na ordem do `metadata.json`, e para cada um chamar `validate`, depois o solver e depois `validate` de novo. Um step em que o primeiro `validate` já passa deve ser registrado como falha com a indicação de que o validador aprova sem a ação. Um step em que o `validate` posterior reprova deve ser registrado como falha com a mensagem do validador.

**Validates: Requirements 7.4, 7.5, 8.1, 8.2, 8.3, 8.4**

### Property 15: Erro de propósito é reprovado antes da correção

For any step cuja prática define um erro de propósito e qualquer resposta simulada do validador, o Teste_E2E deve executar o erro, chamar `validate` e exigir reprovação, e só então aplicar a correção e exigir aprovação. Se o validador aprovar o erro, o step deve ser registrado como falho.

**Validates: Requirements 8.5**

### Property 16: Teardown sempre roda uma vez, depois dos steps, e os containers caem por último

For any sequência de resultados de steps e qualquer ponto de falha, exceção ou `KeyboardInterrupt` (no deploy, em um step, em um solver ou na validação), depois que a Plataforma subiu o Teste_E2E deve chamar o Teardown exatamente uma vez, depois de qualquer chamada de step, e chamar `platform_down` exatamente uma vez, depois do Teardown.

**Validates: Requirements 10.1, 10.2, 10.3, 11.6**

### Property 17: O código de saída do e2e resulta de steps, Sobras e interrupção

For any resultado de steps, conjunto de Sobras, indicação de interrupção e sucesso do deploy, `resolve_exit_code` deve retornar 0 se e somente se o deploy foi bem-sucedido, todos os steps passaram, não houve interrupção e o conjunto de Sobras é vazio. Se o conjunto de Sobras não for vazio, o código deve ser 4, independentemente dos demais fatores.

**Validates: Requirements 7.6, 10.5**

### Property 18: Sobras são exatamente o que ainda existe, e o relatório as descreve

For any snapshot de recursos da stack, Ledger e conjunto de recursos que ainda existem na conta, a lista de Sobras deve ser igual à interseção entre (snapshot ∪ Ledger ∪ stack) e os recursos existentes, mais os itens sem verificador. For any lista não vazia de Sobras, o texto de `format_leftovers` deve conter o tipo e o identificador de cada uma e uma instrução de remoção manual. For any lista vazia, o texto deve ser a confirmação de que nenhuma Sobra foi encontrada.

**Validates: Requirements 10.4, 10.5, 10.6**

### Property 19: A execução só apaga o que criou e recusa o que já existia

For any estado inicial da conta com recursos arbitrários (inclusive com os nomes fixos do módulo), se algum nome fixo do módulo existir, o Teste_E2E deve terminar com código 3 sem criar nem apagar nada. Caso contrário, para qualquer execução, todo recurso apagado diretamente pelo script deve estar no Ledger, e o conjunto de recursos que existiam antes da execução deve permanecer intacto.

**Validates: Requirements 10.7**

### Property 20: A saída do e2e nunca contém credenciais

For any valor de credencial presente no ambiente, nas respostas das dependências e nas mensagens de erro de qualquer etapa, a saída completa do Teste_E2E não deve conter esse valor, e deve conter somente a conta, a Region e o profile como dados de identificação.

**Validates: Requirements 11.5**

### Property 21: A Plataforma do e2e sempre usa a porta 5052 e um projeto isolado

For any ambiente do chamador, incluindo `WORKSHOP_PORT` com qualquer valor e `COMPOSE_PROJECT_NAME` já definido, `compose_env` deve retornar `WORKSHOP_PORT=5052` e um nome de projeto Compose diferente do padrão do repositório, com o volume de progresso apontando para o diretório temporário.

**Validates: Requirements 11.2**

## Testing Strategy

**Abordagem dupla.** Testes de propriedade, com `hypothesis` (já está em `requirements-dev.txt`), cobrem as propriedades acima com no mínimo 100 iterações. Testes de exemplo cobrem os casos concretos, a configuração e o conteúdo real. Cada teste de propriedade leva a etiqueta `Feature: validacoes-automaticas-qualidade, Property N: <texto>`.

### Arquivos de teste

Todos os testes de `tests/unit/` e `tests/security/` rodam no job `tests` do CI. Nenhum deles usa credenciais AWS, Docker nem rede.

| Arquivo | Conteúdo |
|---|---|
| `tests/unit/test_lint_content.py` | Propriedades 1 a 8. Exemplos por regra (um caso bom e um ruim para cada regra de P1, Requirement 2.7). **Teste bloqueante:** roda `lint_all` sobre os `labs/` reais e falha com a lista de Violações se não for vazia (Requirements 3.1 a 3.3, 5.5 e 6.3). Teste que lê o AST de `scripts/lint_content.py`, `app/quiz.py` e `app/errors.py` e confere que só importam a biblioteca padrão (Requirements 2.6 e 3.5). Teste que extrai `CALLOUTS` de `app/static/js/markdown.js` e confere que o lint aceita exatamente os mesmos marcadores. Teste de exemplo: o CONTRIBUTING contém "Correta." e "Incorreta." (Requirement 5.4). Teste de conteúdo que compara os quizzes com `origin/release/v0.3.0` (Requirement 6.5), ignorado quando a referência não existe. |
| `tests/unit/test_check_links.py` | Propriedades 9 e 10, com transporte falso. Exemplos de redirecionamento, `HEAD` recusado com `GET` aceito e saneamento das linhas do relatório. |
| `tests/unit/test_e2e_modulo.py` | Propriedades 11 a 21, com dependências falsas (contam chamadas, injetam falhas e `KeyboardInterrupt`, e simulam uma conta com recursos pré-existentes). Teste que lê os dois `stack.yaml` e confere que cada `Type:` tem verificador em `AwsAccount.exists`. Teste de exemplo: dois módulos no `argv` saem com 2. Teste de exemplo: a lista de steps exercitados do Módulo 01 não contém o step 15. **Teste de unidade obrigatório do Ctrl+C** (Requirement 7.9): `KeyboardInterrupt` injetado durante o deploy e durante os steps, com Teardown e conferência de Sobras chamados e código de saída 130. |
| `tests/security/test_ci_content_lint.py` | Lê `ci.yml` como texto. Confere que o conjunto de jobs não mudou (sem `content-lint`), que `tests` continua executando `tests/unit` e que nenhum job chama `e2e_modulo` (Requirements 3.4 e 7.8). |
| `tests/security/test_workflow_links.py` | Lê `links.yml`. Confere os gatilhos `schedule` e `workflow_dispatch` e a ausência de `pull_request`, `pull_request_target` e `push`; `permissions: contents: read`; ausência de `secrets.`, `AWS_` e `configure-aws-credentials`; `persist-credentials: false`; e que o workflow não aparece no `ci.yml` (Requirements 4.1, 4.4 e 4.5). A checagem de SHA de 40 caracteres em todo `uses:` já existe em `test_repository_policy.py`. |

### Geradores

- **Módulos para o lint:** um construtor em `tmp_path` cria os três módulos com a forma real (Módulo 00 sem infraestrutura, 01 e 02 com `cloudformation/` e `cost_notice`). O gerador varia o número de steps, de questões, de imagens e de Destaques, e o de defeitos escolhe uma regra e um arquivo.
- **Quizzes:** questões `single` (4 alternativas, 1 correta) e `multiple` (5 ou mais alternativas, 2 ou mais corretas, sem todas corretas), com explicações que começam com "Correta." ou "Incorreta." conforme o gabarito.
- **Links:** arquivos Markdown com links dentro e fora de blocos de código, e respostas simuladas por URL.
- **Contas falsas:** conjuntos de recursos pré-existentes, com e sem os nomes fixos do módulo, e falhas injetadas em cada chamada do orquestrador.

### Limites do que se testa

- Propriedades 11 a 21 testam o orquestrador com dependências falsas. A execução na conta AWS não é testada em CI: é o próprio uso do script, feito pelo mantenedor com autorização e custo informado, uma vez para `01` e uma vez para `02`, com o resultado anexado ao PR. O Ctrl+C é coberto pelo teste de unidade obrigatório (Requirement 7.9). A conferência com Ctrl+C real durante o deploy e durante os steps é opcional (Requirement 7.10) e, se feita, é citada no PR.
- O bloqueio do merge pelo job `tests` quando o lint falha (Requirement 3.3) é comportamento do GitHub Actions. Verifica-se uma vez no PR, com um defeito de propósito num commit descartável.
- O workflow de links só poderá ser executado (por `workflow_dispatch` e por agendamento) depois de chegar à `main`, porque esses gatilhos só valem na branch padrão. Por isso ele é verificado uma vez por `workflow_dispatch` depois do merge, e o corpo do PR registra isso (Requirement 12.8). Os testes só conferem a configuração e a lógica de extração e de relatório.
- A suíte completa (`env -u WORKSHOP_PORT python -m pytest tests -q` e `node --test "tests/js/*.test.mjs"`) precisa continuar passando depois da correção dos quizzes (Requirement 6.7).

## Fora do escopo

- Teste de interface com Playwright (issue #21) e os demais itens da issue #24.
- Execução do Teste e2e no CI.
- Step 15 do Módulo 01 (replicação entre Regions), excluído do e2e e registrado no ADR-0014.
- Viés pelo tamanho da alternativa (a correta é a mais longa em 17 das 24 questões `single`): fica para uma issue de acompanhamento com regra de lint própria.
