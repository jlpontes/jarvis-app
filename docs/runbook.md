# Runbook: o Jarvis em produção

Há três jeitos de rodar: direto no **PC com Windows**, direto no **Mac** ou no **Docker**, para um servidor Linux. Motivos em
`docs/decisions/0009-pc-com-windows.md` e `docs/decisions/0004-ia-local-e-instalacao-nativa.md`.

## No PC com Windows

**Instalar** (uma vez):

1. Baixe o projeto do GitHub (**Code → Download ZIP**, e extraia; ou `git clone`).
2. Abra o Terminal na pasta do projeto e rode `deploy\windows\jarvis.cmd instalar`. O Windows pede permissão numa janela própria. Se
   faltarem o uv ou o Node, ele instala pelo winget.
3. Escolha a senha: `deploy\windows\jarvis.cmd senha`. Abra **http://localhost:8700**.
4. IA: instale o Ollama (ollama.com/download) e rode `deploy\windows\jarvis.cmd ia gemma4:26b-a4b-it-q4_K_M`. Ele baixa o modelo, liga a conversa e
   mede a velocidade no seu PC. São 18 GB. Se a primeira resposta passar de uns 15 segundos, troque por
   `deploy\windows\jarvis.cmd ia gemma4:12b-it-qat` (7 GB), que cabe quase todo numa placa de 8 GB.
5. **Não deixe o PC dormir:** Configurações → Sistema → Energia → "Quando conectado, suspender após": **Nunca**. A tela pode apagar.

**Trazer os dados do outro computador:** nele, abra Avisos (o sino) → Cópia de segurança e baixe a cópia cifrada. No PC:

```
deploy\windows\jarvis.cmd restaurar C:\caminho\da\copia.jarvis
```

A partir daí, anote só no PC: os dois não se sincronizam.

**No celular:** instale o Tailscale no PC e no celular, com a mesma conta. Em login.tailscale.com/admin/dns, ligue **MagicDNS** e
**HTTPS Certificates**. Depois rode `deploy\windows\jarvis.cmd celular` e abra no celular o endereço que ele mostrar.

| Quero... | `deploy\windows\jarvis.cmd` ... |
|---|---|
| instalar ou atualizar (baixe o projeto de novo antes) | `instalar` |
| trocar a senha | `senha` |
| trocar o modelo de IA e medir a velocidade | `ia nome-do-modelo` |
| mostrar o Google Agenda ou o iCloud | `agenda` |
| cópia cifrada todo dia, num disco externo ou pasta de nuvem | `copia` |
| voltar para um backup | `restaurar` |
| ver o que ele está fazendo | `registro` |
| desligar e ligar | `religar` |
| tirar o início automático (os dados ficam) | `desligar` |

- **Onde fica tudo:** `C:\Users\você\.jarvis-app`. Backups em `Jarvis-backups` e arquivos para ele ler em `Jarvis-entrada`, na sua pasta.
- **Ele volta sozinho:** liga com o PC, antes de alguém entrar, e em até um minuto se cair. São duas tarefas no Agendador: `Jarvis` e
  `Jarvis backup`. O Ollama só abre depois do login: até lá, tudo funciona, menos a conversa.
- **Os avisos na tela** são só do Mac por enquanto.

## No Mac (instalação nativa)

```
navegador ──▶ 127.0.0.1:8700 (br.jarvis.app) ──▶ Ollama 127.0.0.1:11434
                     │        └──▶ ~/.jarvis-app/bin/jarvis-mac (abre apps, volume, bateria)
                     └── ~/.jarvis-app/jarvis.db ◀── br.jarvis.backup (1×/dia) ──▶ ~/Jarvis-backups
```

| Quero... | Comando |
|---|---|
| instalar ou atualizar | `make install` (os dados ficam) |
| trocar a senha | `make senha` |
| mostrar o Google Agenda ou o iCloud | `make agenda` |
| ler os logs | `make install-logs` |
| testar os avisos | `~/.jarvis-app/bin/jarvis avisos testar` |
| desligar | `make uninstall` (os dados ficam) |
| usar pelo terminal | `~/.jarvis-app/bin/jarvis tarefas listar` |
| anotar pelos Atalhos do Mac | crie um atalho com "Solicitar Entrada" e "Executar Script Shell": `~/.jarvis-app/bin/jarvis tarefas anotar "$1"` (passar a entrada como argumento) |
| trazer arquivos | deixe a fatura, o extrato, o holerite ou o backup do GymApp em `~/Jarvis-entrada` |
| backup agora | `~/.jarvis-app/bin/jarvis backup` |
| voltar para um backup | `make restaurar` |
| cópia cifrada, uma vez | no app: Avisos (o sino) → Cópia de segurança |
| cópia cifrada todo dia | `make copia` |
| voltar para uma cópia cifrada | `make restaurar ARQUIVO=~/Downloads/jarvis-....jarvis` |
| trocar o modelo de IA | mude `JARVIS_AI_MODEL` em `~/.jarvis-app/production.env` e rode `make install` |

**Restaurar um backup:** `make restaurar` mostra a lista e pergunta. O estado de antes fica guardado como
`pre-restore-*.db`, e escolher esse arquivo desfaz a restauração. Um backup de versão antiga serve: o
Jarvis atualiza o formato ao subir.

**O que fica guardado em `~/Jarvis-backups`:** um backup por dia nos últimos 14 dias, um por mês para
sempre e um antes de cada atualização. A pasta está **no mesmo Mac**: se o disco quebrar, ela vai junto.
Tenha uma cópia fora dele: a cifrada, abaixo.

**Cópia cifrada (`.jarvis`):** o banco inteiro num arquivo que só abre com a senha escolhida por você. Pode
ficar na nuvem ou num pendrive, e abre em qualquer computador com o Jarvis instalado (`jarvis restore`).

- **Sem a senha não há como abrir.** Guarde-a num gerenciador de senhas, fora deste computador.
- Pelo app, o Jarvis não guarda a senha. Com `make copia`, ela fica em `production.env`, ao lado do banco,
  porque a cópia diária sai sozinha.
- O macOS pode proibir o serviço de gravar em Documentos, na Mesa ou num disco externo. O `make copia` faz
  um teste de verdade e desfaz a mudança se não der.
- A cópia leva os dados, e não a configuração: a senha de entrada e os calendários ficam em `production.env`.

**Mostrar outro calendário** (só leitura):

- *Google Agenda, no computador:* Configurações → escolha a agenda na lateral → Integrar agenda →
  "Endereço secreto em formato iCal". Copie.
- *iCloud:* app Calendário → compartilhar a agenda → Calendário Público → copiar o endereço. Atenção:
  no iCloud, quem tiver o endereço consegue ler.
- Rode `make agenda` e cole. O endereço vale como uma senha: não mande para ninguém. Não use o
  calendário da empresa.

**Problemas comuns**

- **"Não consegui falar com a IA local":** `brew services start ollama`.
- **"O modelo não está instalado":** `ollama pull <modelo>`.
- **A busca não traz o grupo "Parecido":** `ollama pull embeddinggemma` e espere até 10 minutos. O log diz quando ela parou.
- **A primeira resposta demora:** o modelo sai da memória 15 minutos depois do último uso.
- **O microfone não aparece:** falta o modelo de voz em `~/.jarvis-app/models`. Rode `make install`
  de novo, com internet.
- **"O microfone está bloqueado":** libere no navegador (ícone ao lado do endereço) e em Ajustes do
  Sistema → Privacidade e Segurança → Microfone.
- **Voz robótica:** baixe uma voz "Premium" em Ajustes do Sistema → Acessibilidade → Conteúdo Falado
  e escolha no alto-falante da Conversa.
- **Os avisos não aparecem:** em *Ajustes do Sistema → Notificações → Jarvis*, permita os avisos (o
  macOS pergunta na primeira vez) e veja se o Foco não está ligado. Se a lista não tem "Jarvis",
  rode `make install` e depois o teste acima.
- **"Os avisos na tela não estão instalados":** o `jarvis-mac` é antigo ou falta o
  `~/.jarvis-app/Jarvis.app`. Compile o projeto em C++ de novo e rode `make install`.
- **Ele não abre aplicativos:** compile o `jarvis-mac` no projeto em C++
  (`cmake --preset release && cmake --build --preset release`) e rode `make install`.

**No celular:** instale o Tailscale no Mac e no celular, rode `tailscale serve --bg 8700` e mude
`JARVIS_COOKIE_SECURE` para `true` em `production.env`. Ainda não testado na instalação nativa.

# No Docker

Opção A original (ver `docs/decisions/0003-hospedagem-mac-tailscale.md`): o Jarvis roda no
Docker do Mac, publicado só em `127.0.0.1:8000`. O `tailscale serve` leva até o celular, por HTTPS,
somente dentro da sua rede Tailscale.

```
celular ──Tailscale (HTTPS *.ts.net)──▶ Mac: tailscale serve ──▶ 127.0.0.1:8000 ──▶ container jarvis
                                                                                    │ volume jarvis-data (/data)
                                                     container backup (1×/dia) ─────┘ ~/Jarvis-backups (/backups)
```

## Instalação (uma vez só)

1. **Docker Desktop** (docker.com, grátis para uso pessoal). Em *Settings → General*, ligue
   **"Start Docker Desktop when you sign in to your computer"**.
2. **Tailscale** no Mac (tailscale.com/download ou App Store) e no celular. Entre com a mesma conta
   nos dois.
   - Se o comando `tailscale` não existir no terminal: no app da barra de menus, *Settings →
     Install CLI* (ou use `/Applications/Tailscale.app/Contents/MacOS/Tailscale`).
3. No painel do Tailscale (login.tailscale.com/admin/dns), ative **MagicDNS** e **HTTPS Certificates**.
4. **Mac sem dormir na tomada.** Em *Ajustes do Sistema → Bateria → Opções*, ligue "Evitar
   repouso automático no adaptador de energia quando a tela estiver desligada". Num Mac de mesa,
   a opção fica em *Economia de Energia*. A tela pode apagar; o Mac não pode dormir.
5. **Segredos de produção:**
   ```bash
   cp deploy/.env.example deploy/.env
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"   # rode 3 vezes
   ```
   Cole um valor diferente em `JARVIS_PASSWORD`, `JARVIS_API_TOKEN` e `JARVIS_SECRET_KEY`.
   Guarde a senha num gerenciador de senhas. O `deploy/.env` nunca vai para o Git.
6. **Subir e publicar:**
   ```bash
   make deploy                 # constrói a imagem e sobe (jarvis + backup)
   tailscale serve --bg 8000   # HTTPS na rede Tailscale; continua valendo depois de reiniciar
   tailscale serve status      # mostra o endereço: https://<nome-do-mac>.<sua-tailnet>.ts.net
   ```
7. No celular (com o Tailscale ligado), abra esse endereço, faça login e instale o app
   (veja "Instalar no celular" no README).

## Dia a dia

| Quero... | Comando |
|---|---|
| ver se está no ar | `docker compose -f deploy/docker-compose.yml ps` (deve dizer `healthy`) |
| ler os logs | `make logs` (`Ctrl+C` sai) |
| parar | `make stop` |
| subir de novo | `make deploy` |
| atualizar depois de um `git pull` | `make deploy` (reconstrói a imagem; os dados ficam no volume) |
| backup agora | `make backup` |
| restaurar | `make restore FILE=jarvis-AAAA-MM-DD-HHMMSS.db` (ver `deploy/RESTORE.md`) |
| tirar do Tailscale | `tailscale serve --https=443 off` |

Depois de reiniciar o Mac, o Docker Desktop abre no login e os containers voltam sozinhos
(`restart: unless-stopped`). Um `make stop` manual fica valendo até o próximo `make deploy`.

## Onde ficam as coisas

- **Banco:** volume Docker `jarvis_jarvis-data` (dentro da VM do Docker, não no Finder).
- **Backups:** `~/Jarvis-backups` (mude em `JARVIS_BACKUP_HOST_DIR`). Um backup por dia, os dos últimos
  14 dias e um por mês. Também ficam ali os `pre-restore-*.db`, gravados antes de cada restore e nunca
  apagados sozinhos.
- **Desenvolvimento** (`make dev`, `make start`) usa a pasta `JARVIS_DATA_DIR` do `.env` (`~/.jarvis-app-dev`), separada da produção.

## Levar as tarefas do desenvolvimento para a produção (opcional, uma vez)

```bash
cd server && uv run jarvis backup           # grava em ~/.jarvis-app-dev/backups/
cp ~/.jarvis-app-dev/backups/jarvis-*.db ~/Jarvis-backups/   # copie o mais recente
cd .. && make restore FILE=jarvis-AAAA-MM-DD-HHMMSS.db
```

## Problemas comuns

- **O celular não abre o endereço:** o Tailscale do celular está ligado? O Mac está acordado?
  Confira `tailscale serve status` e `make logs`.
- **`make deploy` diz que falta `deploy/.env`:** veja o passo 5.
- **O container reinicia sem parar e o log diz "Recusando subir em produção":** algum segredo em
  `deploy/.env` está vazio, ainda tem o valor de exemplo ou tem menos de 16 caracteres.
- **O login diz "Muitas tentativas":** espere o tempo indicado. Atrás do proxy, todas as tentativas
  parecem vir do mesmo endereço, então o limite vale para todos os aparelhos juntos.
- **Mudar para um servidor 24 h (opção B):** na máquina nova, instale Docker e Tailscale, clone o
  repositório, crie `deploy/.env`, copie o backup mais recente para a pasta de backups e rode
  `make deploy`, depois `make restore FILE=...` e `tailscale serve --bg 8000`.
