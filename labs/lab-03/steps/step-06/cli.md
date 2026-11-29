## Passos na CLI
Se abriu um terminal novo, defina de novo as variáveis e a função `sql` do step 04.
**1. Meça o CSV, sem e com filtro de partição:**
```bash
sql "SELECT sum(valor) FROM pedidos"
sql "SELECT sum(valor) FROM pedidos WHERE dt = '2026-03-10'"
```
**2. Converta para Parquet com CTAS:**
```bash
sql "CREATE TABLE pedidos_parquet
WITH (format = 'PARQUET', write_compression = 'SNAPPY', partitioned_by = ARRAY['dt'])
AS SELECT id_pedido, id_loja, id_cliente, valor, status, quantidade, dt FROM pedidos"
```
**3. Meça o Parquet, sem e com filtro de partição:**
```bash
sql "SELECT sum(valor) FROM pedidos_parquet"
sql "SELECT sum(valor) FROM pedidos_parquet WHERE dt = '2026-03-10'"
```
Compare os quatro valores de `bytes_lidos` e clique em **Validar**.
**4. Veja onde ficou a tabela:**
```bash
aws glue get-table --database-name "$DB" --name pedidos_parquet \
  --query 'Table.[StorageDescriptor.Location, StorageDescriptor.InputFormat, PartitionKeys[].Name]' --output json
```
A localização está em `resultados/tables/<id da consulta>`, o local de resultados do workgroup.
**5. Erro de propósito.** Peça ao CTAS um local próprio e leia a mensagem:
```bash
sql "CREATE TABLE pedidos_erro WITH (format = 'PARQUET', external_location = 's3://${BUCKET}/parquet/pedidos/') AS SELECT * FROM pedidos"
```
O Athena recusa o envio com uma mensagem sobre o `external_location` e o workgroup que impõe um local central de resultados. O CTAS não pode escolher o local nesse workgroup.
> [!WARNING] Se o CTAS falhar no meio, o Athena pode deixar arquivos no S3 e não os apaga. Uma nova tentativa com o mesmo nome de tabela falha porque a tabela já existe. Apague a tabela com `sql "DROP TABLE pedidos_parquet"` e rode de novo.
