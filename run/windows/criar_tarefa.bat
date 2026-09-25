@echo off
setlocal
color 0B
title Bagre Bot - Agendador de Tarefas (Autoinicio)

echo ==============================================
echo        CONFIGURAR INICIALIZACAO AUTOMATICA    
echo                   BAGRE BOT                   
echo ==============================================
echo.

:: Garante que o diretorio de trabalho seja a pasta do script ('run')
cd /d "%~dp0"

set "TASK_NAME=BagreBot"
set "SCRIPT_PATH=%~dp0q_start.vbs"

:: Verifica se o arquivo q_start.vbs existe
if not exist "%SCRIPT_PATH%" (
    color 0C
    echo [ERRO] O arquivo "q_start.vbs" nao foi encontrado em:
    echo        "%SCRIPT_PATH%"
    echo.
    echo Verifique se os arquivos foram mantidos na mesma pasta.
    echo.
    pause
    exit /b 1
)

:: Verifica se o ambiente virtual (venv) ja foi criado
if not exist "%~dp0..\..\venv\Scripts\pythonw.exe" (
    echo [AVISO] O arquivo "venv\Scripts\pythonw.exe" ainda nao foi detectado.
    echo         Lembre-se de rodar o "run\windows\install_and_run.bat" ao menos uma vez
    echo         para instalar o ambiente e as dependencias do bot.
    echo.
)

:: Verifica permissoes de Administrador (necessario para disparador ONLOGON)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] O Agendador de Tarefas exige privilegios de Administrador
    echo        para registrar tarefas acionadas ao fazer logon.
    echo.
    echo Solicitando elevacao de privilegios [UAC]...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process cmd.exe -ArgumentList '/c \"\"%~f0\"\"' -Verb RunAs"
    exit /b
)

echo [1/1] Criando a tarefa agendada "%TASK_NAME%"...
echo       Acao:       wscript.exe "%SCRIPT_PATH%"
echo       Disparador: Ao fazer logon (ONLOGON)
echo.

schtasks /create /tn "%TASK_NAME%" /tr "wscript.exe \"%SCRIPT_PATH%\"" /sc onlogon /f

if %errorlevel% equ 0 (
    color 0A
    echo.
    echo ==============================================
    echo [OK] Tarefa agendada criada com sucesso!
    echo ==============================================
    echo.
    echo O Bagre Bot sera iniciado automaticamente em segundo plano
    echo toda vez que voce fizer logon no Windows.
    echo.
    echo Informacoes da tarefa:
    echo   - Nome no Agendador: %TASK_NAME%
    echo   - Script executado:  %SCRIPT_PATH%
    echo.
    echo Dica: Se quiser remover a inicializacao automatica no futuro,
    echo execute no prompt de comando:
    echo   schtasks /delete /tn "%TASK_NAME%" /f
) else (
    color 0C
    echo.
    echo ==============================================
    echo [ERRO] Falha ao criar a tarefa agendada.
    echo ==============================================
    echo.
    echo Tente clicar com o botao direito no arquivo "criar_tarefa.bat"
    echo e selecionar "Executar como administrador".
)

echo.
pause
exit /b
