## Passos na CLI
Se abriu um terminal novo, defina de novo as variáveis do step 04. O workgroup desta prática é outro:
```bash
WG_SPARK="workshop-lab-03-spark"
```
**1. Inicie uma sessão pequena, com tempo ocioso curto:**
```bash
SESSION=$(aws athena start-session --work-group "$WG_SPARK" \
  --description "modulo 03" \
  --engine-configuration '{"MaxConcurrentDpus": 4}' \
  --session-idle-timeout-in-minutes 5 \
  --query SessionId --output text)
echo "$SESSION"
```
**2. Espere a sessão ficar pronta.** O estado passa de `CREATING` ou `CREATED` para `IDLE`:
```bash
while [ "$(aws athena get-session-status --session-id "$SESSION" --query Status.State --output text)" != "IDLE" ]; do
  sleep 5
done
echo pronta
```
**3. Escreva o código e execute como um cálculo:**
```bash
cat > codigo-spark.py <<'PY'
df = spark.sql("""
  SELECT dt, id_loja, sum(valor) AS receita
  FROM workshop_lab_03_anycompany.pedidos_parquet
  WHERE status <> 'cancelado'
  GROUP BY dt, id_loja
  ORDER BY dt, id_loja
""")
df.show(5)
print(df.count())
PY
CALC=$(aws athena start-calculation-execution --session-id "$SESSION" \
  --code-block "$(cat codigo-spark.py)" --query CalculationExecutionId --output text)
while true; do
  STATE=$(aws athena get-calculation-execution-status --calculation-execution-id "$CALC" --query Status.State --output text)
  echo "$STATE"; case "$STATE" in COMPLETED|FAILED|CANCELED) break;; esac; sleep 5
done
```
**4. Leia a saída do cálculo**, gravada no S3 pelo Athena:
```bash
STDOUT=$(aws athena get-calculation-execution --calculation-execution-id "$CALC" --query Result.StdOutS3Uri --output text)
aws s3 cp "$STDOUT" -
```
Clique em **Validar**.
**5. Encerre a sessão:**
```bash
aws athena terminate-session --session-id "$SESSION"
```
A resposta é um JSON com `"State": "TERMINATING"`. Depois de alguns segundos, `get-session-status` mostra `TERMINATED`.
> [!WARNING] Uma sessão esquecida continua cobrando até o tempo ocioso. Confira com `aws athena list-sessions --work-group "$WG_SPARK" --query 'Sessions[].[SessionId,Status.State]' --output text`.
