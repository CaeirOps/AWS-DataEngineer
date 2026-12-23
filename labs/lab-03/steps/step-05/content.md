# Custo, formatos e partition pruning
O Athena cobra pelos **bytes lidos**. Reduzir o custo e o tempo de uma consulta quer dizer ler menos bytes. Três técnicas fazem isso, e podem ser combinadas.
![Bytes lidos por formato e por filtro de partição, nos pedidos do módulo](assets/custo-por-formato.svg)
## 1. Partition pruning
Em uma tabela particionada por `dt`, os arquivos de cada data ficam em uma pasta própria. Uma consulta com `WHERE dt = '2026-03-10'` lê só essa pasta: o Athena **poda** (*prune*) as outras partições antes de ler qualquer arquivo.
```sql
SELECT sum(valor) FROM pedidos WHERE dt = '2026-03-10'
```
- O filtro precisa ser na **coluna de partição**. Filtrar por uma coluna comum, como `status`, lê todos os arquivos.
- Para confirmar que a poda aconteceu, compare o campo **Data scanned** da consulta com e sem o filtro.
- Escolha uma chave que as consultas filtrem com frequência, como a data. Uma chave com valores demais cria muitas pastas pequenas e deixa a consulta lenta.
## 2. Formato colunar
CSV e JSON são formatos de **linha**: para somar `valor`, o Athena precisa ler todas as colunas de todas as linhas. **Parquet** e **ORC** são **colunares**: guardam cada coluna junto, e o Athena lê só as colunas que a consulta usa.
| | CSV / JSON | Parquet / ORC |
|---|---|---|
| Organização | Por linha | Por coluna, em blocos (*row groups* ou *stripes*) |
| Leitura de poucas colunas | Lê tudo | Lê só as colunas pedidas |
| Estatísticas por bloco | Não tem | Mínimo e máximo por coluna, que permitem **pular** blocos que não casam com o filtro |
| Esquema no arquivo | Não | Sim |
| Quem escreve | Qualquer sistema | Jobs de ETL, Athena (CTAS), Spark |
Parquet é o padrão mais comum para analytics no S3. ORC tem as mesmas ideias e aparece mais em ambientes Hive.
## 3. Compressão e tamanho dos arquivos
A compressão reduz os bytes lidos e o tempo de transferência. Em Parquet, ela é feita por bloco de coluna, com codecs como **Snappy** (rápido, boa taxa) ou **ZSTD** e **GZIP** (taxa maior, mais CPU). Em arquivos de texto, o codec importa para a divisão do arquivo entre os trabalhadores: GZIP não é *splittable*, e um arquivo grande com GZIP é lido por um só trabalhador.
- Prefira arquivos de **dezenas a centenas de MB**. Milhares de arquivos de poucos KB deixam a consulta lenta, porque cada arquivo tem custo de listagem e abertura.
- Quando o dado chega em arquivos pequenos, uma etapa de ETL (Módulo 04) ou um CTAS os **compacta** em arquivos maiores.
## CTAS: a conversão feita pelo próprio Athena
O `CREATE TABLE AS SELECT` cria uma tabela nova com o resultado de uma consulta, já em outro formato e particionada:
```sql
CREATE TABLE pedidos_parquet
WITH (format = 'PARQUET', write_compression = 'SNAPPY', partitioned_by = ARRAY['dt'])
AS SELECT id_pedido, id_loja, id_cliente, valor, status, quantidade, dt FROM pedidos
```
- Na cláusula `partitioned_by`, as colunas de partição vão **por último** no `SELECT`.
- Em um workgroup com o local de resultados imposto, o Athena grava a tabela em `<local de resultados>/tables/<id da consulta>/`. O parâmetro `external_location` é recusado nesse caso.
- Um CTAS lê toda a origem e é cobrado por isso. O ganho vem nas consultas seguintes.
- O CTAS cria no máximo 100 partições. Para mais, use `INSERT INTO` em lotes.
> [!EXAM] "Reduzir o custo do Athena" aponta para **partition pruning**, **formato colunar** (Parquet ou ORC), **compressão** e **arquivos de tamanho adequado**. "Converter CSV para Parquet sem servidor" aponta para **CTAS** ou para um job do AWS Glue.
> [!COST] Selecionar menos colunas reduz o custo em Parquet, mas não em CSV. `SELECT *` em uma tabela Parquet lê todas as colunas e perde boa parte do ganho.
> [!TIP] O limite por consulta do workgroup protege contra a consulta esquecida sem filtro. Quando ele cancela uma consulta, a mensagem é `Bytes scanned limit was exceeded`, e os bytes lidos até ali são cobrados.
> [!WARNING] Os números do gráfico vêm dos dados deste módulo. Em outros dados, o ganho depende do número de colunas, da compressão e da distribuição dos valores. Meça sempre com o campo **Data scanned** do Athena.
