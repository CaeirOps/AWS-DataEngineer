# ADR-0015: Guardrails de contribuição e desenvolvimento no Kiro Web

- **Status:** Aceito
- **Data:** 2026-11-22

## Contexto
O workshop é usado localmente: cada pessoa faz o `git clone` e roda a plataforma na própria máquina (ADR-0001). O desenvolvimento, porém, é feito com assistentes de IA, e o mantenedor não escreve código. Contribuidores também podem usar IA, de qualquer fornecedor, ou escrever à mão. O padrão do projeto precisa se manter nos dois casos, e o desenvolvimento precisa continuar sem depender do computador do mantenedor.

## Decisão
**Guardrails em camadas, com uma fonte única para cada coisa:**
1. Regras para pessoas e IAs: `CONTRIBUTING.md`, ADRs e README.
2. Instruções para assistentes de IA: `AGENTS.md` na raiz, que o Kiro carrega automaticamente e que a maioria dos assistentes lê. Não há cópia em `.kiro/steering/`.
3. Aplicação automática, que é o que garante o padrão: testes (unitários, integração, segurança e Docker), lint de conteúdo dos módulos, `cfn-lint`, `cfn-guard`, DCO, gitleaks, CodeQL e testes de política, todos no CI. CODEOWNERS exige a revisão do mantenedor em arquivos sensíveis, inclusive `AGENTS.md` e `.kiro/`.
4. Fora do repositório: configuração pessoal de cada pessoa (`.kiro/steering/local-*.md`, ignorado) e procedimentos exclusivos do mantenedor.

**Desenvolvimento no Kiro Web:**
- O agente roda num sandbox na nuvem, conectado ao GitHub, e nunca faz merge nem contorna as proteções do repositório. Só o mantenedor atribui tarefas ao agente: texto de issues e PRs de terceiros é entrada não confiável.
- O acesso à AWS é por uma role (`infra/desenvolvimento/role-agente-kiro-web.yaml`) numa **conta dedicada ao desenvolvimento**. O Kiro Web entrega credenciais curtas, renovadas durante a tarefa, e o CloudTrail registra o usuário do Kiro como identidade de origem.
- A role tem `PowerUserAccess` e gerencia só roles e políticas `workshop-*`, sem anexar políticas de administrador. Como os módulos criam roles, uma role criada pelo agente poderia ter mais permissões que ele. O limite real é a SCP (`infra/desenvolvimento/scp-conta-de-desenvolvimento.yaml`), que vale para todos os principais da conta: limita as Regions, proíbe credenciais de longa duração e protege a role do agente, o CloudTrail e o budget. Um budget avisa por e-mail quando o custo passa do esperado.
- O acesso à internet do sandbox usa o nível "Common dependencies", e não a internet aberta.
- Os testes com Docker passam a rodar no CI, com credenciais fictícias, porque não confirmamos o suporte a Docker no sandbox.

## Alternativas rejeitadas
- Manter o steering pessoal no repositório: exporia profile, procedimentos de mantenedor e lacunas de segurança.
- `.kiro/steering/projeto.md` além do `AGENTS.md`: duas cópias divergem, e outros assistentes não leem a pasta do Kiro.
- Role com `AdministratorAccess` ou na conta já usada nos testes: o agente teria acesso a tudo o que existe nela.
- Role com permissions boundary obrigatório nas roles criadas: exigiria mudar todos os templates dos módulos, e quem usa o laboratório não tem o boundary.

## Consequências
- O mantenedor cria a conta de desenvolvimento, aplica a SCP na conta de gerenciamento e implanta a role, com os comandos de `infra/desenvolvimento/README.md`.
- A trilha Console continua sem teste automatizado (issue #22), porque exige um login humano no browser.
- O teste de ponta a ponta na conta (issue #24) precisa aceitar credenciais do ambiente, além do profile, sem aceitar chaves de longa duração.
