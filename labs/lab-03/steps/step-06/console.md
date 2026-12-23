## Passos no console
1. No **Query editor** do Athena, confirme o workgroup `workshop-lab-03` e o database `workshop_lab_03_anycompany`.
2. Execute as consultas **1** e **2** da tabela do cenário. Anote o **Data scanned** de cada uma (na linha de estatísticas abaixo do resultado ou em **Recent queries**).
3. Execute o CTAS:
   ```sql
   CREATE TABLE pedidos_parquet
   WITH (format = 'PARQUET', write_compression = 'SNAPPY', partitioned_by = ARRAY['dt'])
   AS SELECT id_pedido, id_loja, id_cliente, valor, status, quantidade, dt FROM pedidos
   ```
4. Execute as consultas **3** e **4**. Compare os quatro valores.
5. Clique em **Validar**.
## O que explorar nesta tela
- No painel **Tables and views**, abra `pedidos_parquet` e veja a chave de partição `dt`.
- No [console do S3](https://console.aws.amazon.com/s3/), abra o bucket do módulo e entre em `resultados/tables/`: o CTAS gravou os arquivos Parquet ali, em uma pasta por `dt`. É o local imposto pelo workgroup.
- Tente rodar o CTAS com `external_location = 's3://<bucket>/parquet/pedidos/'`. O workgroup recusa, porque impõe o local de resultados. Use outro nome de tabela, como `pedidos_erro`, para não atrapalhar a prática.
