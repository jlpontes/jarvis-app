# Os serviços do Jarvis no Agendador de Tarefas do Windows. Uso interno do jarvis.cmd.
#
#   Jarvis         a API com o app web, só em 127.0.0.1. Liga com o PC, mesmo sem ninguém entrar.
#   Jarvis backup  confere a cada hora se já existe o backup de hoje.
param(
  [Parameter(Mandatory)][ValidateSet('install', 'uninstall', 'stop', 'start', 'restart', 'backup')]
  [string]$Acao,
  [int]$Porta = 8700
)
$ErrorActionPreference = 'Stop'
$raiz = Join-Path $env:USERPROFILE '.jarvis-app'
$app, $copia = 'Jarvis', 'Jarvis backup'

function Get-Servidor {
  # Só o Jarvis instalado: o de desenvolvimento usa outra porta.
  $servir = Join-Path $raiz 'bin\servir.cmd'
  if (-not (Test-Path $servir)) { return }
  $achado = Select-String -Path $servir -Pattern '--port (\d+)' | Select-Object -First 1
  if (-not $achado) { return }
  $final = "jarvis.api.main:app*--port $($achado.Matches[0].Groups[1].Value)*"
  Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like "*$final" }
}

function Stop-Tudo {
  foreach ($nome in $app, $copia) {
    if (Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue) {
      # Desativar antes de parar: senão a volta automática religa no meio do trabalho.
      Disable-ScheduledTask -TaskName $nome | Out-Null
      Stop-ScheduledTask -TaskName $nome
    }
  }
  for ($i = 0; $i -lt 50; $i++) {
    $vivos = @(Get-Servidor)
    if ($vivos.Count -eq 0) { return }
    $vivos | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Milliseconds 200
  }
  throw 'O Jarvis não parou.'
}

function Start-Tudo {
  foreach ($nome in $app, $copia) {
    Enable-ScheduledTask -TaskName $nome | Out-Null
    Start-ScheduledTask -TaskName $nome
  }
}

function Install-Tarefa($nome, $programa, $argumentos, $cada) {
  $acao = New-ScheduledTaskAction -Execute $programa -Argument $argumentos -WorkingDirectory $raiz
  # A repetição também é a volta automática: se ele já está rodando, a nova chamada é ignorada.
  $gatilhos = @(
    (New-ScheduledTaskTrigger -AtStartup),
    (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes $cada))
  )
  # S4U: roda como você, sem guardar a senha do Windows e sem precisar de alguém na tela.
  $eu = [Security.Principal.WindowsIdentity]::GetCurrent().Name
  $quem = New-ScheduledTaskPrincipal -UserId $eu -LogonType S4U -RunLevel Limited
  $regras = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
  Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilhos -Principal $quem `
    -Settings $regras -Force | Out-Null
}

switch ($Acao) {
  'install' {
    $servir = Join-Path $raiz 'bin\servir.cmd'
    $jarvis = Join-Path $raiz 'bin\jarvis.cmd'
    # %~dp0 é a pasta do próprio arquivo: assim um acento no nome do usuário não atrapalha.
    Set-Content -Path $servir -Encoding ascii -Value @(
      '@echo off'
      'set "PYTHONUTF8=1"'
      'set "JARVIS_ENV_FILE=%~dp0..\production.env"'
      ('"%~dp0..\app\venv\Scripts\python.exe" -m uvicorn jarvis.api.main:app' +
        " --host 127.0.0.1 --port $Porta >> `"%~dp0..\logs\jarvis.log`" 2>&1")
    )
    Stop-Tudo
    Install-Tarefa $app $env:ComSpec "/d /c `"`"$servir`"`"" 1
    Install-Tarefa $copia $env:ComSpec "/d /c `"`"$jarvis`" backup --daily >> `"$raiz\logs\backup.log`" 2>&1`"" 60
    Start-Tudo
  }
  'uninstall' {
    Stop-Tudo
    foreach ($nome in $app, $copia) {
      Unregister-ScheduledTask -TaskName $nome -Confirm:$false -ErrorAction SilentlyContinue
    }
  }
  'stop' { Stop-Tudo }
  'start' { Start-Tudo }
  'restart' { Stop-Tudo; Start-Tudo }
  'backup' { Start-ScheduledTask -TaskName $copia }
}
