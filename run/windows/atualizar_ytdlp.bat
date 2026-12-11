@echo off
color 0B
title Atualizador yt-dlp - Bagre Bot
echo ==============================================
echo        ATUALIZADOR DO YT-DLP: BAGRE BOT      
echo ==============================================
echo.

:: Muda o diretorio de trabalho para a raiz do projeto (dois niveis acima de 'run\windows')
cd /d "%~dp0..\.."

:: Verifica se a Virtual Environment (venv) existe
if not exist "venv\Scripts\python.exe" (
    color 0C
    echo [ERRO] Ambiente virtual ^(venv^) nao encontrado!
    echo Execute primeiro o script "run\windows\install_and_run.bat" para configurar o bot.
    echo.
    pause
    exit /b 1
)

echo [1/2] Verificando versao atual do yt-dlp...
"venv\Scripts\python.exe" -m pip show yt-dlp | findstr /i "Version:"
echo.

echo [2/2] Atualizando yt-dlp para a versao mais recente via pip...
"venv\Scripts\python.exe" -m pip install --upgrade -r requirements-ytdlp.txt
if %errorlevel% neq 0 (
    color 0C
    echo.
    echo [ERRO] Falha ao atualizar o yt-dlp. Verifique sua conexao com a internet!
    echo.
    pause
    exit /b %errorlevel%
)

echo.
color 0A
echo ==============================================
echo [SUCESSO] yt-dlp atualizado com sucesso!
echo Versao instalada:
"venv\Scripts\python.exe" -m pip show yt-dlp | findstr /i "Version:"
echo ==============================================
echo.
pause
exit /b 0
