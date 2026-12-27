# 0008: o CDI vem do Banco Central, e o saldo vem da pessoa

**Data:** 2026-12-26

## Decisão

1. O Jarvis busca a taxa do CDI na API pública do Banco Central (série 4389), sem cadastro nem chave.
2. O pedido leva só um intervalo de datas. Valores, nomes e quantidades de investimentos não saem daqui.
3. Só há pedido se existir um investimento e faltar a taxa de algum dia. `JARVIS_CDI=false` desliga.
4. O valor de hoje é uma estimativa. O saldo que a pessoa informa sempre vale mais.

## Por quê

Um CDB rende por dia útil, sobre a taxa daquele dia. Com uma taxa média digitada à mão, o erro cresce
sempre que o CDI muda. A série oficial é gratuita e resolve isso sem dar dado nenhum em troca.

Mesmo assim o banco arredonda do seu jeito, e fundo e previdência não seguem uma taxa combinada. Por isso
a conta recomeça a cada saldo informado, e a tela diz o que é estimativa.

## Consequências

- A data de início pedida é a do primeiro movimento. O Banco Central vê o endereço de rede e essa data.
- Sem resposta, o Jarvis usa a última taxa que tem e tenta de novo em uma hora. Dá para digitar a taxa.
- Os feriados bancários nacionais são calculados em código; um feriado novo exige uma atualização.
- O imposto de renda é estimado pela tabela regressiva, do dinheiro mais antigo para o mais novo. O IOF
  dos primeiros 30 dias e o imposto da previdência não são calculados.
- Desde a 1.0.32, o mesmo serviço traz a inflação (IPCA em 12 meses, série 13522), uma vez por mês. O pedido não leva data nenhuma.
