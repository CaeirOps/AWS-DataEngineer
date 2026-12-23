# ADR-0016: Decisões de projeto do Módulo 03 (Athena e SQL analítico)

- **Status:** Aceito
- **Data:** 2026-12-01

## Contexto
O Módulo 03 cobre o Amazon Athena e o SQL analítico. Ele precisa de uma prática que consulte dados no S3 sem gerar custo inesperado, que funcione igual para todos os participantes e que possa ser limpa por completo no teardown (ADR-0011). Consultas do Athena cobram por dado lido, e o resultado de cada consulta é gravado em um local do S3 que, sem controle, fica a cargo de quem consulta.

## Decisão
- **Escopo:** a proposta foi aprovada pelo mantenedor sem cortes. Ficam a teoria de QuickSight e DataBrew, a prática opcional do notebook Spark e todos os steps do roteiro.
- **Workgroup com política imposta:** o workgroup `workshop-lab-03` impõe o local de resultados, a criptografia SSE-S3 e um limite de 10 MB por consulta (o mínimo permitido). Uma consulta que passa do limite é cancelada com `Bytes scanned limit was exceeded`.
- **CTAS:** como o local de resultados é imposto, o CTAS grava em `resultados/tables/<id>/` e recusa `external_location`.
- **Database:** `workshop_lab_03_anycompany`, com underscores, porque o SQL do Athena não aceita hífen em nomes.
- **Dados:** 3 dias de 30.000 pedidos em CSV, com problemas de qualidade de propósito (valor vazio a cada 400 linhas e `id_pedido` repetido a cada 977) para o step 11.
- **Notebook Spark:** prática opcional, com `cost_note`. Tem trilha Console e trilha CLI (`start-session`, `start-calculation-execution`), então não usa `unavailable_paths`. O workgroup Spark `workshop-lab-03-spark` usa uma role própria, com leitura só no bucket e no database do módulo.
- **Limpeza no teardown:** a função de preparação encerra as sessões Spark, apaga notebooks, tabelas e views, o log group do workgroup Spark e esvazia o bucket. Os dois workgroups usam `RecursiveDeleteOption` para apagar o histórico de consultas.
- **Validadores:** só de leitura. Eles consultam o histórico de consultas do workgroup (`ListQueryExecutions` e `BatchGetQueryExecution`), o catálogo e as sessões Spark.

## Alternativas rejeitadas
- Deixar o participante escolher o local de resultados: o custo e a criptografia dependeriam de cada um, e o teardown não saberia o que apagar.
- Workgroup sem limite de dados por consulta: um erro de SQL poderia varrer todo o dado e gerar custo.
- Nome do database com hífen, como nos demais recursos: o SQL do Athena não o aceita sem escape.
- Validar pela saída das consultas: o histórico do workgroup prova o que foi executado sem ler dados.

## Consequências
- O limite de 10 MB exige que os dados do módulo continuem pequenos. Mudar o volume de dados pede rever o limite.
- Os validadores foram testados só com boto3 simulado e ainda não rodaram contra a conta. Os blocos dos `cli.md` e a trilha Console seguem sem teste literal na conta (pendência geral do ADR-0011), registrados na task 19.8.
- O teardown precisa ser testado com uma sessão Spark ativa e um notebook criado fora da stack, e a conferência de que nada sobrou deve cobrir sessões, log group, tabelas, views, bucket e workgroups.
