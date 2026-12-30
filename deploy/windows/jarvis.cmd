@echo off
rem O Jarvis neste PC. Sem nada depois, mostra a ajuda. Os comandos que mexem nos servicos
rem do Windows pedem permissao numa janela propria.
setlocal
set "SCRIPT=%~dp0jarvis.ps1"
set "PS=powershell -NoProfile -ExecutionPolicy Bypass"
rem JARVIS_JANELA serve ao ensaio, que ja roda como administrador e precisa testar esse caminho.
if defined JARVIS_JANELA goto janela
net session >nul 2>&1
if %errorlevel%==0 goto aqui
if "%~1"=="" goto aqui
if /i "%~1"=="ajuda" goto aqui
if /i "%~1"=="registro" goto aqui
:janela
rem A janela nova abre em outra pasta: o caminho de um arquivo vai inteiro.
set "ALVO=%~2"
if /i "%~1"=="restaurar" if not "%~2"=="" set "ALVO=%~f2"
rem Janela de administrador, que fica aberta no fim para dar tempo de ler.
%PS% -Command "$a = '-NoProfile -NoExit -ExecutionPolicy Bypass -File \"' + $env:SCRIPT + '\" %~1'; if ($env:ALVO) { $a += ' \"' + $env:ALVO + '\"' }; Start-Process powershell -Verb RunAs -ArgumentList $a"
exit /b %errorlevel%
:aqui
%PS% -File "%SCRIPT%" %*
exit /b %errorlevel%
