# Athena, workgroups e o catálogo
O **Amazon Athena** é um serviço de consulta interativo e **sem servidor**. Você escreve SQL, ele lê os arquivos direto do Amazon S3 e devolve o resultado. Não há cluster para criar, dimensionar ou desligar.
## Como uma consulta chega aos dados
![Athena consulta o S3 usando o Glue Data Catalog](assets/athena-arquitetura.svg)
1. Você envia o SQL a um **workgroup**.
2. O Athena consulta o **Glue Data Catalog** para saber onde estão os arquivos, quais são as colunas e quais partições existem.
3. O motor lê os arquivos do S3 e processa a consulta.
4. O resultado é gravado como um arquivo no **local de resultados** (um prefixo do S3), e o console ou a API o lê dali.
A tabela do Athena **não guarda dados**. Ela é uma entrada do catálogo que aponta para um prefixo do S3 e descreve como ler os bytes. Apagar uma tabela externa não apaga os arquivos.
## Criar uma tabela
Uma tabela externa sobre os pedidos em CSV, com a partição `dt`, fica assim:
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
- `EXTERNAL` indica que o Athena não é dono dos dados.
- `PARTITIONED BY` declara a chave de partição. Ela **não** aparece na lista de colunas, e o arquivo também não deve repeti-la.
- `ROW FORMAT` e `STORED AS` definem a *SerDe* que lê as linhas. `skip.header.line.count` ignora o cabeçalho do CSV.
Há três jeitos de criar a mesma tabela no catálogo: escrever o `CREATE TABLE` (como acima), rodar um **crawler** do Glue (Módulo 02) ou usar o assistente do console. Todos gravam no mesmo Glue Data Catalog, e os outros serviços enxergam a tabela.
## Workgroups
Um **workgroup** separa quem consulta e aplica regras a todas as consultas dele:
| Controle | O que faz |
|---|---|
| Local de resultados | Onde os resultados são gravados. Com **override** (imposição), a configuração do workgroup vale mesmo que o cliente envie outra |
| Criptografia dos resultados | SSE-S3, SSE-KMS ou CSE-KMS |
| Limite por consulta | Cancela a consulta que ler mais bytes que o limite (mínimo de 10 MB) |
| Limite por workgroup | Alarme ou ação quando o total lido em um período passa de um valor |
| Métricas no CloudWatch | Consultas, bytes lidos e tempo por workgroup |
| Versão do engine | Escolhe a versão do motor |
Com workgroups por time ou por finalidade (por exemplo, analistas e relatórios automáticos), você controla custo e acesso com políticas do IAM por workgroup.
> [!EXAM] "Limitar o custo das consultas de um time no Athena" aponta para **workgroup** com limite de dados por consulta, e não para uma regra no código do usuário. "Impedir que usuários gravem resultados em outro bucket" aponta para a **imposição das configurações do workgroup**.
## Outras formas de consultar
- **Consulta federada:** conectores (funções Lambda) deixam o Athena consultar fontes fora do S3, como bancos relacionais e DynamoDB, e juntar o resultado com tabelas do S3. A função Lambda também é cobrada.
- **Reutilização do resultado:** uma consulta repetida pode reaproveitar o resultado anterior dentro de um prazo e não lê os dados de novo.
- **`CREATE TABLE AS SELECT` (CTAS) e `UNLOAD`:** gravam o resultado de uma consulta como novos arquivos no S3, em outro formato ou organização.
> [!TIP] Antes de rodar uma consulta nova em uma tabela grande, limite as colunas e filtre pela partição. O custo vem dos bytes lidos, não do tamanho do resultado.
> [!WARNING] Consultas canceladas são cobradas pelos bytes lidos até o cancelamento. Consultas que falham e comandos DDL (`CREATE`, `ALTER`, `DROP`, `MSCK REPAIR`) não são cobrados.
