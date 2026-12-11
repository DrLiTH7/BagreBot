#!/bin/bash
# ==========================================================
#        ATUALIZADOR DO YT-DLP: BAGRE BOT (LINUX)
# ==========================================================

GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m' # No Color
CYAN='\033[0;36m'

echo -e "${CYAN}==============================================${NC}"
echo -e "${CYAN}        ATUALIZADOR DO YT-DLP: BAGRE BOT      ${NC}"
echo -e "${CYAN}==============================================${NC}"
echo ""

# Muda o diretorio de trabalho para a raiz do projeto (dois niveis acima de 'run/linux')
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

# Verifica se a venv existe
if [ ! -f "venv/bin/python" ] && [ ! -f "venv/bin/activate" ]; then
    echo -e "${RED}[ERRO] Ambiente virtual (venv) nao encontrado!${NC}"
    echo "Execute primeiro o script de instalacao (install_and_run.sh ou install_fedora.sh)."
    exit 1
fi

echo -e "[1/2] Verificando versao atual do yt-dlp..."
if [ -f "venv/bin/python" ]; then
    venv/bin/python -m pip show yt-dlp 2>/dev/null | grep -i "Version:"
else
    source venv/bin/activate
    python3 -m pip show yt-dlp 2>/dev/null | grep -i "Version:"
fi

echo ""
echo -e "[2/2] Atualizando yt-dlp para a versao mais recente via pip..."
if [ -f "venv/bin/python" ]; then
    venv/bin/python -m pip install --upgrade -r requirements-ytdlp.txt
else
    pip install --upgrade -r requirements-ytdlp.txt
fi

if [ $? -ne 0 ]; then
    echo -e "${RED}[ERRO] Falha ao atualizar o yt-dlp. Verifique sua conexao de rede!${NC}"
    exit 1
fi

echo ""
echo -e "${GREEN}==============================================${NC}"
echo -e "${GREEN}[OK] yt-dlp atualizado com sucesso!${NC}"
echo "Versao instalada:"
if [ -f "venv/bin/python" ]; then
    venv/bin/python -m pip show yt-dlp 2>/dev/null | grep -i "Version:"
else
    python3 -m pip show yt-dlp 2>/dev/null | grep -i "Version:"
fi
echo -e "${GREEN}==============================================${NC}"
