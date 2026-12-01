# Verificar, limpar e visualizar dados
Antes de qualquer análise, confira se os dados estão corretos. Os pedidos deste módulo têm **problemas de qualidade de propósito**, e o Athena os encontra com SQL.
## Verificar dados com SQL
```sql
SELECT count(*)                              AS linhas,
       count_if(valor IS NULL)               AS sem_valor,
       count(*) - count(DISTINCT id_pedido)  AS ids_repetidos,
       min(valor)                            AS menor_valor,
       max(valor)                            AS maior_valor
FROM pedidos_parquet
```
Neste conjunto, o resultado mostra linhas com `valor` vazio e identificadores de pedido repetidos. Verificações comuns:
| Problema | Consulta |
|---|---|
| Valores nulos ou vazios | `count_if(coluna IS NULL)` |
| Duplicatas | `count(*) - count(DISTINCT chave)` ou `GROUP BY chave HAVING count(*) > 1` |
| Valores fora do intervalo | `WHERE valor < 0 OR valor > 10000` |
| Categorias inesperadas | `SELECT status, count(*) ... GROUP BY status` |
| Chaves sem correspondência | `LEFT JOIN ... WHERE b.chave IS NULL` |
## Limpar dados
A limpeza no Athena produz uma **nova tabela** limpa, e os dados originais ficam intactos:
```sql
CREATE TABLE pedidos_limpos
WITH (format = 'PARQUET', partitioned_by = ARRAY['dt']) AS
SELECT id_pedido, id_loja, id_cliente, valor, status, quantidade, dt
FROM (
  SELECT *, row_number() OVER (PARTITION BY id_pedido ORDER BY id_cliente) AS ordem
  FROM pedidos_parquet
  WHERE valor IS NOT NULL
)
WHERE ordem = 1
```
A função de janela `row_number()` mantém uma linha por `id_pedido`, e o filtro `valor IS NOT NULL` descarta as linhas sem valor.
## Outros serviços para verificar e limpar
| Serviço | Para que serve | Quando escolher |
|---|---|---|
| **Amazon Athena** | Verificação e limpeza com SQL, sobre dados no S3 | Quem já escreve SQL e quer consultar sem mover os dados |
| **AWS Glue DataBrew** | Perfil dos dados (valores nulos, distribuição, duplicatas) e receitas de limpeza visuais, sem código | Analistas que preferem uma interface visual |
| **AWS Glue Data Quality** | Regras de qualidade (DQDL) executadas sobre tabelas | Verificação repetida e automatizada em pipelines (Módulo 06) |
| **AWS Lambda** | Limpeza de arquivos pequenos quando chegam | Eventos do S3 e arquivos pequenos (Módulo 01) |
| **Notebooks (Jupyter, Athena Spark)** | Exploração livre com Python e Spark | Análise exploratória e dados que pedem código |
| **Amazon SageMaker Data Wrangler** | Preparação visual de dados para machine learning | Dados que alimentam modelos |
## Visualizar dados
O **Amazon QuickSight** é o serviço de BI da AWS. Ele se conecta ao Athena como fonte de dados e monta painéis.
- **Consulta direta:** cada painel executa SQL no Athena e lê os dados atuais, com cobrança do Athena a cada atualização.
- **SPICE:** o QuickSight importa o resultado para a memória própria dele, e os painéis respondem sem consultar o Athena a cada abertura. É preciso agendar a atualização.
- O **DataBrew** mostra o perfil dos dados e gráficos de qualidade durante a preparação.
Um painel para o time de lojas que atualiza uma vez por dia combina bem com **SPICE**: a consulta ao Athena roda uma vez, e dezenas de pessoas abrem o painel.
> [!EXAM] "Analista sem código quer perfilar e limpar dados" aponta para **DataBrew**. "Verificar dados já no S3 sem mover" aponta para **Athena**. "Painel de BI sobre o Athena" aponta para **QuickSight**, com **SPICE** quando o objetivo é reduzir consultas repetidas e custo.
> [!COST] Cada painel do QuickSight em consulta direta pode disparar várias consultas no Athena. Combine o painel com tabelas Parquet particionadas, ou use SPICE.
> [!TIP] Verifique a qualidade **antes** de construir a view que alimenta o painel. Duplicatas e nulos somem de um painel só depois de aparecerem nos números.
