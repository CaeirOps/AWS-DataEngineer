# Converter para Parquet com CTAS
A diretoria quer saber quanto o formato muda o custo. Crie a tabela `pedidos_parquet` com um `CREATE TABLE AS SELECT` (CTAS) que converta `pedidos` para Parquet com compressão Snappy, particionada por `dt`, e compare os bytes lidos.
Execute estas quatro consultas no workgroup `workshop-lab-03` e anote o campo **Data scanned** (bytes lidos) de cada uma:
| # | Tabela | Consulta |
|---|---|---|
| 1 | `pedidos` (CSV) | `SELECT sum(valor) FROM pedidos` |
| 2 | `pedidos` (CSV) | `SELECT sum(valor) FROM pedidos WHERE dt = '2026-03-10'` |
| 3 | `pedidos_parquet` | `SELECT sum(valor) FROM pedidos_parquet` |
| 4 | `pedidos_parquet` | `SELECT sum(valor) FROM pedidos_parquet WHERE dt = '2026-03-10'` |
**Critério de validação:** a tabela `pedidos_parquet` existe em Parquet, particionada por `dt` e com as três datas, e a consulta com filtro em `dt` sobre ela leu menos de um quarto do tamanho total dos CSV.
> [!COST] O CTAS lê todo o CSV uma vez e é cobrado por isso. As consultas seguintes leem muito menos. Em produção, converta uma vez e consulte a tabela convertida.
