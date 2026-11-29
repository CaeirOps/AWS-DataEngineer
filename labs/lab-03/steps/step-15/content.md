# Finalizar o módulo
Clique em **Finalizar Lab** para excluir a stack `workshop-lab-03`. A exclusão leva de 1 a 3 minutos.
## O que é removido
- As **sessões Apache Spark** ainda ativas no workgroup `workshop-lab-03-spark` (a função de preparação as encerra), os notebooks desse workgroup e o grupo de logs `/aws-athena/workshop-lab-03-spark`.
- As **tabelas e views** que você criou no database `workshop_lab_03_anycompany`. Elas não pertencem à stack, mas a função de preparação apaga todas antes de a stack remover o database.
- O **histórico de consultas** e as consultas salvas dos dois workgroups (a exclusão dos workgroups é recursiva).
- O bucket de dados, com todo o conteúdo: pedidos, resultados das consultas, tabelas criadas com CTAS e resultados do Spark.
- O database, os workgroups, a role do Spark, a função Lambda e o grupo de logs criados pela stack.
## O que você precisa remover
Apague os arquivos criados no seu computador na trilha CLI.
> [!WARNING] Se a exclusão da stack falhar, abra a stack no console do CloudFormation e veja o evento `DELETE_FAILED`. O motivo mais comum é uma sessão Spark que ainda está encerrando: espere alguns minutos. Depois de corrigir a causa, clique de novo em **Finalizar Lab**: o CloudFormation chama outra vez a limpeza.
