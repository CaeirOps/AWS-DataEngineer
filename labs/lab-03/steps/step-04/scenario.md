# Consultar os pedidos
O time de análise precisa consultar os pedidos com SQL. Crie no database `workshop_lab_03_anycompany` a tabela externa `pedidos` sobre `s3://workshop-lab-03-dados-<conta>-<region>/pedidos/` e consulte-a no workgroup `workshop-lab-03`.
| Item | Valor |
|---|---|
| Tabela | `pedidos` (externa, CSV com cabeçalho) |
| Colunas | `id_pedido`, `id_loja`, `id_cliente`, `valor` (double), `status`, `quantidade` (int) |
| Chave de partição | `dt` (string), só em `PARTITIONED BY` |
| Workgroup | `workshop-lab-03` |
Depois de criar a tabela, consulte-a **antes** de registrar as partições e observe o resultado. Em seguida, registre as partições e consulte de novo: conte os pedidos e some o valor por `dt`.
**Critério de validação:** a tabela `pedidos` existe com a chave `dt` e as partições das três datas, e há uma consulta `SELECT` com sucesso sobre ela no workgroup `workshop-lab-03`.
> [!COST] Comandos DDL (`CREATE TABLE`, `MSCK REPAIR TABLE`) não são cobrados. Cada `SELECT` é cobrado pelos bytes lidos, com mínimo de 10 MB.
