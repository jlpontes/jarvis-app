# 0003: Produção no Mac, em Docker, publicada pelo Tailscale

- **Data:** 2026-11-17
- **Status:** aceita (escolha do João no M3: opção A, Docker Desktop)

## Contexto

O M3 coloca o Jarvis no celular. O plano oferecia três opções:

| Opção | Alcance | Custo | Contra |
|---|---|---|---|
| A. Mac + Tailscale | celular e Mac, privado | grátis | só funciona com o Mac acordado |
| B. Pi/VPS + Tailscale | privado, 24 h | hardware ou alguns dólares/mês | mais uma máquina para manter |
| C. VPS pública + Caddy + domínio | qualquer lugar, sem VPN | VPS + domínio | login exposto na internet |

O PWA exige HTTPS fora de `localhost`, e os dados de finanças (M4) são pessoais.

## Decisão

- **Opção A**: o Jarvis roda no **Docker Desktop** do Mac. A porta é publicada só em `127.0.0.1:8000`,
  e `tailscale serve --bg 8000` dá HTTPS com certificado válido em `*.ts.net`, visível só para
  aparelhos da tailnet do João.
- Banco num **volume nomeado** do Docker (travas de arquivo confiáveis para o SQLite em WAL);
  backups numa **pasta do Mac** (`~/Jarvis-backups`), visível no Finder e no Time Machine.
- Backup diário por um segundo serviço do compose, com a mesma imagem. A cada hora ele confere
  se já existe o backup do dia, o que aguenta o Mac dormindo. São mantidos 14.

## Consequências

- Custo zero e nada exposto na internet.
- O app só responde com o Mac acordado (mitigado pelo ajuste de energia no runbook).
- A mudança para a opção B é quase só reaproveitar: mesma imagem, mesmo compose e mesmo
  `tailscale serve`; os dados vão por um backup e `make restore`.
- O nome do Mac e da tailnet aparecem nos logs públicos de certificados (Certificate
  Transparency), porque o Tailscale emite um certificado real. Não há dados expostos, só o nome.
- Atrás do proxy, a API vê todas as requisições vindo do mesmo endereço, então o limite de
  tentativas de login vale para todos os aparelhos juntos. Para um usuário só, é aceitável.
