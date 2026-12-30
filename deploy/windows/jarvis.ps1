# O Jarvis instalado neste PC com Windows. Chame pelo jarvis.cmd, que pede a permissão.
param([string]$Comando = 'ajuda', [string]$Alvo = '')
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONUTF8 = '1'

$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$raiz = Join-Path $env:USERPROFILE '.jarvis-app'
$app = Join-Path $raiz 'app'
$python = Join-Path $app 'venv\Scripts\python.exe'
$config = Join-Path $raiz 'production.env'
$porta = if ($env:JARVIS_PORT) { [int]$env:JARVIS_PORT } else { 8700 }
$tarefas = Join-Path $PSScriptRoot 'tarefas.ps1'

function Invoke-Programa {
  # O PowerShell 5 não para quando um programa falha: aqui para.
  $programa, $resto = $args
  & $programa @resto
  if ($LASTEXITCODE -ne 0) { throw "Falhou: $programa $resto" }
}

function Install-Falta($comando, $pacote, $nome) {
  if (Get-Command $comando -ErrorAction SilentlyContinue) { return }
  Write-Host "    Instalando $nome (winget)"
  Invoke-Programa winget install --id $pacote --exact --silent --accept-source-agreements --accept-package-agreements
  $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
    [Environment]::GetEnvironmentVariable('Path', 'User')
  if (-not (Get-Command $comando -ErrorAction SilentlyContinue)) {
    throw "Instalei $nome, mas ele só aparece numa janela nova. Feche esta e rode de novo."
  }
}

function Get-Versao($python) {
  if (-not (Test-Path $python)) { return '' }
  & $python -c "from importlib.metadata import version; print(version('jarvis'))"
}

function Install-Voz {
  # O Whisper roda aqui mesmo. O arquivo (574 MB) é baixado uma vez e conferido.
  $voz = Join-Path $raiz 'models\ggml-large-v3-turbo-q5_0.bin'
  if ((Test-Path $voz) -or $env:JARVIS_SEM_VOZ) { return }
  Write-Host '    Baixando o modelo de voz (574 MB, só na primeira vez)'
  $parte = "$voz.part"
  $endereco = 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin'
  & curl.exe -fL --retry 3 --progress-bar -o $parte $endereco
  $certo = '394221709CD5AD1F40C46E6031CA61BCE88931E6E088C188294C6D5A55FFA7E2'
  if ($LASTEXITCODE -eq 0 -and (Get-FileHash $parte -Algorithm SHA256).Hash -eq $certo) {
    Move-Item $parte $voz
  } else {
    Remove-Item $parte -ErrorAction SilentlyContinue
    Write-Host '    Aviso: o modelo de voz não baixou direito. O resto funciona; rode de novo para tentar.'
  }
}

function New-Configuracao {
  if (Test-Path $config) { return }
  $casa = $env:USERPROFILE.Replace('\', '/')  # o arquivo não aceita a barra do Windows
  $sorte = { & $python -c 'import secrets; print(secrets.token_urlsafe(32))' }
  $linhas = @(
    '# Configuração do Jarvis instalado neste PC. Tem segredos: não compartilhe.'
    'JARVIS_ENV=production'
    "JARVIS_DATA_DIR='$casa/.jarvis-app'"
    "JARVIS_WEB_DIR='$casa/.jarvis-app/app/web'"
    "JARVIS_BACKUP_DIR='$casa/Jarvis-backups'"
    "JARVIS_INBOX_DIR='$casa/Jarvis-entrada'"
    "JARVIS_VOICE_MODEL='$casa/.jarvis-app/models/ggml-large-v3-turbo-q5_0.bin'"
    '# O app abre em http://localhost, sem sair do PC. Com HTTPS (Tailscale), mude para true.'
    'JARVIS_COOKIE_SECURE=false'
    'JARVIS_AI_MODEL='
    "JARVIS_OWNER_NAME=$($env:JARVIS_OWNER_NAME)"
    "JARVIS_PASSWORD='$(& $sorte)'"
    "JARVIS_API_TOKEN='$(& $sorte)'"
    "JARVIS_SECRET_KEY='$(& $sorte)'"
  )
  # Sem a marca (BOM) que o Set-Content do PowerShell 5 põe no começo: ela estragaria a 1ª linha.
  [IO.File]::WriteAllLines($config, [string[]]$linhas, (New-Object Text.UTF8Encoding $false))
  Write-Host "    Criei $config com uma senha sorteada. Escolha a sua com: jarvis.cmd senha"
}

function Install-Jarvis {
  Write-Host '1/5 Conferindo os programas'
  Install-Falta 'uv' 'astral-sh.uv' 'o uv, que cuida do Python'
  Install-Falta 'npm' 'OpenJS.NodeJS' 'o Node, que monta a tela'
  foreach ($pasta in "$raiz\bin", "$raiz\logs", "$raiz\models", $app, "$env:USERPROFILE\Jarvis-entrada") {
    New-Item -ItemType Directory -Force $pasta | Out-Null
  }

  Write-Host '2/5 Montando a versão nova (a atual continua no ar)'
  $obra = Join-Path $env:TEMP "jarvis-$PID"
  New-Item -ItemType Directory $obra | Out-Null
  try {
    Push-Location (Join-Path $repo 'web')
    try { Invoke-Programa npm ci --no-audit --no-fund --loglevel=error; Invoke-Programa npm run build | Out-Null }
    finally { Pop-Location }
    Push-Location (Join-Path $repo 'server')
    try {
      Invoke-Programa uv export --quiet --frozen --no-dev --extra voz --no-emit-project -o "$obra\requirements.txt"
      Invoke-Programa uv build --quiet --wheel -o $obra
    } finally { Pop-Location }
    $versaoPython = (Get-Content (Join-Path $repo 'server\.python-version')).Trim()
    # Ensaio numa pasta à parte: se algo não baixar, o Jarvis em uso nem percebe.
    Invoke-Programa uv venv --quiet --python $versaoPython "$obra\ensaio"
    $roda = (Get-ChildItem "$obra\*.whl")[0].FullName
    Invoke-Programa uv pip install --quiet --python "$obra\ensaio\Scripts\python.exe" -r "$obra\requirements.txt" $roda
    $nova = Get-Versao "$obra\ensaio\Scripts\python.exe"

    Write-Host '3/5 Trocando a versão'
    $antiga = Get-Versao $python
    if ((Test-Path "$raiz\jarvis.db") -and $antiga -ne $nova) {
      Write-Host "    Atualizando de $antiga para $nova"
      Invoke-Programa "$raiz\bin\jarvis.cmd" backup
    }
    & $tarefas stop
    Invoke-Programa uv venv --quiet --clear --python $versaoPython "$app\venv"
    Invoke-Programa uv pip install --quiet --python $python -r "$obra\requirements.txt" $roda
    if (Test-Path "$app\web") { Remove-Item -Recurse -Force "$app\web" }
    Copy-Item -Recurse (Join-Path $repo 'web\dist') "$app\web"
  } finally { Remove-Item -Recurse -Force $obra -ErrorAction SilentlyContinue }

  # O comando `jarvis` da versão instalada (backup, restore, tarefas...).
  Set-Content -Path "$raiz\bin\jarvis.cmd" -Encoding ascii -Value @(
    '@echo off'
    'set "PYTHONUTF8=1"'
    'set "JARVIS_ENV_FILE=%~dp0..\production.env"'
    '"%~dp0..\app\venv\Scripts\python.exe" -m jarvis.cli %*'
  )

  Write-Host '4/5 Conferindo a configuração'
  New-Configuracao
  Install-Voz

  Write-Host '5/5 Ligando o início automático'
  & $tarefas install $porta
  for ($i = 0; $i -lt 60; $i++) {
    try {
      $saude = Invoke-RestMethod "http://127.0.0.1:$porta/api/health" -TimeoutSec 2
      Invoke-Programa "$raiz\bin\jarvis.cmd" backup --daily
      Write-Host "Pronto: Jarvis $($saude.version) em http://localhost:$porta"
      return
    } catch [Net.WebException], [InvalidOperationException] { Start-Sleep -Milliseconds 500 }
  }
  Get-Content "$raiz\logs\jarvis.log" -Tail 20 -Encoding UTF8 -ErrorAction SilentlyContinue
  throw 'O Jarvis não respondeu. Acima, o fim do registro dele.'
}

function Set-Configuracao($nome, $valor) {
  if (-not (Test-Path $config)) { throw 'O Jarvis ainda não está instalado. Rode: jarvis.cmd instalar' }
  $texto = [IO.File]::ReadAllText($config) -replace "(?m)^$nome=[^\r\n]*", "$nome=$valor"
  [IO.File]::WriteAllText($config, $texto, (New-Object Text.UTF8Encoding $false))
}

function Measure-IA($modelo) {
  # Um texto longo antes da pergunta, como na conversa de verdade: ler também leva tempo.
  $pedido = @{
    model = $modelo; stream = $false; think = $false
    prompt = ('O rato roeu a roupa do rei de Roma. ' * 500) + 'Conte uma história curta.'
    options = @{ num_ctx = 16384; num_predict = 200 }
  } | ConvertTo-Json
  $corpo = [Text.Encoding]::UTF8.GetBytes($pedido)
  $r = Invoke-RestMethod 'http://127.0.0.1:11434/api/generate' -Method Post -Body $corpo -ContentType 'application/json' -TimeoutSec 600
  $le = $r.prompt_eval_count / ($r.prompt_eval_duration / 1e9)
  $escreve = $r.eval_count / ($r.eval_duration / 1e9)
  Write-Host ('Velocidade neste PC: lê {0:N0} e escreve {1:N0} tokens por segundo.' -f $le, $escreve)
  # A conversa manda uns 10 mil tokens de instruções. O Ollama guarda a leitura para a próxima.
  Write-Host ('Estimativa: a primeira resposta leva uns {0:N0} s; as seguintes, uns {1:N0} s.' -f (10000 / $le + 80 / $escreve), (500 / $le + 80 / $escreve))
}

function Select-IA($modelo) {
  if ($modelo -notmatch '^[\w.:/-]+$') { throw 'Diga qual modelo. Exemplo: jarvis.cmd ia gemma4:26b-a4b-it-q4_K_M' }
  if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    throw 'Falta o Ollama. Instale de ollama.com/download e rode de novo.'
  }
  foreach ($nome in $modelo, 'embeddinggemma') { Invoke-Programa ollama pull $nome }
  Set-Configuracao 'JARVIS_AI_MODEL' $modelo
  & $tarefas restart
  Write-Host "Pronto: o Jarvis conversa com o $modelo. Medindo a velocidade..."
  try { Measure-IA $modelo } catch { Write-Host "    Aviso: não consegui medir. $($_.Exception.Message)" }
}

function Connect-Celular {
  if (-not (Get-Command tailscale -ErrorAction SilentlyContinue)) {
    throw 'Falta o Tailscale. Instale de tailscale.com/download, entre na sua conta e rode de novo.'
  }
  # Só quem está na sua rede Tailscale alcança. Nada fica aberto na internet nem no Wi-Fi.
  Invoke-Programa tailscale serve --bg $porta
  # Pelo celular o endereço é https: o cookie de entrada passa a exigir isso.
  Set-Configuracao 'JARVIS_COOKIE_SECURE' 'true'
  & $tarefas restart
  Write-Host 'Pronto. No celular, com o Tailscale ligado, abra o endereço https acima e entre com a sua senha.'
}

function Invoke-Ajudante($nome) {
  if (-not (Test-Path $python)) { throw 'O Jarvis ainda não está instalado. Rode: jarvis.cmd instalar' }
  $resto = @($args | Where-Object { $_ })
  & $python (Join-Path $repo "deploy\local\$nome.py") @resto
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

try {
  switch ($Comando) {
    'instalar' { Install-Jarvis }
    'senha' { Invoke-Ajudante 'set_password' }
    'agenda' { Invoke-Ajudante 'set_calendar' }
    'copia' { Invoke-Ajudante 'set_copy' }
    'restaurar' { Invoke-Ajudante 'restore' $Alvo }
    'ia' { Select-IA $Alvo }
    'celular' { Connect-Celular }
    'religar' { & $tarefas restart; Write-Host 'Religado.' }
    'desligar' {
      & $tarefas uninstall
      Write-Host "Serviços desligados. Seus dados continuam em $raiz."
    }
    'registro' { Get-Content "$raiz\logs\jarvis.log" -Tail 100 -Wait -Encoding UTF8 }
    default {
      Write-Host @'
O Jarvis neste PC. Uso: deploy\windows\jarvis.cmd COMANDO

  instalar    instala ou atualiza (os dados ficam)
  senha       escolhe a senha
  agenda      assina um calendário, só leitura
  ia          escolhe o modelo da conversa e mede a velocidade dele aqui
  celular     abre o Jarvis para o seu celular, pelo Tailscale
  copia       liga a cópia cifrada diária
  restaurar   volta para um backup, ou para o arquivo que vier depois
  religar     desliga e liga
  registro    mostra o que ele está fazendo (Ctrl+C sai)
  desligar    tira o início automático (os dados ficam)
'@
    }
  }
} catch {
  Write-Host "Erro: $($_.Exception.Message)" -ForegroundColor Yellow
  exit 1
}
