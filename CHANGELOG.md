# Histórico de versões

O número segue `MAIOR.MENOR.CORREÇÃO`.

## 1.0.46 (2026-12-30)

O Jarvis no seu PC.

- **Instala num PC com Windows** com um comando, `deploy\windows\jarvis.cmd instalar`. Atualizar é rodar o mesmo comando, e os dados ficam.
- **Sempre no ar:** ele liga com o PC, antes mesmo de alguém entrar, e volta em até um minuto se cair.
- **A IA num comando:** `jarvis.cmd ia` baixa o modelo, liga a conversa e mede a velocidade no seu PC.
- **O celular num comando:** `jarvis.cmd celular` liga o Tailscale ao Jarvis e passa a exigir https na entrada.
- **Senha, agenda, cópia cifrada e restauração** funcionam igual no Mac e no Windows. A cópia cifrada feita num abre no outro.
- **Consultas mais tolerantes:** "quanto gastei este ano?" funciona também com os modelos de IA que mandam o dia inteiro no lugar do mês.
- **Quanto tempo o seu dinheiro dura** nunca sai da cabeça da IA. Se ela disser um número que não veio da conta, o Jarvis faz a conta e responde.
- **Conferido num Windows de verdade** a cada mudança: instala, derruba, atualiza, restaura e desliga, com acento e espaço no nome do usuário.
- **Ainda só no Mac:** os avisos na tela, abrir aplicativos e o volume.

## 1.0.45 (2026-12-30)

Achar mesmo com outras palavras.

- **Busca pelo sentido.** Procure "noite ruim" e ache "dormi mal". Vale para o diário, as anotações, a memória, as tarefas e as metas. Convites da
  agenda e nomes de lojas ficam de fora.
- **No `⌘K`**, o grupo **Parecido** aparece embaixo do que foi achado pelas palavras.
- **Pela conversa:** "quando foi que eu dormi mal?", "o que eu escrevi sobre momentos felizes?". Se a busca por palavras não acha nada, o Jarvis
  tenta pelo sentido sozinho.
- **Tudo neste computador,** com um modelo pequeno (622 MB) que o `make install` baixa. Ele roda no processador e não disputa a placa de vídeo com a
  conversa. Sem ele, a busca continua por palavras.
- **Apagou, sumiu:** o rastro de um texto apagado sai da busca em até um minuto.

## 1.0.44 (2026-12-30)

Como você evoluiu.

- **Evolução**, em Mais: investimentos, reserva, cada hábito, tarefas concluídas e anotações, em 3, 6 ou 12 meses.
- **Só com o que foi registrado.** Antes do primeiro registro o gráfico fica vazio, em vez de mostrar zero. A semana que ainda não acabou
  aparece mais clara e não entra na média.
- **Estimativa à parte:** nos investimentos, a linha é pontilhada onde há rendimento estimado e cheia onde você informou o saldo.
- **O valor fica escrito em cima do gráfico.** Arraste o dedo, passe o mouse ou use as setas para andar no tempo. **Ver os números** abre a tabela.
- **Cada meta ganhou "No tempo"**, com o alvo tracejado.
- **Pela conversa:** "tenho estudado mais nos últimos meses?", "me mostra a minha evolução no último ano".

## 1.0.43 (2026-12-30)

Aonde você quer chegar.

- **Metas**, em Mais. Uma meta mede uma destas coisas: dinheiro que você junta, um número seu (peso, livros), um hábito somado em horas,
  páginas ou vezes, ou um projeto feito de passos.
- **O progresso sai do que já está no Jarvis:** a reserva, um investimento, os hábitos registrados e as tarefas feitas. O que não está nele,
  você anota: "guardei 300 para a viagem", "estou com 80 kg".
- **Passos são tarefas de verdade.** Aparecem na lista e no plano do dia. Marcar num lugar marca no outro.
- **Quanto por mês para chegar no prazo,** e uma **estimativa** de quando você chega no ritmo dos últimos dias. Ela só aparece com 14 dias de
  dados ou mais, e nunca se mistura com o que é real.
- **Pela conversa:** "quero juntar 5 mil para a viagem até junho", "quais são as minhas metas?". Criar e anotar têm Desfazer. Mudar e
  apagar pedem o seu ok.
- Passou do prazo? A tela mostra a data e quanto falta, sem cobrança.
- **Metas** também é um bloco opcional de Meu dia, em Personalizar, e aparece na busca (`⌘K`).

## 1.0.42 (2026-12-30)

Conversar falando.

- **Fala por frases.** A frase que ele está dizendo fica em destaque na tela, e **Parar** corta na hora. Tocar no microfone também: ele se cala e
  ouve você.
- **Conversa sem tocar na tela** (opcional, em Voz do Jarvis): depois de responder, ele volta a ouvir. Encerra com "só isso", "obrigado", ou
  depois de 8 segundos de silêncio.
- **Respostas faladas mais curtas,** com o número que responde à pergunta. O texto digitado continua como era.
- **Fala como gente:** "R$ 32,50" vira "32 reais e 50 centavos", "14:30" vira "14 e 30" e "07/01" vira "7 de janeiro".
- **"Como foi minha semana?" sem cobrança:** ele conta só o que aconteceu. Antes, os zeros faziam a IA dizer que "os números estão baixos".
- **Aprovar continua sendo com a mão.** Um "sim" falado não confirma nada.

## 1.0.41 (2026-12-30)

A semana inteira, e o que você estuda nela.

- **"Prepara meu plano de estudos"**, para esta semana ou a próxima, com as matérias que você disser ou com as provas, entregas e aulas da
  agenda. São sessões de 50 minutos em horas livres de verdade, uma por dia e cinco por semana no máximo, sempre antes da prova. Um ok marca
  todas como tarefas com hora, e um Desfazer tira todas.
- **"Como foi minha semana?"** agora conta também os gastos, as tarefas concluídas e os treinos, ao lado da semana anterior. O mesmo está na tela
  Revisão. Se a semana ainda não acabou, ele avisa.
- **Nada se perde calado:** se você conta que treinou, estudou ou gastou e a IA só conversa, ele tenta de novo. Se ainda assim não anotar, diz
  que não anotou.
- **A mesma mensagem duas vezes:** em vez de "não consegui", ele explica que já tinha anotado e como dizer que foi mais uma vez.
- **Correção:** pedir um plano pela segunda vez podia mostrar "Não consegui fazer isso" em cima do cartão pronto.
- **"Comprei 2 livros de 40 cada"** vai com a conta feita para a IA: um gasto de R$ 80, e não dois de R$ 40.
- **Segurança:** o título de um convite, num calendário assinado, podia fazer a IA criar uma tarefa ou propor um gasto que você não pediu. Agora
  convites são só leitura para ela, e uma gravação que saia de um deles é recusada.

## 1.0.40 (2026-12-29)

Um ok para o plano inteiro.

- **Marcar este plano.** "Organiza meu dia" agora traz um cartão com o plano. Com um ok, as tarefas ganham hora, com aviso, e os hábitos vão
  para a agenda. Ou marca tudo, ou nada. O que já mudou desde então fica de fora, e ele diz o quê.
- **Um Desfazer para tudo:** cada tarefa volta ao prazo que tinha. O mesmo botão **Marcar o plano** está em Meu dia → Ver o dia todo.
- **Vários cartões, um toque:** Aprovar todos ou Recusar todos. Se algum apaga, o botão diz quantos. Escrever "aprova tudo" também vale; por
  voz, não.
- **O que você aprova e cria algo também se desfaz,** como o que ele cria sozinho.
- **Correção:** às vezes a IA respondia "organiza meu dia" com horários inventados, sem olhar a agenda. Agora essa resposta é recusada antes de
  chegar a você, e ele consulta o plano de verdade.
- **Correção:** "hoje tem aula" às vezes era entendido como falta. Agora só vira falta se você disser que faltou.

## 1.0.39 (2026-12-29)

O Jarvis mostra o que está fazendo.

- **Passo a passo, ao vivo.** Enquanto pensa, ele lista o que já olhou, o que já anotou e o que vai pedir o seu ok. Só aparece o que
  aconteceu de verdade.
- **Parar.** Um toque interrompe na hora, sem esperar a IA. O que já tinha sido feito fica na conversa, com o Desfazer.
- **Olhei a agenda e as tarefas.** Cada resposta diz de onde vieram os dados dela.
- **Bloquear o celular não perde a resposta.** O pedido segue no computador, e a tela o encontra quando você volta. Antes, o texto voltava para
  a caixa, e mandar de novo podia anotar em dobro.
- **Em todos os aparelhos.** O que você pediu no celular aparece em andamento também no computador.

## 1.0.38 (2026-12-29)

Meu dia do seu jeito.

- **Personalizar**, no fim de Meu dia: ponha hábitos, próximos dias, Norte, relembrar, onde o dinheiro foi, seis meses, investimentos ou
  liberdade, na ordem que quiser. Nada disso vem ligado, e a escolha vale em todos os aparelhos.
- **Dinheiro em duas colunas** na tela larga, e só os 8 lançamentos mais novos até você pedir todos.
- **Gráfico que responde:** toque num mês para ver quanto entrou e saiu, e abra aquele mês.
- **Da categoria para os gastos:** tocar numa categoria leva ao que foi gasto nela, mês a mês.

## 1.0.37 (2026-12-29)

Um assistente em volta de tudo.

- **O Jarvis em qualquer tela.** No celular, o botão do meio abre a conversa por cima do que você está vendo. No computador, ela fica ao lado e
  continua lá quando você muda de tela. `/` escreve e `⌘J` fala, de onde estiver.
- **Meu dia, enxuto.** A saudação com o que o dia tem, o Jarvis, um recado por vez, as três próximas coisas e o dinheiro. O resto está em
  **Ver o dia todo**.
- **Três lugares no menu:** Meu dia, Jarvis e Dinheiro. Tarefas, Agenda, Rotina, Memória, Avisos e o resto ficam em **Mais**. Finanças agora se
  chama Dinheiro.
- **Previsão tem cara de previsão:** borda tracejada e número mais leve. O que é real tem borda cheia.
- **Claro ou escuro, à sua escolha,** em Mais → Aparência. Vale para o aparelho em que você escolheu.

## 1.0.36 (2026-12-29)

A fundação da 2.0.

- **Atividade.** No sino → Atividade: tudo o que mudou no Jarvis, quando e por onde (tela, conversa, terminal, atalho ou ele sozinho). Apagar a
  conversa não apaga esse registro. Da memória e do diário aparece só que algo mudou, sem o texto.
- **A conversa não perde o que fez.** Se o computador desligar no meio de uma resposta, na volta ela mostra o que já tinha sido feito, com o
  Desfazer.
- **Sair é sair.** Uma sessão encerrada não volta a valer, e dá para sair de todos os aparelhos de uma vez, se perder o celular.
- **Mais fechado:** o Jarvis recusa pedidos grandes demais antes de ler tudo, e a documentação técnica não abre mais em produção.

## 1.0.35 (2026-12-29)

Faturas que dá para confiar.

- **Conferir com o banco.** Ao trazer um CSV ou Excel, digite o total que o app do banco mostra. A fatura diz se está conferida ou se ainda é
  só a soma do arquivo. O PDF traz o total escrito e se confere sozinho.
- **De onde vem a diferença.** Se não bate, o Jarvis procura a linha que explica: o que ficou do mês anterior, um pagamento, um estorno, uma
  compra que o banco não contou.
- **Parcela esperada que não veio** aparece em Vale atenção, comparando com a fatura do mês anterior.
- **A mesma fatura em PDF e em CSV** não entra mais duas vezes, mesmo com outro nome de cartão.

## 1.0.34 (2026-12-29)

Holerite, fatura e comprovante em PDF.

- **Mande o PDF pelo clipe da Conversa** ou deixe na pasta `Jarvis-entrada`: o Jarvis descobre o que é e abre a tela certa.
- **PDF com senha:** ele pede a senha, usa só para abrir e não a guarda.
- **Fatura em PDF:** compras, parcelas, estornos e vencimento. A soma das linhas é comparada com o total escrito na fatura; se não bate, a
  tela avisa e vale o total escrito.
- **Holerite em PDF ou foto:** em Finanças → Salário → Preencher com o holerite. A IA do computador copia as linhas, o Jarvis confere se elas
  somam o líquido, e você confirma antes de guardar.
- **O extrato da conta em PDF ainda não é lido:** use CSV, Excel ou OFX.

## 1.0.33 (2026-12-29)

Uma cópia do Jarvis que pode ficar fora do computador.

- **Cópia de segurança cifrada.** No sino da tela Hoje → Cópia de segurança, escolha uma senha e salve um arquivo com tudo o que está no
  Jarvis. Sem a senha, ninguém abre. Funciona também no celular.
- **Cópia automática por dia:** `make copia` escolhe a pasta (disco externo ou nuvem pessoal) e testa se dá para gravar nela.
- **Leva o Jarvis para outro computador:** `make restaurar ARQUIVO=...` pede a senha e traz tudo de volta. O estado anterior fica guardado.

## 1.0.32 (2026-12-27)

O salário no cadastro de receita, e a análise dos juros.

- **Salário configurável ao cadastrar uma receita.** Em Lançar → Receita → Configurar, ou em Nova conta fixa → Receita: bruto, horas,
  previdência e descontos, com o líquido calculado enquanto você digita. Também nos Primeiros passos.
- **Um salário só.** Configurar de novo atualiza a receita que já existe, qualquer que seja o nome dela.
- **Juros dos investimentos:** quanto cada um rende por mês, a taxa por ano já sem o imposto, quanto fica acima da inflação e a diferença
  para 100% do CDI. E quanto tudo rendeu em cada um dos últimos 6 meses.
- **Previdência ligada ao salário:** se o desconto do holerite não bate com o aporte cadastrado, um toque acerta.
- **"Semana que vem tô de férias"** usa sempre o modo Viagem, ou o seu modo Férias, se você criar um.
- **Também pela conversa:** "quanto meus investimentos rendem por mês?", "meu CDB tá ganhando da inflação?".

## 1.0.31 (2026-12-27)

Salário: do bruto ao líquido.

- **Nova tela em Finanças → Salário.** Você informa o bruto, as horas do contrato, a previdência privada (em % ou valor fixo) e outros
  descontos. O Jarvis calcula INSS, imposto de renda e quanto deve cair na conta.
- **Horas esperadas e horas feitas, mês a mês.** As horas a mais viram hora extra, com o adicional que você escolher; as de domingo e
  feriado contam em dobro; as horas a menos descontam. Se a empresa usa banco de horas, só o saldo muda.
- **Valor real:** quando o salário cair, anote quanto foi. Ele aparece no lugar da estimativa, com a diferença.
- **Com um toque, o líquido vira a receita fixa** que a previsão das Finanças usa.
- **Também pela conversa:** "meu bruto é 8 mil, 40 horas por semana", "fiz 172 horas em dezembro", "quanto vou receber este mês?".
- **O cartão da conversa mostra porcentagem como porcentagem:** 5% de previdência ou 110% do CDI apareciam como dinheiro.
- **A conversa não mostra mais um cartão de edição vazio**, que daria erro ao aprovar.
- **Quando algo não dá certo, a resposta diz o motivo** ("Falta o salário bruto"), em vez de só pedir outra frase.

## 1.0.30 (2026-12-27)

A fatura mostra quanto você tem a pagar.

- **O número em destaque é o total a pagar,** e não só o gasto. Dinheiro adiantado (limite convertido em saldo, Pix no crédito) também
  se paga, e agora entra na soma.
- **"Corrigir total":** se o banco mostra outro valor, você informa o certo. O gasto não muda.
- **O que ficou do mês anterior aparece à parte,** com a soma dos dois.
- **A previsão de quanto sobra** passou a descontar o dinheiro adiantado na fatura que vai vencer.
- **Em Finanças → Lançar, o botão de ler comprovante aceita a fatura** em CSV, OFX ou Excel. Antes ele só deixava escolher imagem.

## 1.0.29 (2026-12-26)

Um cartão que funciona depois do ok.

- **A prova agora aprova todos os cartões** e reclama se algum der erro.
- **Um hábito novo, um cartão só,** e sem uma meta por semana que você não disse.
- **"Corri 5 km" sem um hábito de corrida:** o Jarvis pergunta se você quer criar um.
- **"Faltei no inglês essa segunda"** acha a segunda que passou.

## 1.0.28 (2026-12-26)

Corrigir o que você acabou de dizer.

- **"Coloquei 500 no CDB" e "na verdade foi 300":** o Jarvis troca o valor do aporte, com o seu ok. Antes ele somava os dois e ainda
  lançava uma receita.
- **Uma correção sem gasto parecido vira pergunta,** e não um lançamento novo.
- **"O que tenho amanhã?" e depois "cancela"** mostra o cartão do compromisso que apareceu.

## 1.0.27 (2026-12-26)

O Jarvis entende melhor a conversa do dia a dia.

- **Criar um hábito conversando:** "quero começar a correr 2x por semana" ou "quero meditar 10 minutos todo dia". Com o seu ok, ele entra
  no modo de todo dia.
- **"Na verdade foi 35" corrige o gasto de antes,** em vez de lançar outro. Se o gasto não existe, nada muda.
- **O total da fatura não vira gasto:** "a fatura veio 1890" somaria de novo as compras dela.
- **"Corri 5 km" não conta como academia:** se você não citou o hábito, vem um cartão.
- **"O dentista mudou pra terça"** marca o novo dia, sem concluir a tarefa de ligar.
- **"Quase paguei", "acho que paguei" e "a internet caiu"** não marcam a conta como paga: na dúvida, vem um cartão.
- **"Furei o treino" e "fiz tudo menos a academia"** não viram treino. "Corri", "meditei", "nadei" e "não fumei" contam no hábito certo.
- **"Aula segunda e quarta" marca os dois dias.** Se a IA esquecer um, o Jarvis percebe.
- **O dia é o que você disse:** se a IA usar outro, vem um cartão.
- **Respostas mais limpas:** sem código, sem falar de "ferramenta" e sem prometer o que não fez.

## 1.0.26 (2026-12-26)

Um pedido, um cartão.

- **Metas por conversa:** "quero ler 20 páginas por dia" e "academia 4 vezes por semana" mudam a meta do hábito, com o seu ok.
  Os modos em que a meta é menor de propósito, como o Caótico, ficam como estão.
- **Pedir de novo não duplica:** se você muda de ideia ou repete um pedido, vale só o cartão mais novo.
- **Com um cartão aberto, a resposta diz que falta o seu ok,** e não que já está pronto.
- **"Não treinei, acordei tarde" não vira treino,** e "paguei a internet?" não marca a conta como paga. Quando a frase não
  deixa claro se já aconteceu, vem um cartão.
- **"Muda o dentista pra amanhã" muda a tarefa que existe,** em vez de criar outra e concluir a antiga.
- **"1 hora e 30 minutos antes" e "2h antes"** são contados certo, e ninguém inventa a hora de um aviso.
- **"Paguei 40 e 15 de gorjeta" são dois valores,** e não R$ 40,15.
- **Procurar gastos ficou mais exato:** "uber" não soma a Uberlândia, e "gastos com uber" procura o Uber.
- **Mudar o seu aporte não apaga o da empresa,** e um limite para "saude" vale para "saúde".

## 1.0.25 (2026-12-26)

Cadastrar a vida conversando.

- **Mudou o valor?** "O Spotify subiu pra 23,90" e "mudei de emprego, agora ganho 6500" corrigem a conta ou o salário, com o
  seu ok. Antes, o salário novo virava uma receita solta.
- **Previdência e aportes:** "ponho 300 por mês e a empresa mais 300, todo dia 5".
- **Aulas de uma vez:** "segunda e quarta cálculo das 19 às 20h40, até 10 de julho" entra direto, sem pedir confirmação.
- **Do jeito que se fala:** "deu 212 e 40", "trinta e dois e cinquenta", "2 livros de 40 cada", "estudei das 14 às 16".
- **Sem adivinhar:** conta sem vencimento faz ele perguntar o dia; "faltei hoje", num dia sem aula, não vira falta em outro; e
  "semana que vem tô de férias" não muda mais o modo de hoje.
- Um limite é sempre de uma categoria: para "iFood", ele oferece a alimentação.
- O cartão de confirmação tem um título curto, escrito para você.

## 1.0.24 (2026-12-26)

O Jarvis entende o que não aconteceu.

- **"Hoje não vou treinar"** e "não consegui estudar" não registram mais nada. Antes, ele às vezes marcava o hábito como feito.
- **"Ainda não paguei a internet"** não marca a conta como paga. "Vou pagar amanhã" vira um lembrete para amanhã.
- **Não diz mais que fez o que não fez:** "cancelado" sem ter cancelado, ou "já apaguei" com o cartão ainda esperando o seu ok.
- **"Cancela o compromisso de amanhã"** funciona sem dizer o nome dele.
- **"Me lembra 1 hora antes"** cria o lembrete na hora certa, sem pedir confirmação.
- "Quanto gasto por mês, em média?" e "por dia?" respondem com a conta pronta.

## 1.0.23 (2026-12-26)

Quanto foi com isso?

- **Pergunte ao Jarvis:** "quanto gastei com iFood este ano?", "quando comprei ração pela última vez?", "qual foi meu maior
  gasto do ano?". A soma é feita pelo servidor, e não pela IA.
- **Procurar gastos,** em Finanças ou no ⌘K: o total com um lugar ou uma categoria, a média, mês a mês e cada lançamento.
- **Uma soma é mais rígida que uma busca:** "mercado" é a categoria, sem o Mercado Livre, e "bar" não conta a barbearia.
- Os estornos do cartão aparecem à parte, fora do total.

## 1.0.22 (2026-12-26)

A fatura avisa o que mudou.

- **Assinatura mais cara:** se uma cobrança que se repete subiu de uma fatura para a outra, o Jarvis mostra de quanto para
  quanto e o que isso dá em um ano.
- **Cobrança repetida?** O mesmo lugar, o mesmo valor e o mesmo dia, a partir de R$ 15: vale conferir. Se o estorno já
  veio, ele não avisa.
- O gráfico de seis meses só aparece quando há algum lançamento.

## 1.0.21 (2026-12-26)

Desfazer com um toque.

- **Desfazer na Conversa:** o Jarvis cria e registra sozinho; se entendeu errado, um toque em "Desfazer" volta atrás. Vale
  para gasto, tarefa, compromisso, falta, hábito, modo do dia, conta fixa, pagamento, aprendizado, memória e investimento.
- **Ou escreva "desfaz"** logo depois da resposta. Pela voz, ele pede o toque.
- **Só o que ele fez, e só se nada mudou:** se você corrigiu, concluiu ou pagou depois, ou se o extrato confirmou o gasto,
  ele não desfaz e explica. O botão some depois de um dia.
- **Extrato:** duas contas com valores iguais no mesmo dia não se confundem, e você pode dizer que uma linha é nova. Fatura
  de qualquer banco ou loja fica de fora; a da Vivo ou da Enel entra.
- A conversa não mostra mais uma consulta como se fosse uma mudança.

## 1.0.20 (2026-12-26)

O extrato da conta.

- **Traga o extrato da conta corrente** (CSV, OFX ou Excel): salário, Pix, boletos e compras no débito entram em
  Finanças de uma vez, com nomes que dá para reconhecer ("Pix para Maria") e a categoria provável.
- **Sem repetir:** o Jarvis reconhece o que você já lançou à mão, a conta fixa que você já marcou como paga e o que veio
  num extrato anterior. Pode trazer períodos que se cruzam.
- **Pagamento de fatura e aplicações ficam de fora,** porque as compras vêm da fatura e o que foi aplicado só mudou de
  lugar. Você confere antes, troca o que quiser, e ele lembra da escolha na próxima vez.
- **O arquivo diz o que é:** pela Conversa, por Faturas ou pela pasta `Jarvis-entrada`, fatura e extrato se separam
  sozinhos. A fatura também aceita OFX.
- **Uma vez por mês,** Hoje lembra de trazer o próximo. Boletos de luz, água, gás e IPTU já vêm com categoria.

## 1.0.19 (2026-12-26)

O mês numa página.

- **Fechamento do mês:** quanto sobrou, o que mudou em relação ao seu normal, onde mais foi (fora as contas fixas), juros
  e multas, quanto você investiu e, ao lado, o que você construiu: hábitos, Norte, treinos, tarefas e aprendizados.
- **Um limite com um toque:** se uma categoria passou bem do normal, o Jarvis sugere um limite para o próximo mês.
- **Nos primeiros dias do mês,** Hoje avisa que o anterior fechou. Também em Finanças, no ⌘K ou perguntando "como foi
  meu mês?".

## 1.0.18 (2026-12-26)

Uma terceira revisão, e mais vinte acertos.

- **Fechar o dia depois da meia-noite** vale para o dia que você estava fechando, e o que você já escreveu não some
  quando o dia vira ou quando um foco começa.
- **Senhas:** o Jarvis recusa guardar mais jeitos de escrever uma senha ou um cartão, e aceita melhor quando você só diz
  onde ela está.
- **Foco:** o plano do dia espera o foco acabar e desconta os minutos dele; "Descartar" depois do fim explica o que
  aconteceu; a rotina se atualiza se o foco terminou em outro aparelho.
- **Plano do dia:** nada depois da hora de dormir, e um hábito cuja hora passou ganha um lugar novo.
- **Agenda:** "quando é a próxima aula?" pula a semana cancelada, e um aniversário pode vir com o ano de nascimento.
- **Sugestões:** lembra do presente "do meu pai" e "do meu irmão"; "à prova d'água" e "prova de ciclismo" não viram
  estudo; a mesma prova na agenda e nas tarefas conta uma vez.
- **Revisão da semana:** olhar outra semana no meio não apaga o rascunho.
- **Pedidos aprovados depois:** mexem no hábito que estava no cartão, mesmo que outro parecido tenha sido criado.

## 1.0.17 (2026-12-26)

A rotina lembra e se encaixa.

- **Lembrete de hábito:** em Rotina > Ajustes, cada hábito pode ter uma hora de aviso. Ou diga "me lembra dos
  suplementos todo dia às 8h". O aviso só chega nos dias em que o hábito está no plano e ainda não foi feito.
- **A semana que encaixa:** se a academia pede 3 vezes e ainda faltam 2 sem hora, o Jarvis acha horários livres,
  espaçados e um por dia, e marca na agenda com um toque. Dá para desfazer.
- **O plano do dia** não encaixa de novo um hábito que já está na agenda.
- **A hora não se perde:** se você disse "me lembra toda segunda às 20h" e a IA esqueceu a hora, o Jarvis percebe e
  pede para ela corrigir antes de criar a tarefa.

## 1.0.16 (2026-12-26)

Foco.

- **Um tempo para uma coisa só:** diga "vou estudar por 50 minutos", ou toque em "Começar um foco" em Hoje. O Jarvis
  conta o tempo, avisa no Mac quando acaba e anota os minutos no hábito sozinho.
- **Parou antes?** "Terminar e anotar" guarda só o que passou. "Descartar" não guarda nada.
- **O tempo aparece no título da aba,** em qualquer tela, e as sugestões esperam o foco acabar.
- **Depois de uma conversa,** todas as telas se atualizam na hora, inclusive contas, faturas e investimentos.

## 1.0.15 (2026-12-26)

Uma segunda revisão, e vinte acertos.

- **Entende mais jeitos de dizer:** "10h30min", "14hs", "3 de fev", "dia 15-03", "dia primeiro", "daqui a duas
  semanas", "de segunda a sexta". "Parcela 3/12" não é mais uma data.
- **Aprovar depois guarda o dia certo:** um gasto dito às 23h50 e aprovado de manhã fica no dia em que você falou. E a
  conta mudada é sempre a que estava no cartão.
- **Contas fixas:** pagar o aluguel de janeiro em 30 de dezembro vale para janeiro. Uma conta que você encerrou não
  volta como sugestão. Um salário que já entrou com outro nome não é oferecido de novo.
- **Faturas:** o estorno acompanha a loja quando você diz que ela não é gasto seu, e as parcelas dela saem da
  previsão. Trazer de novo uma fatura paga não recria o lembrete. "Outros" escolhido por você também é aprendido.
- **Investimentos:** um mês muito bom não vira mais uma projeção enorme, e mudar o dia do aporte não repete nem pula
  um mês.
- **Rotina:** uma aula marcada depois do registro ajusta a meta do dia na hora. Um hábito cuja hora passou ganha outro
  lugar no plano.
- **Desfazer** não passa por cima do que você mudou depois.

## 1.0.14 (2026-12-26)

O Jarvis lembra de você.

- **Memória:** diga "lembra que a minha vaga é a 37" ou "eu calço 42", e ele usa isso nas conversas. Tudo o que ele
  sabe está numa tela, em Rotina > Memória, para corrigir ou apagar. Senhas e cartões ele recusa.
- **Aniversários:** "o aniversário da minha mãe é 12 de março" volta todo ano na agenda. Até 10 dias antes, ele
  oferece um lembrete para o presente ou a mensagem.
- **"Quando é...?"** acha um compromisso pelo nome, em qualquer data.

## 1.0.13 (2026-12-26)

Contas certas nos casos difíceis.

- **O resumo da manhã olha para a frente:** diz as provas e entregas dos próximos 7 dias e quanto dá para gastar por
  dia até o fim do mês.
- **Previsão mais fiel:** o salário cadastrado depois do dia dele conta já neste mês, estorno não vira renda, um
  valor igual a uma conta fixa não conta duas vezes, e fatura atrasada não faz o mês parecer barato. Quando ele supõe
  algo, avisa.
- **Contas fixas que começam no mês que vem** aparecem em Finanças, em vez de parecer que não foram salvas.
- **Faltas:** duas aulas da mesma matéria no mesmo dia são uma falta só. Sem dizer o dia, vale a última aula que já
  aconteceu, pulando feriados.
- **Provas:** "Entrega do sofá", "Avaliação médica" e "Corrigir provas" não viram mais plano de estudo.
- **Primeiros passos:** trocar de passo não apaga o que foi digitado, e turno da noite funciona.
- **Comprovante:** a leitura não passa por cima do que você já escreveu.
- **Calendário parado:** se um calendário assinado falha há mais de um dia, o Jarvis avisa em Hoje.

## 1.0.12 (2026-12-26)

Primeiros passos.

- **Um caminho de poucos minutos** para o Jarvis conhecer você: rotina, renda, contas fixas, aulas, reserva,
  fatura e investimentos. Aparece em Hoje enquanto faltar algo, e fica em Rotina e no ⌘K.
- **A rotina se monta sozinha:** diga os horários e marque o que quer manter. Ele preenche os cinco modos, com o
  mínimo nos dias de aula, de viagem e nos caóticos.
- **Cada passo se marca sozinho** quando o dado existe, mesmo cadastrado por outra tela. O que não usa, pule.

## 1.0.11 (2026-12-26)

Faculdade em dia.

- **Prova chegando:** quando há uma prova ou entrega nos próximos 10 dias, o Jarvis oferece em Hoje separar até
  três blocos de 50 minutos antes dela, em dias espaçados e nas suas horas livres. Um toque cria, outro desfaz.
- **Faltas:** toque na aula do dia e em "Faltei", ou diga "faltei em cálculo ontem". A Agenda mostra quantas você
  tem e quantas ainda pode ter, para 75% de presença. Feriado e aula cancelada não contam.

## 1.0.10 (2026-12-26)

Posso comprar isso?

- **Quanto deve sobrar no mês**, em Finanças: o que entra, menos as contas fixas, o que já saiu, o que você
  costuma gastar no dia a dia e as parcelas já assumidas. Com o valor que dá para gastar por dia.
- **Pergunte antes de comprar**, na tela ou na Conversa ("posso comprar um celular de 2 mil em 10x?"). Ele
  responde se cabe, em que mês aperta e quanto faltaria.
- **Se ainda não cabe, mostra saídas:** em que mês o que sobra paga à vista, e em quantas vezes caberia sem juros.
- **É só previsão:** nada é lançado, e sem saber quanto entra ele não arrisca uma resposta.
- Corrigido: ao desfazer uma tarefa que se repete, a próxima cópia some na hora.
- Corrigido: criar uma conta fixa enquanto Hoje carregava podia dar erro na lista de contas.

## 1.0.9 (2026-12-26)

Comprovante por foto.

- **Mande a foto, confira e salve:** um print do Pix, a nota do mercado ou o papel da maquininha viram um
  lançamento preenchido, com a imagem ao lado. Pelo clipe em Hoje ou na Conversa, colando com ⌘V, arrastando
  para a caixa, ou em Finanças → Lançar → "Ler de um comprovante".
- **A leitura é feita no seu Mac.** A foto não é guardada e não vai para a internet, e nada entra em Finanças
  antes de você tocar em Salvar.
- **Ele prefere deixar vazio a inventar:** o que não aparece na imagem fica em branco e ele avisa. Foto de lado
  é girada sozinha. Pagamento só agendado não entra.
- **Avisa se já existe** um lançamento de mesmo valor nos dias próximos.

## 1.0.8 (2026-12-26)

Hoje mais leve.

- **Tarefas sem sair de Hoje:** anote na caixa embaixo da lista (sem dia, vale hoje) e toque numa tarefa para
  editar ali mesmo.
- **Adiar com um toque:** na folha da tarefa, "Hoje", "Amanhã" e "Sem prazo" já salvam.
- **Desfazer em mais lugares:** salvar ou remover uma tarefa, marcar um aviso pelo plano do dia e dispensar uma
  sugestão. Remover não pede mais confirmação.
- **"Paguei" pergunta antes de repetir:** se já existe um lançamento com o mesmo valor e outro nome ("Smartfit"
  para a conta "Academia"), ele oferece ligar os dois em vez de lançar de novo.
- **Sugestões mais educadas:** o X quer dizer "agora não". "Não sugerir mais" vale de verdade, também no dia
  seguinte. E a sugestão some assim que você resolve o assunto em outro lugar da tela.
- **Fechar o dia** fica recolhido até as 21h, e o Jarvis lembra que você já fechou.
- **No celular:** botões maiores, a data entendida na frente do título, e "Sair" foi para dentro dos Avisos,
  longe do polegar.
- **Se a rede falhar** ao anotar uma tarefa, o texto volta para a caixa.

## 1.0.7 (2026-12-26)

Contas certas. Só correções, achadas numa revisão do que as versões anteriores trouxeram.

- **Dinheiro que podia entrar duas vezes:**
  - a mesma fatura trazida com outro vencimento ou outro nome de cartão agora é recusada, com o motivo;
  - uma conta paga perto da virada do mês é reconhecida: o salário do dia 1º que caiu no dia 30, o aluguel
    do dia 30 pago no dia 2;
  - uma conta cadastrada depois do vencimento enxerga o que você já lançou neste mês;
  - um lugar que volta a ser gasto encontra o lançamento que você já tinha feito.
- **Editar uma conta fixa** não reabre mais os meses já pagos, e o nome antigo continua reconhecido na fatura.
- **Contas de nome parecido** ("Internet" e "Internet celular") não trocam mais de pagamento.
- **Fatura curta com pagamento e estorno** não tem mais os sinais trocados. E um gasto que você anotou como
  "pix" ou "dinheiro" não se confunde com uma compra no cartão.
- **A caixa de tarefas entende mais e erra menos:** "acordar às 6h30", "toda manhã às 8h", "das 9 às 11",
  "segunda, quarta e sexta às 7h", "30/11/26" e "hoje à meia-noite". E deixa em paz o que não é data nem
  hora: "3/4 do livro", "segunda via do boleto", "de 8 em 8 horas".
- **Plano do dia:** uma tarefa cuja hora passou volta a procurar lugar, e a de amanhã não aparece mais duas
  vezes.
- **Desfazer uma sugestão** funciona mesmo que você tenha apagado uma das tarefas.

## 1.0.6 (2026-12-26)

Plano do dia.

- **Como encaixar o dia,** em Hoje: o Jarvis olha a agenda, a rotina e as tarefas e mostra em que hora livre
  cabe cada coisa que falta. É só uma proposta: toque em Avisar para marcar a hora de uma tarefa. Também
  pela Conversa: "organiza meu dia de amanhã".
- **Próxima ficha:** se os seus treinos seguem um ciclo claro (A, B, C, A, B, C), ele diz qual é a próxima.
- **Revisão de domingo mais curta:** um toque mantém o tema da semana, outro começa o texto com o que você
  anotou no diário de aprendizado.
- **Sugestão nova:** trazer o backup do GymApp quando ele passa de dez dias.

## 1.0.5 (2026-12-26)

Entrada sem trabalho.

- **A caixa de tarefas entende a frase:** "pagar o boleto sexta às 10h" vira título, dia e hora. O que ele
  entendeu aparece embaixo antes de você adicionar, e um toque no X deixa o texto como está.
- **Tarefas que voltam:** "levar o lixo toda segunda", "todo dia útil", "todo dia 5", "trocar a lente a cada
  15 dias". Ao concluir, a próxima aparece sozinha. Atrasou? As que passaram não se acumulam.
- **Pasta `Jarvis-entrada`**, na sua pasta de usuário: deixe ali a fatura do cartão, e Hoje oferece conferir.
  O backup do GymApp entra sozinho. Depois de usado, o arquivo vai para a subpasta Lidos; nada é apagado.
- **Pelo terminal ou pelos Atalhos do Mac:** `jarvis tarefas anotar "ligar pro banco amanhã às 9h"`.
- **"Dia 5 de março"** agora é entendido como março, também na Conversa.

## 1.0.4 (2026-12-26)

O dinheiro se reconhece.

- **Conta fixa e fatura se casam:** uma conta que você já marcou como paga não entra de novo quando chega
  na fatura, mesmo com nome ou valor um pouco diferentes. E o que chega na fatura marca a conta como paga.
- **"Cobrada no cartão":** para assinaturas. Elas contam no previsto do mês, mas não pedem "Paguei".
- **Reabrir uma conta** marcada como paga por engano: toque nela e em Reabrir.
- **Categoria automática:** deixe o campo vazio e o Jarvis escolhe, pela última vez no mesmo lugar ou pelo
  nome ("Uber" → transporte).
- **Sugestões novas em Hoje:**
  - "“Smartfit Paulista” é Academia?", quando o valor bate com uma conta em aberto. Confirme uma vez e ele
    reconhece nos próximos meses.
  - Um gasto que se repete há três meses, ou uma assinatura na fatura, pode virar conta fixa.
  - O salário (ou outra receita fixa) que já deveria ter entrado.
  - A próxima fatura que já deve ter saído, investimentos sem novidade há um mês e a reserva desatualizada.

## 1.0.3 (2026-12-26)

O dia se monta sozinho.

- **Sugestões em Hoje:** quando o Jarvis percebe algo, oferece resolver com um toque. Dá para desfazer,
  deixar para depois ou pedir para nunca mais sugerir. Por enquanto ele nota feriados, aulas e viagens na
  agenda, compromissos que caem em feriado e tarefas que ficaram para trás.
- **Modo pela agenda:** um compromisso pode mudar o modo do dia ("Cálculo" → Aula). Acabou o semestre ou
  não teve aula, o dia volta ao normal sozinho. Os feriados nacionais também podem ter um modo.
- **"Não tem neste dia":** numa aula semanal, tire só uma data, sem apagar a série. Na conversa: "terça não
  tem aula".
- **"Agora" conhece a agenda:** mostra "Cálculo até 22:00", e não mais "tempo livre" durante a aula.
- **Fechar o dia com um botão:** os hábitos em aberto viram fichas, e os que você quase sempre faz já vêm
  marcados. Nada é gravado antes do botão, e dá para desfazer.
- Feriados nacionais aparecem na Agenda, calculados aqui, sem internet.

Consertos:

- Um erro num tipo de aviso não cala mais os outros.
- Um compromisso à meia-noite agora avisa, antes da virada do dia.
- Escolher uma hora que já passou não dispara mais um lembrete na mesma hora.
- Trazer o backup do GymApp de novo não desfaz mais uma correção sua no hábito.
- Hoje aberto desde cedo passa a perceber que já é noite.

## 1.0.2 (2026-12-26)

- **Investimentos** (Finanças → Investimentos): diga quanto tem e a quantos % do CDI rende. O Jarvis
  busca o CDI oficial no Banco Central e estima quanto você tem hoje, dia útil por dia útil.
- **O número de verdade manda:** informe o saldo do banco ou quanto rendeu, e o que você colocou ou
  retirou. A conta recomeça dali e mostra quantos % do CDI ele rendeu na prática.
- **Previdência com aporte automático:** a sua parte e a da empresa entram sozinhas, todo mês, e aparecem
  separadas.
- **Projeção** para 1, 5 e 10 anos, se a taxa e os aportes continuarem iguais.
- **Imposto de renda** estimado para quem resgatasse hoje (o IOF dos primeiros 30 dias não entra).
- **Conversa:** "coloquei 200 no CDB", "o CDB está com 1.050", "quanto tenho na previdência?". Investir não
  conta como gasto.
- O único dado que sai do computador é um intervalo de datas: `docs/decisions/0008-cdi-do-banco-central.md`.

## 1.0.1 (2026-12-26)

- **Faturas do cartão:** traga o CSV ou o Excel (.xlsx) que o banco exporta, pela tela Faturas ou pelo
  clipe da Conversa. O Jarvis separa o que é gasto do que é pagamento, dívida anterior e dinheiro
  adiantado, e lança as compras em Finanças sem repetir o que você já tinha lançado.
- **Próximas faturas:** quanto as parcelas já comprometem em cada mês, como previsão.
- **Avisos:** o que vale atenção (atraso, dívida que rolou, parcelamentos novos, categoria acima do limite
  ou do normal) e o que talvez dê para cortar (delivery, assinaturas, muitas compras pequenas).
- **Ele aprende:** corrija a categoria de um lugar uma vez e ela vale para as próximas faturas.
- **Lembrete:** uma tarefa para pagar a fatura no dia do vencimento, se você quiser.
- **Conversa:** "quanto já tenho de parcelas em fevereiro?", "o que dá para cortar na fatura?". Compra
  parcelada lança só a primeira parcela; as outras chegam com a fatura.
- **Logo novo:** uma esfera de luz com um "J". Ela pulsa enquanto o Jarvis pensa.
- Ligação direta com o banco ficou de fora, de propósito: `docs/decisions/0007-faturas-por-arquivo.md`.

## 1.0.0 (2026-12-26)

Revisão geral: o que já existe ficou mais seguro.

- **Backups que contam a história:** um por dia nos últimos 14 dias e um por mês, para sempre. Antes, um
  dia de muitas atualizações podia apagar as semanas anteriores.
- **`make restaurar`:** escolhe um backup numa lista, guarda o estado de agora e volta. Testado com
  backups reais, inclusive o primeiro de todos, da versão 0.1.
- **Navegador mais fechado:** a página só aceita código e dados do próprio Jarvis, e os seus dados não
  ficam no cache.
- **Menos dependências:** saiu o pacote `shadcn`, que trazia uma falha conhecida sem ser usado.
- No celular, o modo do dia que está valendo aparece sempre, mesmo sendo o último da fila.
- README reescrito.

## 0.9.0 (2026-12-26)

- **`⌘K` (no celular, a lupa):** uma caixa para abrir qualquer tela, fazer o que é rápido e procurar em
  tarefas, agenda, finanças, aprendizado e diário, sem se preocupar com acento. O que não é nada disso
  vira um pedido ao Jarvis.
- O que você acha abre no lugar dele: a tarefa, o lançamento no mês certo, a semana da agenda.
- **Hoje em duas colunas** em telas largas: o dia de um lado, o que vem do outro.
- **Sem cobrança:** tarefa atrasada e saldo negativo não aparecem mais em vermelho. Vermelho ficou só
  para apagar e para erro.
- **Mais leve:** cada tela carrega à parte e o servidor compacta o que envia.
- **Conversa:** o Jarvis não diz mais que algo "já está concluído" sem ter conferido.

## 0.8.0 (2026-12-25)

- **Agenda:** compromissos com dia, hora e lugar, uma vez ou toda semana até uma data (as aulas do
  semestre). Pela conversa: "tenho dentista terça às 14h30". O Jarvis avisa 15 minutos antes.
- **Calendários assinados:** Google Agenda e iCloud, só para ler, com `make agenda`.
- A agenda aparece em Hoje, no resumo da manhã e na Revisão da semana.
- **Conversa:** o Jarvis não muda nem apaga um item de que você não falou, e uma hora que ninguém
  disse sai sozinha.
- O e-mail ficou de fora, de propósito: `docs/decisions/0006-agenda-sem-email.md`.

## 0.7.0 (2026-12-25)

- **Diário de aprendizado:** ideias e passo a passo, com assuntos e busca que ignora acento. Pela
  conversa: "aprendi que...", "como é mesmo que eu desfaço um commit?".
- **Relembrar:** o que você aprendeu volta em Hoje depois de 2, 7, 21, 60 e 150 dias, uma nota por
  dia.
- **Sem dados da empresa:** o diário recusa o que parece senha, endereço de rede, e-mail, CPF ou nome
  de arquivo do mainframe, até você conferir.
- A Revisão da semana mostra os aprendizados anotados nela.

## 0.6.0 (2026-12-25)

- **Meta de liberdade:** quantos meses de vida o que você guardou já paga, e o caminho até a meta.
- **Contas fixas:** o que se repete todo mês, pago com um toque ou com "paguei a internet". As que
  vencem em até 3 dias aparecem em Hoje e no resumo da manhã.
- **Limite por categoria:** quanto já foi e quanto resta no mês.
- **Comparações:** gastos contra o mês anterior até o mesmo dia, seis meses lado a lado e a parte da
  renda que ficou.
- **Conversa:** o Jarvis já recebe as tarefas, os hábitos e as contas em aberto junto da mensagem, em
  vez de ter que lembrar de procurar. "Gastei 35", sem dizer com o quê, vira pergunta.
- O que é previsto ou projetado aparece sempre com esse nome, separado do que aconteceu.

## 0.5.0 (2026-12-25)

- **Fechar o dia:** à noite, Hoje pergunta como foi o dia. Uma linha basta e vai para o diário.
- **Revisão da semana:** o que foi mantido, o que aprendi, o modo de cada dia da próxima semana e um
  tema, que fica à vista em Hoje. Aparece no domingo, espera até segunda e guarda o histórico.
- **Treino:** traz o backup JSON do GymApp (Rotina → Treino), só para ler. Trazer de novo não
  duplica. Os treinos podem registrar um hábito sozinhos.
- **Avisos** para fechar o dia e para a revisão de domingo, desligados até você escolher a hora.
- Na conversa: "anota no diário...", "qual foi meu último treino?", "como foi minha semana?".

## 0.4.0 (2026-12-25)

- **Voz:** toque no microfone (ou `⌘J`), fale e pronto. A gravação para sozinha no silêncio, o
  Whisper transcreve no próprio Mac e o Jarvis responde falando.
- Nenhum áudio é gravado nem sai do computador. A fala usa as vozes do próprio aparelho.
- **Só a voz não aprova nada:** um "sim" falado não confirma um cartão; é preciso tocar.
- Voz, velocidade e resposta falada se ajustam no alto-falante da Conversa.
- `make install` baixa o modelo de voz (574 MB) na primeira vez.

## 0.3.0 (2026-12-25)

- **Rotina:** modos do dia (Normal, Aula, Viagem, Caótico, Fim de semana), cada um com horários,
  metas e mínimos próprios. Troca com um toque ou pela conversa: "hoje tem aula".
- **Hábitos** com registro de um toque, em Hoje e na Rotina. Fazer o mínimo do modo mantém o
  hábito; não existe sequência quebrada nem dia vermelho.
- **Semana e semestre:** um modo pode valer em certos dias da semana, sempre ou entre duas datas.
- **Norte:** a meta que dá sentido à rotina, com as horas já investidas nela.
- **Hoje** mostra primeiro o que é agora, o que vem depois e quanto do dia já foi.
- O resumo do dia inclui o modo e os hábitos em aberto.
- Tudo é editável em Rotina → Ajustes; nada pessoal vem no código.
- Depois do login, o app abre em Hoje.

## 0.2.0 (2026-12-25)

- **Hora nas tarefas:** "me lembra às 15h de ligar pro banco", "daqui a 20 minutos...". Na hora, o
  Jarvis avisa na tela do Mac. Se o Mac estava dormindo, avisa ao acordar.
- **Resumo do dia** às 8h: tarefas de hoje, atrasadas e gastos de ontem. A hora muda pela conversa
  ou pelo sino da tela Hoje.
- **Conversa:** "já almocei" não conclui mais uma tarefa sem relação; "quinta gastei 60" usa sempre
  a quinta passada.
- `make install` grava um backup antes de mudar de versão.
- Precisa do `jarvis-mac` 0.2.0.

## 0.1.0 (2026-12-25)

Primeira versão numerada.

- **Conversa** com IA local (Ollama): cria e consulta sozinha; para editar ou apagar, mostra um
  cartão e espera o ok.
- **Finanças:** gastos e receitas, resumo do mês e total por categoria.
- **Hoje:** tarefas atrasadas e do dia, com o saldo do mês.
- **Tarefas:** lista, prazo, prioridade, concluir com desfazer.
- **Mãos no Mac:** abre aplicativos permitidos, muda o volume e mostra a bateria (com o
  `jarvis-mac`, do projeto em C++).
- **Instalação no Mac** com `make install`: inicia sozinho e faz backup todo dia. O Docker
  continua disponível para servidores.
- App instalável (PWA). O acesso pelo celular ainda depende de configurar o Tailscale.
