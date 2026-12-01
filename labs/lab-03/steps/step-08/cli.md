## Passos na CLI
Se abriu um terminal novo, defina de novo as variáveis e a função `sql` do step 04.
**1. Simule a chegada do arquivo:**
```bash
aws s3 cp "s3://${BUCKET}/pedidos/dt=2026-03-10/pedidos-2026-03-10.csv" \
          "s3://${BUCKET}/pedidos/dt=2026-03-11/pedidos-2026-03-11.csv"
sql "SELECT dt, count(*) AS pedidos FROM pedidos GROUP BY dt ORDER BY dt"
```
Aparecem só três datas: o catálogo não conhece a pasta nova.
**2. Crie a tabela com partition projection:**
```bash
sql "CREATE EXTERNAL TABLE pedidos_proj (
  id_pedido string, id_loja string, id_cliente string,
  valor double, status string, quantidade int)
PARTITIONED BY (dt string)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION 's3://${BUCKET}/pedidos/'
TBLPROPERTIES (
  'skip.header.line.count' = '1',
  'projection.enabled' = 'true',
  'projection.dt.type' = 'date',
  'projection.dt.range' = '2026-03-01,NOW',
  'projection.dt.format' = 'yyyy-MM-dd',
  'storage.location.template' = 's3://${BUCKET}/pedidos/dt=\${dt}/')"
sql "SELECT dt, count(*) AS pedidos FROM pedidos_proj GROUP BY dt ORDER BY dt"
```
O `\$` no `${dt}` impede o terminal de substituir a variável: o Athena precisa receber o texto `${dt}`. A data `2026-03-11` aparece sem nenhum registro de partição.
**3. Registre a partição em `pedidos` e confira:**
```bash
sql "MSCK REPAIR TABLE pedidos"
sql "SELECT dt, count(*) AS pedidos FROM pedidos GROUP BY dt ORDER BY dt"
aws glue get-table --database-name "$DB" --name pedidos_proj --query 'Table.Parameters' --output json
```
Clique em **Validar**.
> [!TIP] As partições de `pedidos_proj` não existem no catálogo: `aws glue get-partitions --database-name "$DB" --table-name pedidos_proj` volta vazio. É por isso que só o Athena enxerga o dia novo nessa tabela.
