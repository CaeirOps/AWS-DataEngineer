# Notas de passagem: diagnóstico da prática JDBC (issue #20)

Este arquivo registra as decisões e a evidência desta frente para quem continuar o trabalho sem acesso ao chat anterior. Não contém credenciais, IDs de conta, ARNs nem nomes de profile.

## Decisões

1. O ADR-0012 está na `release/v0.3.0` e foi substituído pelo ADR-0013 (`docs/adr/0013-pratica-jdbc-volta-ao-modulo-02.md`), escrito depois do diagnóstico. Desfecho 1: a prática funciona.
2. O PR tem como destino a `release/v0.3.0`, não a `main`. Toda comparação de conteúdo na spec é com a `release/v0.3.0`.
3. A Region é só us-east-1, sem replicação. A tarefa de conferir uma segunda Region foi removida.
4. Limites da autorização da segunda tentativa: vida máxima de 2 horas, exclusão da stack iniciada aos 40 minutos quando só faltar a limpeza, só us-east-1, teto sem valor registrado. O mantenedor autorizou fazer tudo o que for recomendado, sem preocupação com custo. O custo ficou abaixo do teto autorizado. A autorização da primeira tentativa (1 hora e teto menor) está superada. Uma nova tentativa exige nova autorização.
5. Ferramentas: usar o Python do repositório principal (`.venv/bin/python` do clone principal) e `WORKSHOP_PORT=5051` se for preciso subir o workshop.
6. As credenciais devem vir de um profile ou de credenciais temporárias válidas. Variáveis `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` e `AWS_SESSION_TOKEN` antigas no ambiente têm prioridade sobre o profile e causaram `InvalidClientTokenId`. Limpe-as com `unset` antes de usar o profile.
7. Regras para a nova tentativa (aprendidas na primeira):
   - Esperar com chamadas curtas, de até 60 segundos, conferindo o relógio a cada uma. Loops de `sleep` longos estouram o timeout da ferramenta.
   - Iniciar a exclusão da stack com 40 minutos de vida, não com 45. A exclusão do template de diagnóstico levou cerca de 20 minutos por causa das ENIs da função Lambda em VPC. A do step-13 levou cerca de 29 minutos (cerca de 19 para a função de carga em VPC) e ainda ficou parada nas ENIs do Glue até alguém apagá-las (veja a seção do step-13 em `evidencia-diagnostico.md`).
   - Enviar o JAR do driver ao bucket logo no início, para a rodada 3 não depender de atualização no meio do tempo.
   - Rodar cada rodada logo depois do `CREATE_COMPLETE` (a criação leva cerca de 11 minutos).

## Evidência da primeira tentativa (UTC, 22 e 23 de novembro de 2026)

- Stack `diagnostico-jdbc` criada às 23:17:29, na us-east-1. `Db` pronto às 23:24:20. Stack `CREATE_COMPLETE` às 23:28:35.
- Saída `AuthMethod` da stack, vinda da função de carga: `scram-sha-256`. O servidor PostgreSQL 16.13 pediu SCRAM na reconexão feita de dentro da VPC. Isso mostra que a autenticação com scram-sha-256 funciona fora do Glue. Não diz nada sobre o crawler.
- O agente perdeu cerca de 45 minutos sem checar a stack, por causa de esperas por `sleep` que estouraram o timeout da ferramenta. A exclusão foi iniciada às 00:13:04 e a stack sumiu às 00:34:46. Vida total de cerca de 77 minutos, contra o limite de 60. O custo ficou abaixo do teto autorizado.
- Nenhuma rodada (0 a 3) foi executada. Não há dado de crawler (`State`, `LastCrawl.ErrorMessage`), de rede (Reachability Analyzer, Flow Logs), de `md5` contra `scram-sha-256` no Glue nem de driver próprio. A causa da falha continua sem confirmação.
- Checagem rápida depois da exclusão: sem instância RDS, sem snapshots, sem VPC com a tag e sem ENI de Lambda. A busca por tag listou 1 flow log e 2 VPC endpoints, mas `describe-vpc-endpoints` e `describe-flow-logs` não os encontram (provável atraso do índice de tags). Isso não é a conferência da tarefa 4.2, que ainda precisa ser feita lendo todas as páginas.
- O JAR do driver PostgreSQL 42.7.4 foi baixado fora do repositório e conferido contra o SHA-1 do Maven Central. Ele não foi enviado ao bucket.

## Sobre o template de diagnóstico (removido do PR, recuperável pelo commit `42f161f`)

- Passou no cfn-lint 1.60.1 e no cfn-guard 3.3.0 com as regras de `.github/cfn-guard/`.
- Está em caminho separado do módulo. O catálogo (`app/lab_catalog.py`) e o `cloudformation_service.py` não o leem.
- `PostgresVersion` tem padrão `16.13`, confirmado em `describe-db-engine-versions`.
- Criar a stack com `--tags Project=aws-data-engineer-workshop Diagnostico=jdbc-crawler`, porque a conexão e o database do Glue não aceitam tag no CloudFormation.
- A função de carga usa um cliente PostgreSQL mínimo em Python, com verificação de TLS desligada. A criação funcionou na primeira tentativa. Se falhar, usar `--disable-rollback` para preservar a evidência.
- A rodada 2 (md5 contra scram-sha-256) pode ser uma atualização da stack com o parâmetro `PasswordEncryption`, sem recriar o RDS.

## Segunda tentativa (1 de dezembro de 2026, us-east-1)

Cronologia resumida (detalhes e horários em `evidencia-diagnostico.md`):
1. Stacks `diagnostico-jdbc` e `diagnostico-jdbc-b` falharam na criação do `CrawlerProprio` por falta de permissão de S3 (rodada 3) e foram excluídas. A stack `diagnostico-jdbc-c` criou, rodou as rodadas 0 a 3 e foi excluída.
2. Resultado: driver padrão cataloga com `scram-sha-256` e com `md5`, rede provada, driver próprio funciona com permissões extras.
3. Teste do step-13 pela trilha CLI: stack em cerca de 12 a 14 minutos (duas execuções), crawler em cerca de 5. O validador falhou antes e passou depois. Os dois erros provocados deram as mensagens que o passo documenta.

Decisões:
- Desfecho 1, ADR-0013 aceito, ADR-0012 substituído.
- Stack opcional separada (`jdbc-opcional.yaml`), só driver padrão, Aviso de custo sem USD.
- Template de diagnóstico removido do PR (decisão padrão da tarefa 5.4), recuperável pelo commit `42f161f`.

Não confirmado: a causa do defeito original (Aurora PostgreSQL Serverless v2, role sem `glue:GetConnection` e permissões do driver próprio são hipóteses). Não verificado: botão `Test connection` do console, rótulos do `console.md`, Aurora.

O que mudou no repositório: ADR-0013, ADR-0012 e índice, README, remoção do template de diagnóstico, esta spec.

Teste do step-13 e da exclusão: veja a seção "Teste do step-13 na conta" em `evidencia-diagnostico.md`. A exclusão levou cerca de 29 minutos e parou nas ENIs do Glue (4, uma por execução do crawler). A primeira versão da função de limpeza (espera de 2 minutos) não bastou na segunda execução, porque as ENIs ainda estavam em uso (veja a seção da segunda execução na evidência). A versão atual espera até cerca de 13 minutos e foi exercitada na terceira execução: a exclusão terminou sozinha em cerca de 22 a 23 minutos, sem ação manual (seção da terceira execução na evidência).

Conferência de sobras na `us-east-1` depois da terceira exclusão: zero sobras nos escopos listados na evidência (CloudFormation, RDS, Secrets Manager, rede, Glue, Lambda, S3, logs, IAM, SSM, CloudWatch). Só a `us-east-1` foi conferida (Rule da stack e autorização cobrem só ela). A API de tags ainda listava 14 itens atrasados, que retornaram `NotFound` na consulta direta.

Custo: estimativa de poucos dólares, abaixo do teto autorizado. O valor exato não foi medido (Cost Explorer não consultado).

Fato fora desta frente: as stacks `workshop-lab-02` e `workshop-lab-03`, de outra sessão, foram excluídas às 19:16 e 19:18 pela mesma role. Não foram criadas nem excluídas por esta frente.

O que falta: a tarefa 7 (push, PR #28, checks e aprovação).

## Estado das tarefas

- Concluídas: 1, 2 (2.1 a 2.3), 3, 4 (4.1 a 4.3), 5 (5.1 a 5.7) e 6 (checkpoint local).
- Pendentes: 7.

## Tarefa 3 (testes de preservação)

- Arquivo: `tests/unit/test_preservation_lab02.py`. Cobre progresso salvo e recuperado, correção do quiz do `step-14`, conteúdo idêntico ao da `release/v0.3.0` para `step-01` a `step-11`, `step-15` e `step-16`, e `stack.yaml` sem banco nem recurso cobrado por hora (nem `AWS::Glue::Connection`).
- O teste de conteúdo falha ao alterar um passo preservado (conferido com uma mudança temporária, depois desfeita). Ele precisa da referência `origin/release/v0.3.0`: sem ela, é pulado. O job de pytest do CI faz checkout raso, então lá ele é pulado. Para exigi-lo no CI seria preciso `fetch-depth: 0` em `.github/workflows/ci.yml`, arquivo sensível que não foi alterado. Decisão do mantenedor.
- Verificado localmente: pytest (779 passed, 11 skipped por falta de Docker), `node --test` (78 passed), cfn-lint nos dois templates, DCO dos commits da branch. cfn-guard 3.1.2 local passou nas regras `iam.guard` e `s3.guard` (o CI usa outra versão). gitleaks 8.21.2 local, sem achados. Não verificado neste ambiente: os testes com Docker.
- O teste de conteúdo dos passos depende de `origin/release/v0.3.0` e é pulado no CI raso. O ajuste `fetch-depth: 0` está pronto em outra branch/PR (`ci/fetch-depth-preservacao`). Quando a release for fechada, a referência deixa de refletir a base e o teste precisa de outra âncora.
- Para recriar o ambiente: `python3 -m venv .venv`, depois `pip install -r requirements-dev.txt flask boto3 gunicorn cfn-lint` (o `requirements.txt` com hashes pede Python 3.15).
