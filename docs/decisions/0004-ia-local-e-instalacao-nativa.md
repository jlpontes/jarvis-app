# 0004: IA local, mãos em C++ e instalação sem Docker

- **Data:** 2026-12-25
- **Status:** aceita. Substitui a parte "Docker Desktop" da 0003 no Mac.

## Contexto

A versão 0.1.0 junta conversa com IA, finanças e tarefas. Os dados são pessoais e o Mac tem 36 GB
de memória. O plano original previa a API do Claude e uma caixa de captura com regras fixas.

## Decisão

### 1. IA local, com o Ollama

Nada do que se escreve na conversa sai do computador, e não há custo por mensagem. Em troca, o
modelo é mais fraco que um modelo grande na nuvem. Por isso **a IA sugere e regras em código
conferem**:

| Risco | Regra |
|---|---|
| editar ou apagar errado | toda ação nasce com `needs_ok=True`: a IA só propõe, a pessoa aprova |
| inventar ou trocar um valor | valor que não está na mensagem vira proposta |
| errar a conta de "sexta" ou "dia 5" | as datas são calculadas em `assistant/dates.py` e vão prontas |
| lançar gasto no futuro | recusado; a IA corrige ou pergunta |
| dizer que fez sem ter feito | `false_claim`: tem uma chance de corrigir; depois a tela diz que nada mudou |
| repetir sem parar | limites de tamanho da resposta, de rodadas, de ações e de tempo |

A tela mostra o que foi executado de verdade, vindo do servidor, e não o que a IA diz.

**Modelo:** `gemma4:26b`. A prova `server/scripts/eval_assistant.py` tem 37 frases e confere o que
mudou no banco. Com as regras prontas o Gemma acertou 37 de 37 em duas rodadas (cerca de 1 s por
resposta). O `qwen3.6:35b` fez 34 de 37 numa versão um pouco anterior das regras, e nas primeiras
rodadas dizia "marquei como feito" sem ter feito. As regras foram ajustadas olhando para essas
frases, então o acerto no uso real deve ser menor. Frase que falhar no dia a dia entra na prova.

### 2. As mãos no Mac são o Jarvis em C++

O programa `jarvis-mac` recebe um `Command` em JSON e devolve um `Response`. Ele abre só
aplicativos de uma lista fixa, sem passar por um shell. A IA nunca escreve comandos.

### 3. Instalação nativa, com o launchd

Dentro do Docker não há como abrir aplicativos do Mac. O `make install` copia o app para
`~/.jarvis-app` e o liga ao início da sessão, só em `127.0.0.1:8700`. O Docker continua no
repositório para um servidor sempre ligado; lá, o módulo `mac` some sozinho.

### 4. Sem caixa de captura com regras

O `POST /api/command` do plano saiu: a conversa faz esse papel.

## De onde vieram as ideias

Nenhum código foi copiado. Estes projetos serviram de referência:

| Projeto | Licença | Ideia aproveitada |
|---|---|---|
| [agent-inbox](https://github.com/langchain-ai/agent-inbox) | MIT | cartões para aprovar ou recusar |
| [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) | Apache 2.0 | assistente local que mede os próprios modelos |
| [leon](https://github.com/leon-ai/leon) | MIT | habilidades como módulos |
| [khoj](https://github.com/khoj-ai/khoj) | AGPL 3.0 | só inspiração de uso |
| [OHF intents](https://github.com/OHF-Voice/intents) | CC BY 4.0 | variações de frases em português |

## Consequências

- O modelo ocupa cerca de 16 GB em disco e até 28 GB de memória enquanto responde. Ele é liberado
  15 minutos depois do último uso.
- Só responde com o Mac ligado.
- O acesso pelo celular depende do Tailscale, que ainda não foi instalado.
