# Histórico de versões

O número segue `MAIOR.MENOR.CORREÇÃO`. Abaixo de 1.0 o projeto ainda está em construção.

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
