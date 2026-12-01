# Contribuindo

Obrigado pelo interesse em contribuir com o **AWS Data Engineer Workshop (DEA-C01)**. Este guia descreve o processo esperado.

Para reportar uma vulnerabilidade, **não abra issue pública**. Siga o [SECURITY.md](SECURITY.md).

## Fluxo de contribuição

1. Faça um *fork* do repositório.
2. Crie uma *branch* descritiva a partir da release ativa, por exemplo `lab/04-athena` ou `fix/validator-timeout`.
3. Faça suas alterações e rode os testes localmente.
4. Assine os commits (veja [DCO](#dco)).
5. Abra um *Pull Request* para a release ativa, explicando o que mudou e por quê.

## Fluxo de trabalho (gitflow)
O fluxo completo está na seção [Fluxo de trabalho (gitflow)](README.md#fluxo-de-trabalho-gitflow) do README. As regras práticas:
- **Branch base correta:** crie a branch de trabalho (`feat/`, `fix/`, `docs/`, `chore/`, `lab/NN-`) a partir da release ativa, a branch `release/*` aberta mais recente (`git ls-remote --heads origin 'release/*'`), e abra o PR para ela. A `main` só recebe PRs de `release/vX.Y.Z` e `hotfix/vX.Y.Z`.
- **Sem release aberta:** abra uma issue antes. O mantenedor cria a release.
- **Rebase em vez de merge:** para atualizar a sua branch quando a release andar, use `git rebase origin/release/vX.Y.Z` e `git push --force-with-lease`. Não faça merge da release na sua branch.
- **Um assunto por PR:** PRs pequenos e focados são revisados mais rápido.
- **Commits:** Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`, `ci:`, `test:`, `refactor:`), sempre com `git commit -s`.
- **Merge:** o único método usado é *rebase and merge*, que preserva o `Signed-off-by` de cada commit.

## Preparando o ambiente

Pré-requisitos: Python 3.9+, Docker 20+ com Docker Compose v2 e, para os testes de JavaScript, Node.js.

```
git clone <seu-fork>
cd AWS-DataEngineer
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
```

Para subir a plataforma localmente, use `python check_requirements.py` e depois `python start.py`.

## Rodando os testes

Testes Python:

```
python -m pytest tests/unit -q
```

Os testes em `tests/integration` precisam de Docker e, em alguns casos, de credenciais AWS válidas no host. Eles são ignorados quando as variáveis de ambiente necessárias não estão definidas. Leia o cabeçalho de cada arquivo antes de rodá-los.

Testes JavaScript (usam o test runner nativo do Node.js, sem dependências extras):

```
node --test "tests/js/*.test.mjs"
```

## DCO

Todo commit precisa da assinatura do **DCO** ([Developer Certificate of Origin](https://developercertificate.org/)). Com ela, você declara que tem o direito de enviar a contribuição sob as licenças do projeto. Use:

```
git commit -s -m "Descreva a mudança"
```

O comando adiciona ao commit uma linha como:

```
Signed-off-by: Seu Nome <seu@email.com>
```

Se esqueceu de assinar, corrija o último commit com `git commit --amend -s --no-edit`. Para vários commits, use `git rebase --signoff <base>`. O CI verifica a assinatura de todos os commits do Pull Request.

Ao contribuir, você concorda que o código enviado fica sob a Apache 2.0 e o conteúdo didático sob a CC BY-SA 4.0. Veja `LICENSE` e `LICENSE-CONTENT`.

## CI obrigatório

O CI roda em todo Pull Request e precisa passar antes do merge. Ele executa, entre outras verificações, os testes Python e JS, a checagem de DCO, a varredura de segredos, o `pip-audit`, o `hadolint`, o `cfn-lint` e o `cfn-guard`. Corrija as falhas no seu Pull Request. Não é aceito desativar ou contornar uma verificação para fazê-la passar.

## Revisão do mantenedor para arquivos sensíveis

Mudanças nos arquivos abaixo exigem revisão e aprovação do mantenedor, e a descrição do Pull Request deve explicar o que muda e o impacto na segurança:

- infraestrutura: `Dockerfile`, `docker-compose.yml`, `start.py`, `check_requirements.py`, `host_credentials.py`;
- gateway e allowlist de rede: `gateway/`;
- código que lida com sessão, credenciais e cabeçalhos HTTP em `app/`;
- dependências: `requirements.in`, `requirements.txt`, `requirements-dev.txt`;
- CI e automações: `.github/`;
- testes de segurança: `tests/security/`;
- licenças e avisos: `LICENSE`, `LICENSE-CONTENT` e `NOTICE`;
- instruções para agentes de IA e plano do projeto: `AGENTS.md` e `.kiro/` (eles orientam o agente de quem abre o repositório, por isso uma mudança maliciosa ali funcionaria como injeção de instruções);
- registros de decisão: `docs/adr/`.

## Decisões do projeto (ADR)

As decisões de arquitetura e de produto ficam em [`docs/adr/`](docs/adr/README.md), uma por arquivo, com contexto, alternativas rejeitadas e consequências. Antes de propor uma mudança grande, confira se o tema já foi decidido. Para mudar uma decisão, proponha um ADR novo que substitua o anterior, no mesmo Pull Request da mudança ou antes dele.

## Usando agentes de IA

Você pode usar agentes de IA para contribuir. O repositório traz instruções para eles no [`AGENTS.md`](AGENTS.md), na raiz, que o Kiro carrega automaticamente e que a maioria dos assistentes de IA lê. As regras são as mesmas para pessoas e agentes:

- você é responsável pelo que envia: revise o código, o conteúdo e os comandos gerados antes do commit;
- o DCO continua valendo: ao assinar, você declara que tem o direito de enviar a contribuição;
- não peça ao agente para criar recursos na AWS sem saber o custo e sem conferir a limpeza;
- não versione hooks (`.kiro/hooks/`) nem configurações de MCP (`.kiro/settings/`). Eles executam comandos na máquina de quem abre o projeto, e os testes de política recusam esses caminhos;
- preferências do seu ambiente (profile, porta, caminhos) ficam em um steering local, `.kiro/steering/local-<nome>.md`, que o `.gitignore` exclui do repositório. O steering global (`~/.kiro/steering/`) vale para todos os seus projetos, então evite colocar nele notas de um projeto só.

## Regenerando o `requirements.txt`

O `requirements.txt` tem hashes de todas as dependências, inclusive as transitivas, e é instalado com `pip install --require-hashes`. Não o edite à mão. Para adicionar, remover ou atualizar uma dependência:

1. Edite `requirements.in`.
2. Rode `scripts/compile-requirements.sh`, que executa `pip-compile --generate-hashes` dentro da imagem `python:3.15-slim` fixada por digest, para que o resultado seja reproduzível.
3. Faça o commit de `requirements.in` e `requirements.txt` juntos e explique a mudança no Pull Request.

## Diretrizes de conteúdo

- **Idioma:** documentação em português, preservando os termos técnicos em inglês (por exemplo *crawler*, *bucket*, *job*, *partition*).
- **Dados fictícios:** use apenas dados fictícios. Não inclua dados pessoais ou de empresas reais.
- **Sem credenciais:** nunca inclua credenciais, tokens, chaves de acesso, IDs de conta reais ou outras informações sensíveis, nem em exemplos, logs e capturas de tela.
- **Trilhas Console e CLI:** cada tarefa de lab deve ter as duas trilhas, a do **Console**, com o passo a passo pelas telas do serviço, e a do **CLI**, com os comandos do AWS CLI.
- **Teardown:** todo lab deve incluir a remoção completa dos recursos criados, para evitar custos.
- **Custo:** prefira recursos AWS de baixo custo, declare o `cost_notice` com as páginas oficiais de preços e não informe valores em USD (veja [Aviso de custo e prática opcional](#aviso-de-custo-e-prática-opcional)).
- **Cenário:** use a AnyCompany, empresa fictícia de varejo, em todos os módulos.

## Como escrever um módulo

Cada módulo cobre um conjunto de skills do exame e mistura teoria e prática. Antes de escrever, abra uma issue com a proposta: objetivos, skills da Matriz de cobertura, sequência de steps, práticas e recursos AWS. O conteúdo só começa depois da aprovação do mantenedor.

### Estrutura

```
labs/lab-NN/
├── metadata.json
├── steps/
│   ├── step-01/content.md      # info: objetivos e skills
│   ├── step-02/content.md      # info: conceito
│   ├── step-03/                # task: scenario.md, console.md, cli.md, hint-console.md, hint-cli.md
│   ├── step-04/quiz.json       # quiz: Verificação de conhecimento
│   └── step-05/content.md      # completion: resumo e links oficiais
├── cloudformation/stack.yaml   # só em módulo com infraestrutura
└── assets/*.svg | *.png        # diagramas usados no conteúdo
app/validators/labNN.py         # validadores das tasks (validate_step)
```

Sequência recomendada: objetivos, conceitos (`info`) intercalados com práticas (`task`), Verificação de conhecimento (`quiz`), resumo (`completion`). Módulo com infraestrutura tem também os steps `deploy` e `teardown`.

### `metadata.json`

O catálogo valida o arquivo quando o workshop sobe e recusa o módulo inteiro se alguma regra falhar:

- `skills`: ids `N.N.N` que existem em `docs/exam-coverage.json`. Os `skills` de cada step precisam estar contidos nos do módulo.
- `has_infrastructure`: `true` exige `cloudformation/stack.yaml` e steps `deploy` e `teardown`. `false` proíbe os três, e as rotas de stack respondem `NO_INFRASTRUCTURE`.
- `cost_notice`: obrigatório com infraestrutura. Exemplo: `{"services": [{"name": "Amazon Athena", "pricing_url": "https://aws.amazon.com/athena/pricing/"}]}`. Cada `pricing_url` precisa começar com `https://aws.amazon.com/`.
- Steps `task`: `paths` (`console` e/ou `cli`). Trilha ausente exige o motivo em `unavailable_paths`.
- Prática opcional: `"optional": true` com `cost_note` explicando o serviço cobrado. Só vale em steps `task`.
- Steps `quiz`: `pass_score` maior que 0 e até 1 (padrão 0,7).

Ao atualizar a Matriz, rode `python scripts/coverage_report.py lab-NN` para conferir as skills do módulo.

### Destaques e imagens

Use citações com marcador na primeira linha:

```
> [!EXAM] Na prova, partition pruning aparece como forma de reduzir custo no Athena.
> [!COST] O Athena cobra por volume de dados escaneado.
> [!TIP] Prefira Parquet com compressão Snappy.
> [!WARNING] Este recurso continua cobrando até ser removido.
```

Imagens só aparecem se forem locais: `![Fluxo do pipeline](assets/pipeline.svg)`. O arquivo fica em `assets/`, a extensão é `.svg` ou `.png` e o texto alternativo é obrigatório. Imagens externas, `data:` e caminhos com `..` aparecem só como texto. Não use script nem referências externas dentro de SVG.

### Verificação de conhecimento (`quiz.json`)

```json
{
  "questions": [
    {
      "id": "q1",
      "type": "single",
      "domain": "D3",
      "skills": ["3.1.7"],
      "prompt": "A AnyCompany consulta os pedidos de um único dia ...",
      "options": [
        {"id": "a", "text": "...", "explanation": "Por que está certa ou errada."},
        {"id": "b", "text": "...", "explanation": "..."},
        {"id": "c", "text": "...", "explanation": "..."},
        {"id": "d", "text": "...", "explanation": "..."}
      ],
      "correct": ["b"]
    }
  ]
}
```

- `single`: exatamente 4 alternativas e 1 correta.
- `multiple`: 5 ou mais alternativas e 2 ou mais corretas. O enunciado diz quantas marcar.
- Toda alternativa tem `explanation`, inclusive as erradas.
- Cada `explanation` começa com `Correta.` quando a alternativa está em `correct` e com `Incorreta.` quando não está. Em seguida, explique o motivo. Exemplo: `"Correta. O particionamento por data reduz a quantidade de dados lidos."`.
- Não cite a posição de outra alternativa na explicação ("a anterior", "acima", "alternativa B"), porque a ordem das alternativas pode mudar.
- Distribua as respostas corretas entre as posições. Em cada posição (1, 2, 3 e assim por diante), no máximo 40% das questões do módulo podem ter ali uma alternativa correta. Nas questões `multiple`, conta cada posição que contém uma alternativa correta.
- O lint de conteúdo confere essas regras. A regra `QUIZ-EXPLICACAO` registra uma Violação, com o Módulo, a questão e a Alternativa, quando a marca da explicação não bate com `correct`. A regra `QUIZ-VIES` registra a Violação quando uma posição passa de 40%.
- Os ids de questão são únicos no módulo, porque o Simulado usa `lab-NN/qid`.
- `domain` e `skills` alimentam o Simulado e a Matriz de cobertura.

Escreva cenários no estilo do exame, com um problema da AnyCompany e alternativas plausíveis. Não copie questões de simulados de terceiros.

### Aviso de custo e prática opcional

Não informe valores em USD. A plataforma mostra os serviços do `cost_notice` com os links oficiais de preços. Use a prática padrão de menor custo que cumpra o objetivo. Serviços caros, como Amazon MWAA, Amazon MSK, Amazon OpenSearch Service, AWS CloudTrail Lake, Amazon QuickSight e Amazon SageMaker Unified Studio, ficam em práticas opcionais. Liste em `residual_resources` o que o teardown não remove.

### Testes

Todo módulo precisa passar na suíte (`env -u WORKSHOP_PORT .venv/bin/python -m pytest tests -q`). Os validadores usam o decorator `_safe_validate` de `app/validators/base.py` e têm testes de unidade com sessão boto3 simulada, sem chamar a AWS.

### Lint de conteúdo antes de abrir o PR

Antes de abrir o Pull Request de um módulo, rode `.venv/bin/python scripts/lint_content.py`. O script confere o conteúdo dos módulos (inclusive as regras `QUIZ-EXPLICACAO` e `QUIZ-VIES`) e lista cada Violação com o Módulo e o arquivo. Corrija todas, porque o PR não passa com Violação aberta. O mesmo lint roda como teste de unidade em `tests/unit`, então ele também roda no job `tests` do CI, sem credenciais AWS e sem rede.

### Links externos

O workflow `.github/workflows/links.yml` confere os links externos do conteúdo toda semana (`scripts/check_links.py`, ADR-0014). Ele não roda em Pull Request e não bloqueia o merge. Quando ele apontar um link quebrado, abra uma issue ou um PR com a correção. Rode `.venv/bin/python scripts/check_links.py` localmente para conferir antes, se quiser.

### Validação de ponta a ponta (e2e) de um módulo

O ADR-0011 pede que cada prática seja executada pela trilha CLI com falha antes e acerto depois. O item 2 da issue #24 é a origem dessa validação antes e depois de cada prática. O e2e automatiza essa conferência para um módulo:

```
.venv/bin/python scripts/e2e_modulo.py 01
.venv/bin/python scripts/e2e_modulo.py 02
```

- Use o Python principal do projeto (o `.venv/bin/python`). O script sobe a Plataforma pelo `docker compose` na porta 5052, em um projeto isolado, para não colidir com a porta do uso normal.
- O e2e cria recursos reais na conta do profile ativo, então pode gerar cobrança. Antes de criar qualquer coisa, ele lista a Region, os serviços, a stack e os recursos que serão criados, sem custo nem links de preços, e pede a sua confirmação com `sim`. Sem a confirmação, nada é criado.
- Credencie-se com credenciais temporárias: AWS IAM Identity Center (SSO), com `aws sso login --profile <profile>`, ou `aws login`. Não use chaves de acesso de longa duração.
- Sem Docker (por exemplo, no Kiro Web), use `--sem-docker`: `.venv/bin/python scripts/e2e_modulo.py 01 --sem-docker`. O script sobe a aplicação como processo local, só em `127.0.0.1:5052`, e chama a mesma API. O modo Docker continua sendo o padrão.
- Com `--sem-docker`, só valem credenciais temporárias: um profile SSO ou `aws login`, ou chaves com `AWS_SESSION_TOKEN` e `AWS_CREDENTIAL_EXPIRATION` (a expiração real, em ISO 8601). Chaves de longa duração e credenciais expiradas são recusadas (ADR-0002). Com chaves no ambiente, o host (deploy, solvers e Teardown) usa essas mesmas chaves e ignora `AWS_PROFILE`. Nesse caminho a sessão não é renovada (as variáveis não mudam): a execução, inclusive o Teardown, precisa caber na validade das chaves, e o script avisa na saída. Para execuções longas, use um profile SSO ou `aws login`, sem chaves no ambiente.
- Se o script for morto por `SIGTERM` ou `SIGKILL`, o processo filho pode ficar vivo na porta 5052 com credenciais no ambiente. Localize o dono da porta com `ss -ltnp | grep ':5052'`, confira que é o `python` do e2e e encerre só esse PID com `kill <PID>` (ou `fuser -k 5052/tcp` depois da conferência) antes de rodar de novo. Não use `pkill -f`, que casa com processos alheios. O ramo Windows e o launcher real em `127.0.0.1` não têm teste automatizado.
- O modo `--sem-docker` não exercita o container, o gateway nem a allowlist de rede. Esses pontos são testados no CI (ADR-0015) e o modo não os substitui.
- A execução termina com o Teardown e a conferência de Sobras. Se sobrar algum recurso, o relatório mostra o tipo, o identificador e o comando de remoção manual.
- O e2e é manual e fica fora do CI. Nenhum job do `ci.yml` chama `e2e_modulo`.
- O solver do e2e precisa mudar junto com o `scenario.md` da prática. Se você alterar o cenário de uma prática, atualize o solver correspondente em `scripts/e2e_modulo.py` no mesmo PR, senão o e2e deixa de refletir o que o aluno faz.

## Código de conduta

Seja respeitoso e construtivo nas issues e nos Pull Requests. Críticas devem ser sobre o código e o conteúdo, não sobre as pessoas.
