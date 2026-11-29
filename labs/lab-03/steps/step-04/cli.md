## Passos na CLI
Defina as variáveis e a função `sql` no terminal. Use o seu profile e a mesma Region do workshop. A função executa um SQL no workgroup do módulo, espera terminar, mostra o estado e os **bytes lidos** e imprime o resultado. Ela é usada em todas as práticas do módulo.
```bash
export AWS_PROFILE=<seu-profile>
export AWS_REGION=<region-do-workshop>    # por padrão, us-east-1
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="workshop-lab-03-dados-${ACCOUNT}-${AWS_REGION}"
DB="workshop_lab_03_anycompany"
WG="workshop-lab-03"
sql() {
  local id state
  id=$(aws athena start-query-execution --work-group "$WG" \
        --query-execution-context "Database=$DB" --query-string "$1" \
        --query QueryExecutionId --output text) || return 1
  while state=$(aws athena get-query-execution --query-execution-id "$id" \
                  --query 'QueryExecution.Status.State' --output text); \
        [ "$state" = QUEUED ] || [ "$state" = RUNNING ]; do sleep 2; done
  echo "estado=$state bytes_lidos=$(aws athena get-query-execution --query-execution-id "$id" \
        --query 'QueryExecution.Statistics.DataScannedInBytes' --output text)"
  if [ "$state" = SUCCEEDED ]; then
    aws athena get-query-results --query-execution-id "$id" \
      --query 'ResultSet.Rows[*].Data[*].VarCharValue' --output text
  else
    aws athena get-query-execution --query-execution-id "$id" \
      --query 'QueryExecution.Status.StateChangeReason' --output text
  fi
}
aws s3 ls "s3://${BUCKET}/pedidos/" --recursive --human-readable
```
**1. Crie a tabela:**
```bash
sql "CREATE EXTERNAL TABLE pedidos (
  id_pedido string, id_loja string, id_cliente string,
  valor double, status string, quantidade int)
PARTITIONED BY (dt string)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION 's3://${BUCKET}/pedidos/'
TBLPROPERTIES ('skip.header.line.count'='1')"
```
**2. Consulte antes de registrar as partições.** O resultado é `0`:
```bash
sql "SELECT count(*) FROM pedidos"
```
**3. Registre as partições e consulte de novo:**
```bash
sql "MSCK REPAIR TABLE pedidos"
sql "SELECT dt, count(*) AS pedidos, sum(valor) AS receita FROM pedidos GROUP BY dt ORDER BY dt"
```
Anote os `bytes_lidos`: você vai compará-los no step 06. Clique em **Validar**.
> [!TIP] Para ver as partições que o catálogo conhece, use `aws glue get-partitions --database-name "$DB" --table-name pedidos --query 'Partitions[].Values[]' --output text`.
