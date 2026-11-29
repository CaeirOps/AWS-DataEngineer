# Athena com Apache Spark
O Athena tem dois motores. O de **SQL** (Trino) responde consultas e é cobrado por TB lido. O de **Apache Spark** executa código **PySpark** em notebooks e é cobrado por **DPU-hora**, o tempo em que a capacidade da sessão fica ativa. Os dois leem as mesmas tabelas do Glue Data Catalog.
| | Athena SQL | Athena com Apache Spark |
|---|---|---|
| Linguagem | SQL | PySpark, Spark SQL, Python |
| Interface | Editor de consultas, API | Notebook (Jupyter) no console, API de sessões |
| Cobrança | Por TB lido (mínimo de 10 MB) | Por DPU-hora enquanto a sessão está ativa |
| Início | Imediato | A sessão leva de segundos a poucos minutos para ficar pronta |
| Bom para | Consultas, relatórios, views | Exploração, transformações com código, bibliotecas Python, gráficos |
## Como funciona
1. O workgroup é do tipo **Apache Spark** e tem uma **role de execução**: a identidade que o Spark assume para ler o S3 e o Glue.
2. Você abre um **notebook** (ou inicia uma **sessão** pela API). O Athena aloca um coordenador e executores Spark.
3. Cada célula do notebook vira uma **calculation** que roda na sessão.
4. A sessão encerra quando você a termina ou depois do tempo ocioso configurado.
```python
df = spark.sql("""
  SELECT dt, id_loja, sum(valor) AS receita
  FROM workshop_lab_03_anycompany.pedidos_parquet
  WHERE status <> 'cancelado'
  GROUP BY dt, id_loja
""")
df.show(5)
```
O objeto `spark` já vem pronto na sessão. A tabela do Glue é lida pelo nome, sem configurar conexão.
## Quando usar cada um
- **SQL no Athena:** perguntas pontuais e relatórios, com custo previsível por consulta.
- **Notebook Spark:** exploração que pede código (por exemplo, calcular estatísticas, usar bibliotecas Python ou montar gráficos), e transformações que o SQL expressa mal.
- **AWS Glue ou EMR:** pipelines de ETL em produção, agendados e com monitoramento (Módulos 04 e 05). O notebook serve para explorar e prototipar.
> [!EXAM] "Analista quer explorar dados do S3 com PySpark sem gerenciar cluster" aponta para **Athena com notebooks Apache Spark**. "Pipeline de ETL agendado com Spark" aponta para **AWS Glue** ou **EMR Serverless**.
> [!COST] Uma sessão ativa cobra por DPU-hora mesmo ociosa, até o tempo limite de ociosidade. Encerre a sessão quando terminar e defina um tempo ocioso curto.
> [!WARNING] A role de execução define o que o código do notebook pode acessar. Dê a ela só os buckets e databases do trabalho, como a role desta stack faz. Uma role ampla deixa qualquer célula do notebook ler dados que o analista não deveria ver.
