# Explorar os pedidos em um notebook Spark (prática opcional)
O time de ciência de dados prefere explorar os pedidos com PySpark. No workgroup Apache Spark `workshop-lab-03-spark` (criado pela stack, com a role `workshop-lab-03-spark-<region>`), inicie uma sessão pequena e execute um cálculo que leia a tabela `pedidos_parquet` pelo Glue Data Catalog e some a receita por `dt` e `id_loja`, sem os pedidos cancelados.
| Item | Valor |
|---|---|
| Workgroup | `workshop-lab-03-spark` |
| Capacidade | no máximo 4 DPUs concorrentes (o mínimo do console é 3) |
| Tempo ocioso da sessão | 5 minutos |
| Tabela | `workshop_lab_03_anycompany.pedidos_parquet` (do step 06) |
**Critério de validação:** há um cálculo com estado `COMPLETED` em uma sessão do workgroup `workshop-lab-03-spark`, cujo código lê a tabela de pedidos.
> [!COST] A sessão cobra por DPU-hora enquanto está ativa, também quando ociosa. Execute só o necessário e **encerre a sessão** ao terminar. O console usa 20 DPUs concorrentes por padrão: reduza para o valor da tabela. O teardown também encerra as sessões do workgroup.
