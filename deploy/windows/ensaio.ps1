# Ensaio da instalação num Windows de verdade. Só no GitHub: aqui ele instalaria por cima da sua.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
if (-not $env:GITHUB_ACTIONS) { throw 'Este ensaio só roda no GitHub.' }

# Um usuário com acento e espaço no nome: é onde os programas de Windows mais tropeçam.
$env:USERPROFILE = Join-Path $env:RUNNER_TEMP 'João da Silva'
$env:JARVIS_SEM_VOZ = '1'
New-Item -ItemType Directory -Force $env:USERPROFILE | Out-Null
$raiz = Join-Path $env:USERPROFILE '.jarvis-app'
$comando = Join-Path $PSScriptRoot 'jarvis.cmd'
$endereco = 'http://127.0.0.1:8700'

function Invoke-Jarvis {
  & $comando @args
  if ($LASTEXITCODE -ne 0) { throw "jarvis.cmd $args falhou" }
}
function Assert-Que($certo, $texto) {
  if (-not $certo) { throw "NÃO: $texto" }
  Write-Host "ok: $texto"
}
function Test-NoAr {
  try { (Invoke-RestMethod "$endereco/api/health" -TimeoutSec 2).status -eq 'ok' } catch { $false }
}
function Wait-NoAr($segundos) {
  for ($i = 0; $i -lt $segundos; $i++) { if (Test-NoAr) { return $true }; Start-Sleep 1 }
  return $false
}
# O echo do cmd: o PowerShell 5 põe um caractere invisível na frente do que ele mesmo manda.
function Restore-Copia($resposta, $arquivo) {
  & $env:ComSpec /d /c "echo $resposta| `"$comando`" restaurar `"$arquivo`""
}
function Get-Tarefas { (& "$raiz\bin\jarvis.cmd" tarefas listar) -join "`n" }
function Get-Copias { @(Get-ChildItem "$env:USERPROFILE\Jarvis-backups\*.db") }

try {
  Invoke-Jarvis instalar
  Assert-Que (Test-NoAr) 'no ar depois de instalar'
  Assert-Que ((Invoke-WebRequest "$endereco/" -UseBasicParsing).Content -match '<div id="root"') 'a tela abre'
  Assert-Que ((Get-Copias).Count -ge 1) 'o primeiro backup existe'
  $portas = Get-NetTCPConnection -LocalPort 8700 -State Listen
  Assert-Que (@($portas | Where-Object LocalAddress -ne '127.0.0.1').Count -eq 0) 'fechado para a rede'
  $tarefa = Get-ScheduledTask -TaskName 'Jarvis'
  Assert-Que ("$($tarefa.Principal.LogonType)" -eq 'S4U') 'roda sem ninguém na tela'
  Assert-Que (@($tarefa.Triggers | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_TaskBootTrigger' }).Count -eq 1) 'liga com o PC'

  & "$raiz\bin\jarvis.cmd" tarefas anotar 'Comprar pão às 18h'
  Assert-Que ((Get-Tarefas) -match 'pão') 'anota com acento'

  Get-CimInstance Win32_Process |
    Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*jarvis.api.main:app*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Start-Sleep 2
  Assert-Que (-not (Test-NoAr)) 'caiu, de propósito'
  Assert-Que (Wait-NoAr 90) 'voltou sozinho'

  Invoke-Jarvis instalar
  Assert-Que ((Test-NoAr) -and (Get-Tarefas) -match 'pão') 'instalar de novo guarda os dados'

  Invoke-Jarvis religar
  Assert-Que (Wait-NoAr 30) 'religa'

  # Volta para o primeiro backup, de antes da tarefa.
  $primeira = (Get-Copias | Sort-Object Name)[0].FullName
  Restore-Copia 'nao' $primeira
  Assert-Que ((Wait-NoAr 30) -and (Get-Tarefas) -match 'pão') 'desistir da restauração não muda nada'
  Restore-Copia 'sim' $primeira
  if ($LASTEXITCODE -ne 0) { throw 'a restauração falhou' }
  Assert-Que ((Wait-NoAr 30) -and (Get-Tarefas) -notmatch 'pão') 'a restauração volta no tempo'

  # O caminho de quem não é administrador: abre outra janela, que faz o trabalho e fica aberta.
  $antes = (Get-NetTCPConnection -LocalPort 8700 -State Listen).OwningProcess
  $env:JARVIS_JANELA = '1'
  Invoke-Jarvis religar
  $env:JARVIS_JANELA = $null
  $trocou = $false
  for ($i = 0; $i -lt 40 -and -not $trocou; $i++) {
    Start-Sleep 1
    $agora = (Get-NetTCPConnection -LocalPort 8700 -State Listen -ErrorAction SilentlyContinue).OwningProcess
    $trocou = $agora -and "$agora" -ne "$antes"
  }
  Assert-Que ($trocou -and (Wait-NoAr 30)) 'a janela de administrador faz o que foi pedido'

  # Um Tailscale de mentira: o ensaio não tem uma rede de verdade.
  $falso = Join-Path $env:RUNNER_TEMP 'falso'
  New-Item -ItemType Directory -Force $falso | Out-Null
  Set-Content "$falso\tailscale.cmd" "@echo %*> `"%~dp0pedido.txt`"" -Encoding ascii
  $env:Path = "$falso;$env:Path"
  Set-Content "$falso\ollama.cmd" "@echo %*>> `"%~dp0modelos.txt`"" -Encoding ascii
  Invoke-Jarvis ia gemma4:teste
  Assert-Que (((Get-Content "$falso\modelos.txt") -join ' ') -match 'pull gemma4:teste.*pull embeddinggemma') 'baixa a IA e a busca'
  Assert-Que ([IO.File]::ReadAllText("$raiz\production.env") -match '(?m)^JARVIS_AI_MODEL=gemma4:teste\r?$') 'guarda o modelo escolhido'
  Invoke-Jarvis celular
  Assert-Que ((Get-Content "$falso\pedido.txt") -match 'serve --bg 8700') 'pede ao Tailscale só a porta do Jarvis'
  Assert-Que (Wait-NoAr 30) 'volta depois de ligar o celular'
  $senha = [regex]::Match([IO.File]::ReadAllText("$raiz\production.env"), "JARVIS_PASSWORD='(.+)'").Groups[1].Value
  $corpo = @{ password = $senha } | ConvertTo-Json
  $entrada = Invoke-WebRequest "$endereco/api/login" -Method Post -Body $corpo -ContentType 'application/json' -UseBasicParsing
  Assert-Que ($entrada.Headers['Set-Cookie'] -match 'Secure') 'a entrada só vale por https'

  Invoke-Jarvis desligar
  Start-Sleep 2
  Assert-Que (-not (Test-NoAr)) 'desliga'
  Assert-Que (Test-Path "$raiz\jarvis.db") 'desligar guarda os dados'
} catch {
  Get-Content "$raiz\logs\*.log" -Tail 60 -Encoding UTF8 -ErrorAction SilentlyContinue
  Get-ScheduledTask -TaskName 'Jarvis*' -ErrorAction SilentlyContinue | Get-ScheduledTaskInfo | Format-List
  throw
}
