## Passos no console
1. No **Query editor** do Athena (workgroup `workshop-lab-03`, database `workshop_lab_03_anycompany`), crie a view:
   ```sql
   CREATE OR REPLACE VIEW vw_vendas_diarias AS
   SELECT dt, id_loja, count(*) AS pedidos, sum(valor) AS receita
   FROM pedidos_parquet
   WHERE status <> 'cancelado' AND valor IS NOT NULL
   GROUP BY dt, id_loja
   ```
2. Execute a média móvel:
   ```sql
   SELECT dt, id_loja, receita,
          avg(receita) OVER (
            PARTITION BY id_loja ORDER BY dt
            ROWS BETWEEN 1 PRECEDING AND CURRENT ROW) AS media_movel
   FROM vw_vendas_diarias
   ORDER BY id_loja, dt
   ```
   Na primeira data de cada loja, a média é igual à receita do dia, porque não há dia anterior.
3. Execute o pivot:
   ```sql
   SELECT dt,
          sum(receita) FILTER (WHERE id_loja = '04') AS loja_04,
          sum(receita) FILTER (WHERE id_loja = '09') AS loja_09,
          sum(receita) FILTER (WHERE id_loja = '17') AS loja_17,
          sum(receita) FILTER (WHERE id_loja = '23') AS loja_23
   FROM vw_vendas_diarias
   GROUP BY dt
   ORDER BY dt
   ```
4. Clique em **Validar**.
## O que explorar nesta tela
- No painel **Tables and views**, a view aparece junto das tabelas do database, e no console do Glue ela é uma tabela do tipo view.
- Troque `ROWS BETWEEN 1 PRECEDING` por `ROWS BETWEEN 2 PRECEDING` e veja a média passar a usar três dias. Com 3 datas, a última linha de cada loja usa todos os dias.
- Troque `avg` por `sum` na janela e tire o `ROWS BETWEEN`: com `ORDER BY`, o padrão é o total acumulado.
