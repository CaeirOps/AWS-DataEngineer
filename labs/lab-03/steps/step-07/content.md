# Partições no Athena
No Módulo 02, você viu que uma pasta `dt=2026-03-11/` que existe no S3 e não está no catálogo é invisível para as consultas. No Athena, você mantém as partições em dia de quatro jeitos:
| Jeito | Quando usar | Observação |
|---|---|---|
| `MSCK REPAIR TABLE pedidos` | Pastas no formato `chave=valor` e poucas partições novas | Procura no S3 as pastas que faltam e as registra. Em tabelas com muitas partições, é lento |
| `ALTER TABLE pedidos ADD PARTITION (dt = '2026-03-11') LOCATION '...'` | Você conhece o valor e a localização | Não depende do formato das pastas |
| Crawler do Glue ou API `BatchCreatePartition` | Um job ou uma agenda registra a partição | Sem o Athena no caminho (Módulo 02) |
| **Partition projection** | Partições previsíveis, como datas ou números | O Athena **calcula** as partições e dispensa o registro |
## Partition projection
Na tabela com projeção, você descreve como as partições são formadas, e o Athena as calcula em memória em vez de consultar o catálogo:
```sql
CREATE EXTERNAL TABLE pedidos_proj ( ... )
PARTITIONED BY (dt string)
...
LOCATION 's3://<bucket>/pedidos/'
TBLPROPERTIES (
  'projection.enabled'          = 'true',
  'projection.dt.type'          = 'date',
  'projection.dt.range'         = '2026-03-01,NOW',
  'projection.dt.format'        = 'yyyy-MM-dd',
  'storage.location.template'   = 's3://<bucket>/pedidos/dt=${dt}/'
)
```
- Uma pasta nova dentro do intervalo já é consultável, sem `MSCK`, sem crawler e sem `ADD PARTITION`.
- Com milhares de partições, a consulta deixa de esperar a listagem do catálogo, o que a torna mais rápida.
- Os tipos de projeção são `enum`, `integer`, `date` e `injected`. A projeção `injected` exige que a consulta informe o valor da chave.
- Só vale para o **Athena**. Outros motores (Glue ETL, EMR, Redshift Spectrum) continuam dependendo das partições registradas no catálogo.
- Uma projeção `date` com `NOW` no fim do intervalo gera partições até o dia atual, mesmo que a pasta não exista. Essas partições devolvem zero linhas.
> [!EXAM] "Tabela com muitas partições e consultas lentas por causa do catálogo" aponta para **partition projection**. "Registrar uma partição nova sem custo de crawler" aponta para `MSCK REPAIR TABLE`, `ALTER TABLE ADD PARTITION` ou `BatchCreatePartition`.
> [!TIP] Gravar os dados em pastas `chave=valor` (estilo Hive) permite usar `MSCK REPAIR TABLE`. Com outro formato de pasta, use `ADD PARTITION` ou a projeção com `storage.location.template`.
> [!WARNING] A projeção não aparece como partições em `SHOW PARTITIONS` nem no catálogo. Um job do Glue que lê a tabela `pedidos_proj` não enxerga as partições do dia novo.
