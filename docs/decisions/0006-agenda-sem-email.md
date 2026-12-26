# 0006: agenda por endereço iCal, e e-mail de fora

**Data:** 2026-12-25

## Decisão

1. A agenda externa entra por endereço iCal assinado, só leitura.
2. O e-mail não entra na 1.0.

## Por quê

Para ler e-mail há dois caminhos. O IMAP pede uma senha de aplicativo, que abre a caixa inteira e
permite recuperar a senha de quase qualquer outra conta. O OAuth do Google pede um projeto próprio na
nuvem deles e uma permissão que eles tratam como restrita. Nos dois, um descuido neste computador
custaria muito mais do que o ganho de ver e-mails no Jarvis.

O endereço iCal dá acesso a uma coisa só, sem escrita, e se troca com um clique.

## Consequências

- Compromissos de calendários assinados não se editam pelo Jarvis.
- O Google leva algumas horas para refletir mudanças no endereço iCal. O que é criado no próprio
  Jarvis aparece na hora.
- Não assinar o calendário da empresa: vale a mesma regra do diário de aprendizado.
