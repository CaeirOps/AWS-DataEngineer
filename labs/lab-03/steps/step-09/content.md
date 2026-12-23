# SQL analítico
O SQL do Athena (motor baseado em Trino na engine version 3) cobre o que o analista precisa para resumir dados. Este step reúne os padrões que a prova cobra.
## Agregação e agrupamento
```sql
SELECT dt, id_loja, count(*) AS pedidos, sum(valor) AS receita, avg(valor) AS ticket_medio
FROM pedidos_parquet
WHERE status <> 'cancelado'
GROUP BY dt, id_loja
```
- As funções de agregação (`count`, `sum`, `avg`, `min`, `max`) **ignoram `NULL`**, exceto `count(*)`.
- `HAVING` filtra os **grupos** depois da agregação. `WHERE` filtra as **linhas** antes dela.
- `GROUP BY ROLLUP (dt, id_loja)` e `GROUP BY CUBE (dt, id_loja)` produzem subtotais e totais na mesma consulta. `GROUPING SETS` escolhe as combinações.
## Funções de janela
Uma **função de janela** calcula um valor para cada linha usando um conjunto de linhas relacionadas, **sem juntar as linhas** como o `GROUP BY` faz.
```sql
SELECT dt, id_loja, receita,
       avg(receita) OVER (
         PARTITION BY id_loja
         ORDER BY dt
         ROWS BETWEEN 1 PRECEDING AND CURRENT ROW) AS media_movel
FROM vw_vendas_diarias
```
![Média móvel de dois dias por loja](assets/janela-media-movel.svg)
- `PARTITION BY` divide as linhas em grupos independentes (aqui, uma janela por loja). Não tem relação com a partição de tabela.
- `ORDER BY` dentro do `OVER` define a ordem em que a janela anda.
- `ROWS BETWEEN n PRECEDING AND CURRENT ROW` define o **quadro** da janela: a linha atual e as `n` anteriores. Uma média com esse quadro é uma **média móvel**.
- Outras funções de janela: `row_number()`, `rank()`, `dense_rank()`, `lag()`, `lead()` e `sum() OVER (... ORDER BY ...)`, que acumula um total corrente.
| Quero... | Use |
|---|---|
| Uma linha por grupo, com o total | `GROUP BY` e `sum()` |
| Todas as linhas e, em cada uma, o total do grupo | `sum() OVER (PARTITION BY ...)` |
| Média dos últimos 7 dias | `avg() OVER (ORDER BY dt ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)` |
| A venda do dia anterior ao lado da de hoje | `lag(receita) OVER (ORDER BY dt)` |
| Os 3 produtos mais vendidos por loja | `row_number() OVER (PARTITION BY loja ORDER BY vendas DESC)` e filtro `<= 3` |
## Pivot
**Pivot** transforma valores de uma coluna em colunas. Aqui, o resultado tem uma linha por data e uma coluna de receita por loja. Escreva-o com **agregação condicional**:
```sql
SELECT dt,
       sum(receita) FILTER (WHERE id_loja = '04') AS loja_04,
       sum(receita) FILTER (WHERE id_loja = '09') AS loja_09
FROM vw_vendas_diarias
GROUP BY dt
```
O mesmo resultado sai com `sum(CASE WHEN id_loja = '04' THEN receita END)`. As colunas novas são fixas no texto da consulta: uma loja nova exige editar o SQL.
## Views
Uma **view** do Athena é uma consulta salva com nome. Ela **não guarda dados**: cada consulta à view executa o SQL da view sobre as tabelas de origem.
```sql
CREATE OR REPLACE VIEW vw_vendas_diarias AS
SELECT dt, id_loja, count(*) AS pedidos, sum(valor) AS receita
FROM pedidos_parquet
WHERE status <> 'cancelado' AND valor IS NOT NULL
GROUP BY dt, id_loja
```
- A view fica no Glue Data Catalog, junto das tabelas, e aparece na lista de tabelas do database.
- Ela esconde a complexidade (filtros de qualidade, junções) e dá a todo o time a **mesma definição** de "receita".
- A view não acelera nem barateia a consulta: o custo é o das tabelas que ela lê.
- O mesmo SQL no **Amazon Redshift** usa a mesma sintaxe de funções de janela e views. A diferença é onde os dados ficam: no Athena, no S3, e no Redshift, no cluster ou nas tabelas gerenciadas (Módulo 10).
> [!EXAM] "Média dos últimos N dias" aponta para **função de janela** com `ROWS BETWEEN N-1 PRECEDING AND CURRENT ROW`. "Linhas viram colunas" aponta para **pivot** por agregação condicional. "Padronizar a definição de uma métrica para vários times sem copiar dados" aponta para **view**.
> [!TIP] Dê à view um prefixo (`vw_`) para distinguir, na lista do catálogo, uma view de uma tabela.
> [!WARNING] O `ORDER BY` dentro do `OVER` ordena a janela, não o resultado. Para o resultado sair ordenado, escreva também um `ORDER BY` no fim da consulta.
