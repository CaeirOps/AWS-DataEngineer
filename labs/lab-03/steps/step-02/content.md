# Deploy do ambiente
Clique em **Iniciar deploy** para criar a stack `workshop-lab-03` com o AWS CloudFormation. A criação leva cerca de 1 minuto.
## O que a stack cria
| Recurso | Nome | Para que serve |
|---|---|---|
| Bucket S3 | `workshop-lab-03-dados-<conta>-<region>` | Os pedidos fictícios, os resultados das consultas e as tabelas que você criar com CTAS |
| Database do Glue | `workshop_lab_03_anycompany` | Database vazio onde você cria tabelas e views (o nome usa underscores porque o SQL do Athena não aceita hífen) |
| Workgroup do Athena | `workshop-lab-03` | Workgroup das consultas SQL, com local de resultados imposto, criptografia e limite de 10 MB lidos por consulta |
| Workgroup do Athena | `workshop-lab-03-spark` | Workgroup com Apache Spark, usado só na prática opcional |
| Role do IAM | `workshop-lab-03-spark-<region>` | Role que as sessões Spark assumem, com leitura no bucket e no database do módulo |
| Função Lambda | `workshop-lab-03-preparacao` | Grava os dados agora e limpa tudo no teardown |
O bucket já nasce com Block Public Access, criptografia SSE-S3, ACLs desligadas e uma bucket policy que recusa acesso sem TLS, como nos módulos anteriores.
> [!WARNING] O workshop usa a Region definida em `AWS_DEFAULT_REGION` quando você rodou o `start.py` (o padrão é `us-east-1`). Workgroups, catálogo e histórico de consultas são regionais: use a mesma Region no console e na CLI, ou os recursos parecerão ter sumido.
## Os dados de exemplo
```
pedidos/dt=2026-03-08/pedidos-2026-03-08.csv
pedidos/dt=2026-03-09/pedidos-2026-03-09.csv
pedidos/dt=2026-03-10/pedidos-2026-03-10.csv
```
Cada arquivo tem 30.000 pedidos (cerca de 1 MB), um cabeçalho e as colunas `id_pedido`, `id_loja`, `id_cliente`, `valor`, `status` e `quantidade`. A data fica só no nome da pasta: ela será a chave de partição `dt`.
Quando o status ficar `CREATE_COMPLETE`, os outputs mostram o bucket, o database, os workgroups e a role do Spark. Avance para o próximo step.
