## Passos no console
1. No [console do S3](https://console.aws.amazon.com/s3/), abra o bucket `workshop-lab-03-dados-<conta>-<region>` e entre em `pedidos/dt=2026-03-10/`.
2. Marque o CSV, escolha **Actions > Copy** e informe o destino `s3://workshop-lab-03-dados-<conta>-<region>/pedidos/dt=2026-03-11/pedidos-2026-03-11.csv`. Clique em **Copy**.
3. No **Query editor** do Athena (workgroup `workshop-lab-03`, database `workshop_lab_03_anycompany`), execute `SELECT dt, count(*) AS pedidos FROM pedidos GROUP BY dt ORDER BY dt`. Aparecem só três datas.
4. Crie a tabela com projeção (troque `<bucket>`):
   ```sql
   CREATE EXTERNAL TABLE pedidos_proj (
     id_pedido string, id_loja string, id_cliente string,
     valor double, status string, quantidade int)
   PARTITIONED BY (dt string)
   ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
   STORED AS TEXTFILE
   LOCATION 's3://<bucket>/pedidos/'
   TBLPROPERTIES (
     'skip.header.line.count' = '1',
     'projection.enabled' = 'true',
     'projection.dt.type' = 'date',
     'projection.dt.range' = '2026-03-01,NOW',
     'projection.dt.format' = 'yyyy-MM-dd',
     'storage.location.template' = 's3://<bucket>/pedidos/dt=${dt}/')
   ```
5. Execute `SELECT dt, count(*) AS pedidos FROM pedidos_proj GROUP BY dt ORDER BY dt`. A data `2026-03-11` aparece, sem nenhum registro de partição.
6. Execute `MSCK REPAIR TABLE pedidos` e repita a consulta do passo 3. Agora `pedidos` também mostra o dia novo.
7. Clique em **Validar**.
## O que explorar nesta tela
- Execute `SHOW PARTITIONS pedidos` e `SHOW PARTITIONS pedidos_proj`. A primeira lista as quatro datas. A segunda não lista as partições projetadas.
- Abra `pedidos_proj` no [console do AWS Glue](https://console.aws.amazon.com/glue/), em **Data Catalog > Tables**: as propriedades `projection.*` estão em **Table properties**, e a aba **Partitions** não tem partições.
