# Conta de desenvolvimento do workshop

Estes templates são para quem **desenvolve** o workshop com um agente de IA na nuvem (ADR-0015). Quem só usa o laboratório não precisa deles.

| Template | Onde implantar | O que faz |
|---|---|---|
| `scp-conta-de-desenvolvimento.yaml` | Conta de gerenciamento do AWS Organizations | SCP que limita as Regions, proíbe usuários e chaves do IAM e protege a role do agente, o CloudTrail e o budget |
| `role-agente-kiro-web.yaml` | Conta dedicada ao desenvolvimento | Role que o Kiro Web assume e um budget de alerta |

## Passo a passo

1. Crie uma conta nova no AWS Organizations, só para o desenvolvimento, e dê acesso a ela pelo Identity Center. Ative uma trilha do CloudTrail nela.
2. Na conta de gerenciamento, implante a SCP:

   ```bash
   aws cloudformation deploy --region us-east-1 \
     --stack-name workshop-desenvolvimento-scp \
     --template-file infra/desenvolvimento/scp-conta-de-desenvolvimento.yaml \
     --parameter-overrides ContaDeDesenvolvimento=<id-da-conta-de-desenvolvimento>
   ```

3. No Kiro Web, abra **Settings > AWS access > IAM Role** e copie o seu Kiro user ID.
4. Na conta de desenvolvimento, implante a role e o budget:

   ```bash
   aws cloudformation deploy --region us-east-1 \
     --stack-name workshop-desenvolvimento-agente \
     --template-file infra/desenvolvimento/role-agente-kiro-web.yaml \
     --capabilities CAPABILITY_NAMED_IAM \
     --parameter-overrides KiroUserId=<seu-kiro-user-id> EmailDoAlerta=<seu-email>
   ```

5. Copie o output `AgenteRoleArn` e informe no Kiro Web, em **Settings > AWS access > IAM Role**.
6. Em **Settings > Environments > Internet access**, escolha **Common dependencies**.

O e-mail e os IDs são parâmetros do deploy e não ficam no repositório.
