# Resumo e próximos passos
## O que você fez
- Criou a tabela de pedidos no Glue Data Catalog com `CREATE EXTERNAL TABLE`, registrou as partições com `MSCK REPAIR TABLE` e consultou os dados com SQL em um workgroup com limite de custo.
- Converteu os pedidos de CSV para Parquet particionado com CTAS e comparou os bytes lidos com e sem partition pruning.
- Recebeu um dia novo de pedidos e o tornou consultável com `MSCK REPAIR TABLE` e com **partition projection**.
- Criou uma view de vendas por loja e escreveu uma média móvel (função de janela) e um pivot (agregação condicional).
- Viu como verificar e limpar dados com SQL e como visualizá-los com QuickSight e DataBrew.
- Conheceu os notebooks Apache Spark do Athena (prática opcional).
## Pontos para a prova
- O Athena é **sem servidor** e cobra por **TB lido**, com mínimo de 10 MB por consulta. DDL e consultas com falha não são cobrados, e as canceladas cobram o que já foi lido.
- Para reduzir bytes lidos: **partition pruning**, formato **colunar** (Parquet, ORC), **compressão** e arquivos de tamanho adequado.
- **CTAS** converte e particiona dados com o próprio Athena. Com o local de resultados imposto pelo workgroup, `external_location` é recusado.
- **Workgroup** impõe local e criptografia de resultados e limita os bytes lidos por consulta e por período.
- Partições: `MSCK REPAIR TABLE`, `ALTER TABLE ADD PARTITION`, crawler, `BatchCreatePartition` ou **partition projection** (só Athena).
- **Função de janela** com `ROWS BETWEEN` calcula média móvel. **Pivot** é agregação condicional. **View** padroniza uma definição sem guardar dados.
- **DataBrew** perfila e limpa dados sem código. **QuickSight** visualiza dados do Athena, e **SPICE** reduz as consultas repetidas.
- **Athena com Apache Spark** serve a exploração com PySpark em notebooks e cobra por DPU-hora.
## Documentação oficial
- [O que é o Amazon Athena](https://docs.aws.amazon.com/athena/latest/ug/what-is.html)
- [Workgroups para controlar acesso e custo](https://docs.aws.amazon.com/athena/latest/ug/workgroups-manage-queries-control-costs.html)
- [Controles de uso de dados por consulta e por workgroup](https://docs.aws.amazon.com/athena/latest/ug/workgroups-setting-control-limits-cloudwatch.html)
- [Dicas de desempenho do Athena](https://docs.aws.amazon.com/athena/latest/ug/performance-tuning.html)
- [Considerações e limitações do CTAS](https://docs.aws.amazon.com/athena/latest/ug/ctas-considerations-limitations.html)
- [Particionar dados no Athena](https://docs.aws.amazon.com/athena/latest/ug/partitions.html)
- [Partition projection](https://docs.aws.amazon.com/athena/latest/ug/partition-projection.html)
- [Funções de janela no Athena (Trino)](https://docs.aws.amazon.com/athena/latest/ug/select.html)
- [Views no Athena](https://docs.aws.amazon.com/athena/latest/ug/views.html)
- [Apache Spark no Amazon Athena](https://docs.aws.amazon.com/athena/latest/ug/notebooks-spark.html)
- [Preços do Amazon Athena](https://aws.amazon.com/athena/pricing/)
## Próximo módulo
No **Módulo 04, ETL com Glue e PySpark**, você transforma e carrega dados com jobs do AWS Glue, inclusive a compactação de arquivos pequenos e a escrita de Parquet particionado que o CTAS fez aqui em pequena escala.
