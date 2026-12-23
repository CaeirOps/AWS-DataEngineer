## Passos no console
1. No console do Athena, abra **Notebook explorer** no menu lateral. Antes, confirme que o navegador não bloqueia cookies de terceiros: se bloquear, o notebook não abre.
2. No canto superior direito, em **Workgroup**, escolha `workshop-lab-03-spark`.
3. Clique em **Create notebook** e informe o nome `pedidos-spark`. Expanda **Session parameters** e informe:
   - **Session idle timeout:** `5`
   - **Max concurrent value:** `4`
   Clique em **Create**. O notebook abre e inicia uma sessão.
4. Na primeira célula, cole o código abaixo e clique em **Run**:
   ```python
   df = spark.sql("""
     SELECT dt, id_loja, sum(valor) AS receita
     FROM workshop_lab_03_anycompany.pedidos_parquet
     WHERE status <> 'cancelado'
     GROUP BY dt, id_loja
     ORDER BY dt, id_loja
   """)
   df.show(5)
   print(df.count())
   ```
5. Espere a barra de progresso terminar. A saída tem as primeiras linhas e a contagem (12 linhas: 3 datas por 4 lojas).
6. No menu **Session**, no canto superior direito, escolha **View details** e confira o cálculo com o estado `COMPLETED`.
7. Clique em **Validar**.
8. **Encerre a sessão:** no menu **Session**, escolha **Terminate** e confirme. Fechar a aba do notebook não encerra a sessão.
## O que explorar nesta tela
- Na célula, troque `spark.sql(...)` por `spark.table("workshop_lab_03_anycompany.pedidos_parquet").printSchema()` e veja o esquema que o Spark leu do catálogo.
- No **Session details**, veja a lista de cálculos da sessão e abra um deles para ver o código e o resultado.
