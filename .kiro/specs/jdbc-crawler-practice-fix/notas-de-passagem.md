# Notas de passagem: diagnóstico da prática JDBC (issue #20)

Este arquivo registra as decisões e a evidência desta frente para quem continuar o trabalho sem acesso ao chat anterior. Não contém credenciais, IDs de conta, ARNs nem nomes de profile.

## Decisões

1. O ADR-0012 já está na `release/v0.3.0`. O ADR novo desta frente é o ADR-0013, a ser escrito na tarefa 5.3 depois do diagnóstico. Ainda não existe texto de ADR, porque o desfecho não foi decidido.
2. O PR tem como destino a `release/v0.3.0`, não a `main`. Toda comparação de conteúdo na spec é com a `release/v0.3.0`.
3. A Region é só us-east-1, sem replicação. A tarefa de conferir uma segunda Region foi removida.
4. Limites da autorização do mantenedor para o diagnóstico: teto de US$ 50, vida máxima de 1 hora para os recursos (contada da criação da stack), só us-east-1. Se um limite for atingido, parar, limpar tudo e avisar. A autorização vale para a primeira tentativa. Uma nova tentativa exige nova autorização, com teto e prazo novos.
5. Ferramentas: usar o Python do repositório principal (`.venv/bin/python` do clone principal) e `WORKSHOP_PORT=5051` se for preciso subir o workshop.
6. As credenciais devem vir de um profile ou de credenciais temporárias válidas. Variáveis `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` e `AWS_SESSION_TOKEN` antigas no ambiente têm prioridade sobre o profile e causaram `InvalidClientTokenId`. Limpe-as com `unset` antes de usar o profile.
7. Regras para a nova tentativa (aprendidas na primeira):
   - Esperar com chamadas curtas, de até 60 segundos, conferindo o relógio a cada uma. Loops de `sleep` longos estouram o timeout da ferramenta.
   - Iniciar a exclusão da stack com 40 minutos de vida, não com 45. A exclusão leva cerca de 20 minutos porque as ENIs da função Lambda em VPC demoram a liberar.
   - Enviar o JAR do driver ao bucket logo no início, para a rodada 3 não depender de atualização no meio do tempo.
   - Rodar cada rodada logo depois do `CREATE_COMPLETE` (a criação leva cerca de 11 minutos).

## Evidência da primeira tentativa (UTC, 22 e 23 de novembro de 2026)

- Stack `diagnostico-jdbc` criada às 23:17:29, na us-east-1. `Db` pronto às 23:24:20. Stack `CREATE_COMPLETE` às 23:28:35.
- Saída `AuthMethod` da stack, vinda da função de carga: `scram-sha-256`. O servidor PostgreSQL 16.13 pediu SCRAM na reconexão feita de dentro da VPC. Isso mostra que a autenticação com scram-sha-256 funciona fora do Glue. Não diz nada sobre o crawler.
- O agente perdeu cerca de 45 minutos sem checar a stack, por causa de esperas por `sleep` que estouraram o timeout da ferramenta. A exclusão foi iniciada às 00:13:04 e a stack sumiu às 00:34:46. Vida total de cerca de 77 minutos, contra o limite de 60. O custo real foi de poucos dólares, longe do teto.
- Nenhuma rodada (0 a 3) foi executada. Não há dado de crawler (`State`, `LastCrawl.ErrorMessage`), de rede (Reachability Analyzer, Flow Logs), de `md5` contra `scram-sha-256` no Glue nem de driver próprio. A causa da falha continua sem confirmação.
- Checagem rápida depois da exclusão: sem instância RDS, sem snapshots, sem VPC com a tag e sem ENI de Lambda. A busca por tag listou 1 flow log e 2 VPC endpoints, mas `describe-vpc-endpoints` e `describe-flow-logs` não os encontram (provável atraso do índice de tags). Isso não é a conferência da tarefa 4.2, que ainda precisa ser feita lendo todas as páginas.
- O JAR do driver PostgreSQL 42.7.4 foi baixado fora do repositório e conferido contra o SHA-1 do Maven Central. Ele não foi enviado ao bucket.

## Sobre o template (`labs/lab-02/diagnostico-jdbc/cloudformation/diagnostico.yaml`)

- Passou no cfn-lint 1.60.1 e no cfn-guard 3.3.0 com as regras de `.github/cfn-guard/`.
- Está em caminho separado do módulo. O catálogo (`app/lab_catalog.py`) e o `cloudformation_service.py` não o leem.
- `PostgresVersion` tem padrão `16.13`, confirmado em `describe-db-engine-versions`.
- Criar a stack com `--tags Project=aws-data-engineer-workshop Diagnostico=jdbc-crawler`, porque a conexão e o database do Glue não aceitam tag no CloudFormation.
- A função de carga usa um cliente PostgreSQL mínimo em Python, com verificação de TLS desligada. A criação funcionou na primeira tentativa. Se falhar, usar `--disable-rollback` para preservar a evidência.
- A rodada 2 (md5 contra scram-sha-256) pode ser uma atualização da stack com o parâmetro `PasswordEncryption`, sem recriar o RDS.

## Estado das tarefas

- Concluídas: 1, 2.1 e 3.
- Em andamento: 2.2, bloqueada até haver nova autorização do mantenedor.
- Não iniciadas: todas as demais. A tarefa 3 foi concluída sem AWS.

## Tarefa 3 (testes de preservação)

- Arquivo: `tests/unit/test_preservation_lab02.py`. Cobre progresso salvo e recuperado, correção do quiz do `step-14`, conteúdo idêntico ao da `release/v0.3.0` para `step-01` a `step-11`, `step-15` e `step-16`, e `stack.yaml` sem banco nem recurso cobrado por hora (nem `AWS::Glue::Connection`).
- O teste de conteúdo falha ao alterar um passo preservado (conferido com uma mudança temporária, depois desfeita). Ele precisa da referência `origin/release/v0.3.0`: sem ela, é pulado. O job de pytest do CI faz checkout raso, então lá ele é pulado. Para exigi-lo no CI seria preciso `fetch-depth: 0` em `.github/workflows/ci.yml`, arquivo sensível que não foi alterado. Decisão do mantenedor.
- Verificado localmente: pytest (728 passed, 11 skipped por falta de Docker), `node --test` (78 passed), cfn-lint 1.61.0 nos dois templates, DCO dos commits da branch. Não verificado neste ambiente: cfn-guard, gitleaks e os testes com Docker (não instalados ou indisponíveis).
- Para recriar o ambiente: `python3 -m venv .venv`, depois `pip install -r requirements-dev.txt flask boto3 gunicorn cfn-lint` (o `requirements.txt` com hashes pede Python 3.15).
