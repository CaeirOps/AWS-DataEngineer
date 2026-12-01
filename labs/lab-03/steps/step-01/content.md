# Objetivos e cenário
Neste módulo você consulta o data lake da AnyCompany com o **Amazon Athena**. Os arquivos do Amazon S3, catalogados no Módulo 02, viram resultado de SQL sem servidor para administrar. Você paga pelos dados que cada consulta lê, e por isso o formato e a organização dos arquivos mudam a conta.
## O que você vai aprender
| Skill do exame | Tema | Prática |
|---|---|---|
| 3.1.7 | Consultar dados (por exemplo, com o Amazon Athena) | Steps 04 e 06 |
| 2.2.1 | Usar catálogos para consumir dados na origem | Step 04 |
| 2.2.4 | Sincronizar partições com o catálogo | Steps 04 e 08 |
| 2.4.5 | Particionamento, compressão e outras otimizações de dados | Step 06 |
| 3.2.3 | Usar SQL no Athena e no Redshift para consultar dados e criar views | Step 10 |
| 3.2.6 | Agregação, média móvel, agrupamento e pivot | Step 10 |
| 3.2.2 | Verificar e limpar dados (Lambda, Athena, QuickSight, notebooks) | Teoria (step 11) |
| 3.2.1 | Visualizar dados com serviços da AWS (DataBrew, QuickSight) | Teoria (step 11) |
| 3.2.4 | Explorar dados com notebooks Athena que usam Apache Spark | Prática opcional (step 13) |
## O cenário
O time de análise da AnyCompany quer responder perguntas sobre os pedidos das lojas sem pedir um extrato ao time de dados. O problema é o tamanho: cada dia traz dezenas de milhares de pedidos, e a diretoria quer saber **quanto cada consulta custa** antes de liberar o acesso.
O time de dados recebeu cinco pedidos:
1. Criar a tabela de pedidos no catálogo e consultá-la com SQL, em um ambiente que limite o custo de cada consulta.
2. Converter os pedidos para um formato mais barato de consultar e comparar quantos bytes cada formato lê.
3. Fazer o dia novo de pedidos aparecer nas consultas assim que o arquivo chega.
4. Entregar uma view de vendas por loja, com média móvel de receita e uma visão de lojas lado a lado.
5. Mostrar como os mesmos dados são explorados em um notebook Apache Spark (prática opcional).
Todos os dados do módulo são fictícios. Os pedidos têm problemas de qualidade de propósito (valores vazios e identificadores repetidos), e você os encontra no step 11.
> [!COST] O Athena cobra por **TB de dados lidos** pelas consultas, com mínimo de 10 MB por consulta. Neste módulo cada consulta lê poucos megabytes, e o workgroup cancela qualquer consulta que passe de 10 MB. As sessões Apache Spark (prática opcional) cobram por DPU-hora.
