## Passos na CLI
Se abriu um terminal novo, defina de novo as variáveis e a função `sql` do step 04.
**1. Crie a view:**
```bash
sql "CREATE OR REPLACE VIEW vw_vendas_diarias AS
SELECT dt, id_loja, count(*) AS pedidos, sum(valor) AS receita
FROM pedidos_parquet
WHERE status <> 'cancelado' AND valor IS NOT NULL
GROUP BY dt, id_loja"
```
**2. Execute a média móvel:**
```bash
sql "SELECT dt, id_loja, receita,
       avg(receita) OVER (PARTITION BY id_loja ORDER BY dt
                          ROWS BETWEEN 1 PRECEDING AND CURRENT ROW) AS media_movel
FROM vw_vendas_diarias
ORDER BY id_loja, dt"
```
**3. Execute o pivot:**
```bash
sql "SELECT dt,
       sum(receita) FILTER (WHERE id_loja = '04') AS loja_04,
       sum(receita) FILTER (WHERE id_loja = '09') AS loja_09,
       sum(receita) FILTER (WHERE id_loja = '17') AS loja_17,
       sum(receita) FILTER (WHERE id_loja = '23') AS loja_23
FROM vw_vendas_diarias
GROUP BY dt
ORDER BY dt"
```
**4. Veja como o Athena guarda a view no catálogo:**
```bash
aws glue get-table --database-name "$DB" --name vw_vendas_diarias --query 'Table.TableType' --output text
```
A saída é `VIRTUAL_VIEW`: a view é uma entrada do catálogo com o texto da consulta, sem dados. Clique em **Validar**.
> [!TIP] Para trocar a definição, use `CREATE OR REPLACE VIEW`. Para apagar, `DROP VIEW vw_vendas_diarias`.
