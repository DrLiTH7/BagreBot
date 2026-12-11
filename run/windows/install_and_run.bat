@echo off
color 0B
title Bagre Bot Installer ^& Runner
echo ==============================================
echo        INSTALADOR E INICIADOR: BAGRE BOT      
echo ==============================================
echo.

:: Muda o diretorio de trabalho para a raiz do projeto (dois niveis acima de 'run\windows')
cd /d "%~dp0..\.."

:: Verifica se o Python esta instalado
python --version >nul 2>&1
if %errorlevel% neq 0 (
    color 0C
    echo [ERRO] Python nao foi encontrado no sistema!
    echo Por favor, instale o Python 3.10 ou superior e marque a opcao "Add Python to PATH".
    echo Pare a execucao, va em python.org e tente novamente.
    pause
    exit /b
)
echo [OK] Python detectado.
echo.

:: Verifica se o FFmpeg esta disponivel ou precisa ser configurado/instalado
where ffmpeg >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] FFmpeg detectado no sistema.
) else (
    echo [AVISO] FFmpeg nao detectado diretamente no PATH.
    if exist "C:\ffmpeg\bin\ffmpeg.exe" (
        echo [OK] FFmpeg detectado em C:\ffmpeg\bin! Configurando no PATH...
        set "PATH=%PATH%;C:\ffmpeg\bin"
    ) else (
        echo [INFO] Tentando instalar FFmpeg automaticamente via winget...
        winget --version >nul 2>&1
        if %errorlevel% equ 0 (
            winget install --id Gyan.FFmpeg.Essentials --accept-source-agreements --accept-package-agreements -h
            set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links;C:\ffmpeg\bin"
        ) else (
            echo [AVISO] Gerenciador winget nao encontrado.
            echo        Instale o FFmpeg manualmente ou consulte o README.md.
        )
    )
    where ffmpeg >nul 2>&1
    if %errorlevel% equ 0 (
        echo [OK] FFmpeg configurado com sucesso!
    )
)
echo.

:: Verifica se a Virtual Environment (VENV) ja existe
if not exist "venv\Scripts\activate.bat" (
    echo [1/4] Criando a maquina virtual python ^(venv^)...
    python -m venv venv
    if %errorlevel% neq 0 (
        color 0C
        echo [ERRO] Falha ao criar a venv.
        pause
        exit /b
    )
    echo [OK] Venv criada.
) else (
    echo [1/4] Virtual environment ja existe, pulando criacao...
)

echo.
echo [2/4] Ativando a Virtual Environment...
call venv\Scripts\activate.bat

echo.
echo [3/4] Checando dependencias do sistema ^(requirements.txt^)...
python -m pip install --upgrade pip >nul 2>&1
pip install -r requirements.txt -r requirements-ytdlp.txt
if %errorlevel% neq 0 (
    color 0C
    echo [ERRO] Problema ao baixar pacotes. Verifique sua conexao de rede!
    pause
    exit /b
)
echo [OK] Todas as dependencias instaladas.
echo.

echo [4/4] Checando inicializacao automatica ^(Agendador de Tarefas^)...
schtasks /query /tn "BagreBot" >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] Tarefa agendada "BagreBot" ja existe, pulando criacao...
) else (
    if exist "%~dp0criar_tarefa.bat" (
        call "%~dp0criar_tarefa.bat"
        cd /d "%~dp0..\.."
        color 0B
        title Bagre Bot Installer ^& Runner
    ) else (
        echo [AVISO] Arquivo "criar_tarefa.bat" nao encontrado, pulando configuracao de autoinicio.
    )
)
echo.

echo ==============================================
echo        INICIANDO O MOTOR DO BAGRE BOT      
echo ==============================================
echo [INFO] Para desligar o bot, pressione CTRL + C
echo.
python bagre.py

pause
exit /b
