# 0007: faturas entram por arquivo, sem ligação com o banco

**Data:** 2026-12-26

## Decisão

1. A fatura do cartão entra pelo arquivo que o banco exporta (CSV ou XLSX).
2. O Jarvis não se liga à conta do banco e nunca pede a senha dela.

## Por quê

No Open Finance, quem recebe os dados é uma instituição participante, e não um programa pessoal. O
caminho para uma pessoa é um agregador, como o Pluggy: ela autoriza o banco no site dele e o programa
consulta a API dele. Funciona e é legítimo, mas os extratos passam a morar também nos servidores de
outra empresa, e a chave de acesso vira mais um segredo para guardar neste computador.

A outra forma, entregar a senha do banco a um robô que entra no site, está fora de questão: quebra o
contrato com o banco e deixa a conta inteira na mão de quem achar a senha.

O arquivo dá quase tudo: gasto, categorias e parcelas. O que se perde é a atualização automática.

## Consequências

- Uma vez por mês (ou quando quiser), a pessoa exporta a fatura e traz o arquivo. Trazer de novo a
  mesma fatura só acrescenta o que mudou.
- O arquivo não é guardado: ficam só as linhas dele, no banco de dados local.
- Se um dia a atualização automática valer o preço, ela entra como mais uma origem das mesmas linhas,
  só de leitura e com um ok explícito.

## Complemento (1.0.20)

O extrato da conta corrente entra do mesmo jeito, por arquivo, e agora também em OFX. Tudo o que está
acima vale para ele: nenhuma senha, nenhum acesso à conta, e só as linhas ficam guardadas.
