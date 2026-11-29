# Vendas por loja com view, média móvel e pivot
A diretoria quer acompanhar a receita por loja. Entregue ao time de análise uma view e duas consultas sobre ela:
1. **View `vw_vendas_diarias`**, sobre `pedidos_parquet`: uma linha por `dt` e `id_loja`, com a quantidade de pedidos (`pedidos`) e a soma do valor (`receita`). Exclua os pedidos cancelados (`status = 'cancelado'`) e os sem valor.
2. **Média móvel:** para cada loja, a média da receita do dia e do dia anterior, ordenada por `dt`.
3. **Pivot:** uma linha por `dt` e uma coluna de receita por loja (`loja_04`, `loja_09`, `loja_17` e `loja_23`).
**Critério de validação:** a view `vw_vendas_diarias` existe, agrupa e soma a receita e exclui os pedidos cancelados. Há uma consulta com média móvel (`OVER` com `ROWS BETWEEN`) e uma com pivot (`FILTER` ou `CASE`), as duas sobre a view.
> [!COST] A view lê só as colunas necessárias de `pedidos_parquet`, e cada consulta lê algumas dezenas de KB. O mínimo de 10 MB por consulta é o que o Athena cobra.
