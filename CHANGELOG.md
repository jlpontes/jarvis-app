# Histórico de versões

O número segue `MAIOR.MENOR.CORREÇÃO`. Abaixo de 1.0 o projeto ainda está em construção.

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
