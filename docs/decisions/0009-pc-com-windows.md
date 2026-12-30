# 0009: o Jarvis oficial num PC com Windows, sem Docker

**Data:** 2026-12-30

## Decisão

1. O Jarvis roda direto no Windows, num PC sempre ligado, com a mesma organização do Mac (`~/.jarvis-app`).
2. Quem o mantém de pé é o **Agendador de Tarefas**: ele liga com o PC, sem esperar alguém entrar, e volta em até um minuto se cair.
3. O celular chega pelo Tailscale. A porta 8700 continua fechada até para o Wi-Fi de casa.
4. A cada mudança, o GitHub instala, derruba, atualiza, restaura e desliga o Jarvis num Windows de verdade.

## Por quê

| Opção | A favor | Contra |
|---|---|---|
| **Direto no Windows** | leve, volta sozinho antes do login, voz funciona | um instalador a mais para manter |
| Docker Desktop | a imagem já existe | só abre depois do login; reserva memória que a IA precisa; sem voz |
| WSL2 | usa quase tudo do Linux | mais uma camada para dar defeito e para restaurar |

A memória pesou: a IA divide 8 GB de vídeo e 32 GB de RAM com o resto do PC.

## Consequências

- O instalador pede permissão de administrador, porque registra tarefas do sistema. O Jarvis em si roda como uma pessoa comum.
- Os avisos na tela são só do Mac. No PC, eles ficam no app até os avisos no celular chegarem.
- O Mac de reserva, com cópia recente, é o passo seguinte. Até lá, só um dos dois deve receber anotações.
