## Passos no console
1. Abra o [console do Athena](https://console.aws.amazon.com/athena/) e confira a Region no canto superior direito. Abra o **Query editor**.
2. No canto superior direito do editor, em **Workgroup**, escolha `workshop-lab-03`. Se o console pedir para configurar o local de resultados, o workgroup já o define: não altere nada.
3. À esquerda, em **Database**, escolha `workshop_lab_03_anycompany`.
4. Cole o SQL abaixo (troque `<bucket>` pelo nome do bucket) e clique em **Run**:
   ```sql
   CREATE EXTERNAL TABLE pedidos (
     id_pedido string, id_loja string, id_cliente string,
     valor double, status string, quantidade int)
   PARTITIONED BY (dt string)
   ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
   STORED AS TEXTFILE
   LOCATION 's3://<bucket>/pedidos/'
   TBLPROPERTIES ('skip.header.line.count'='1')
   ```
5. Execute `SELECT count(*) FROM pedidos`. O resultado é `0`: a tabela ainda não conhece nenhuma partição.
6. Execute `MSCK REPAIR TABLE pedidos`. O Athena procura as pastas `dt=` no S3 e as registra.
7. Execute `SELECT dt, count(*) AS pedidos, sum(valor) AS receita FROM pedidos GROUP BY dt ORDER BY dt`. Confira o valor de **Data scanned** abaixo do resultado e clique em **Validar**.
## O que explorar nesta tela
- Na aba **Recent queries**, veja o histórico do workgroup, com o estado e os bytes lidos de cada consulta.
- Em **Workgroups**, abra `workshop-lab-03` e veja o local de resultados, a criptografia SSE-S3 e o limite de 10 MB por consulta na aba **Data usage controls**.
- No painel **Tables and views**, expanda `pedidos` e veja as colunas e `dt`, marcada como **Partitioned**.
