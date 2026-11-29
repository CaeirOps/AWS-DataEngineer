# Receber um dia novo de pedidos
Chegou o arquivo de pedidos de 11/03/2026. Simule a chegada copiando `pedidos/dt=2026-03-10/pedidos-2026-03-10.csv` para `pedidos/dt=2026-03-11/pedidos-2026-03-11.csv` e faça o dia novo aparecer nas consultas de duas formas:
1. Na tabela `pedidos`, registre a partição com `MSCK REPAIR TABLE`.
2. Crie a tabela `pedidos_proj`, com as mesmas colunas e o mesmo local de `pedidos`, mas com **partition projection** na chave `dt` (tipo `date`, formato `yyyy-MM-dd`, intervalo de `2026-03-01` até `NOW`). Consulte-a **sem registrar partição nenhuma**.
Antes de registrar, consulte `pedidos` e veja que o dia novo não aparece. Em `pedidos_proj`, ele aparece na primeira consulta.
**Critério de validação:** o arquivo de `dt=2026-03-11` existe, a tabela `pedidos` tem essa partição registrada, a tabela `pedidos_proj` tem a projeção da chave `dt` configurada com um intervalo que cobre a data, e há uma consulta com sucesso sobre `pedidos_proj`.
> [!COST] `MSCK REPAIR TABLE` e `CREATE TABLE` não são cobrados. As consultas leem os CSV (cerca de 1 MB por dia) e têm o mínimo de 10 MB por consulta.
