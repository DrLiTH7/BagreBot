<div align="center">
  <h1>🐟 Bagre Bot</h1>
  <p>O bot que baixa áudio de vídeos do Youtube.</p>
</div>

---

## O que o Bagre Bot faz?
Você envia um link do Youtube no seu chat privado do Telegram ou em um grupo em que o Bot seja ADM, e ele te envia o arquivo de Áudio (MP3/M4A), thumbnail do vídeo, autor e título mantendo o máximo de qualidade possível.
Se você mandar um link de uma **Playlist** com várias músicas, o bot pergunta se você quer baixar apenas o vídeo solitário ou extrair as músicas listadas nela; em seguida.

---

## 🔥 Features

- **Super Veloz**: O bot utiliza `yt-dlp` baixando e unindo trilhas do YouTube usando 10 conexões simultâneas.
- **Pula Conversões Inúteis**: Sempre tenta extrair a trilha AAC original que a grande maioria dos vídeos gera em seu arquivo nativo (`m4a`), poupando a sua CPU de renderizar em `mp3` e entregando o áudio 2x mais rápido.
- **Fila Flexível**:
  - Links enfileirados de playlists ganham prioridade mínima.
  - Se você jogar um vídeo Solto *enquanto* a sua playlist puxa recursos, o single fura a fila e é retornado a você primeiro.
- **Limpeza de Disco**: Módulos de `TemporaryDirectory` integrados. Nada de MP3 e _webm_ velhos lotando o seu disco, tudo morre ali mesmo no processo local.

---

## Como Instalar (Windows) 

Se você estiver em um ambiente Windows:
1. Tenha o **Python (3.10+)** instalado na sua máquina.
2. Clone este repositório.
3. Renomeie o arquivo `.env.example` para `.env` e cole seu token gerado pelo BotFather.
4. Dê dois cliques no arquivo **`run\windows\install_and_run.bat`**.
5. **Pronto!** O script verifica e instala o **FFmpeg** automaticamente (via `winget` ou localizando em `C:\ffmpeg\bin`), prepara o ambiente virtual com as dependências e inicia o bot.

Obs: caso deseje criar uma tarefa para ligar o bot automaticamente quando o windows iniciar, use o arquivo **`run\windows\criar_tarefa.bat`**


## 🐧 Como Instalar (Linux)

Se quiser subir num servidor GNU/Linux (como Ubuntu ou Debian), aqui está o passo-a-passo:

### 1. Script de Instalação Automática
Abra o seu terminal na pasta do bot e dê permissão de execução ao script shell:

**Para Debian/Ubuntu:**
```bash
chmod +x run/linux/install_and_run.sh
./run/linux/install_and_run.sh
```

**Para Fedora:**
```bash
chmod +x run/linux/install_fedora.sh
./run/linux/install_fedora.sh
```
O Script pedirá permissão `sudo` para instalar o **FFmpeg** nativo da distro e pacote de VENV caso você não tenha, e vai levantar o bot sozinho logo na sequência.

### 2. Configurando SystemD no Linux
Para que o seu bot nunca morra se você fechar o terminal SSH, e reinicie sozinho se o servidor Linux cair ou atualizar, siga os passos abaixo:

1. Edite o arquivo **`run/linux/bagre_bot.service`** colocando os caminhos absolutos corretos de onde você clonou a pasta do bot no seu Linux (Ex: `/home/ubuntu/bagre_bot`), e o seu próprio usuário.
2. Copie ele para a pasta do sistemas de serviços do Linux:
   ```bash
   sudo cp run/linux/bagre_bot.service /etc/systemd/system/
   ```
3. Recarregue os serviços e mande ligar:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable bagre_bot  # Faz iniciar com o Boot do Linux
   sudo systemctl start bagre_bot   # Liga o bot agora
   ```
Pronto! Você pode ver os logs ao vivo a qualquer momento digitando: `sudo journalctl -u bagre_bot -f`.

## 🔄 Como Atualizar o yt-dlp

O YouTube altera constantemente seu código e proteções internas, o que pode causar lentidão ou falhas nos downloads com o tempo. A versão mínima do `yt-dlp` fica isolada em `requirements-ytdlp.txt`, separada das demais dependências de `requirements.txt`. Para atualizar o `yt-dlp` da `venv` para a versão mais recente com facilidade:

- **No Windows:** Dê dois cliques no arquivo **`run\windows\atualizar_ytdlp.bat`** (ou `atualizar_ytdl.bat`).
- **No Linux:** Execute `bash run/linux/atualizar_ytdlp.sh`.

O script verifica a versão atual, baixa e instala a build mais recente via PyPI respeitando `requirements-ytdlp.txt` e exibe a nova versão configurada no ambiente virtual.

## 🧩 Dicas para Evitar Bloqueios do YouTube (Deno e Cookies)

1. **Runtime JavaScript (Deno):** Versões modernas do `yt-dlp` podem usar o **Deno** para resolver desafios JS de alguns formatos do YouTube.
   - **Windows:**
     ```cmd
     winget install DenoLand.Deno
     ```
   - **Linux:**
     ```bash
     curl -fsSL https://deno.land/install.sh | sh
     ```
2. **Cookies opcionais (`cookies.txt`):** Para vídeos com restrição de idade, login ou bloqueios pontuais de IP, você pode exportar os cookies do YouTube no formato Netscape para um arquivo `cookies.txt` na raiz do projeto (ou definir `YTDLP_COOKIES_FILE` no `.env`). O arquivo `cookies.txt` já é ignorado pelo `.gitignore` para não expor sua conta.

## ⚠️ Guia FFmpeg
O conversor subjacente `yt-dlp` necessita do **FFmpeg** para extrair e processar os áudios corretamente.

> **Nota:** O script `run\windows\install_and_run.bat` agora **detecta e instala o FFmpeg automaticamente** via `winget` ou aproveita a pasta `C:\ffmpeg\bin` caso já exista. 

Caso prefira instalar manualmente ou seu sistema não possua o `winget`:
1. **Pelo Terminal (Recomendado):**
   ```cmd
   winget install Gyan.FFmpeg.Essentials
   ```
2. **Instalação Manual (Zip):**
   - Baixe a build Zipada do FFmpeg em: [Gyan FFmpeg Release](https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip).
   - Extraia a pasta `bin` (contendo `ffmpeg.exe`, `ffplay.exe` e `ffprobe.exe`) para `C:\ffmpeg\bin`.
   - Adicione `C:\ffmpeg\bin` à variável de ambiente `Path` do seu usuário no Windows.

## Executando em Background no Windows

Se você deseja que o bot inicie automaticamente com o seu computador de forma invisível (em background), a pasta `run\windows` contém os seguintes arquivos:

1. **`run\windows\criar_tarefa.bat`**: Configura automaticamente a tarefa no Agendador de Tarefas do Windows para inicialização no logon.
2. **`run\windows\run_bagre.bat`**: Inicia o bot usando o executável `pythonw.exe` da Virtual Environment na surdina, sem abrir janela preta do terminal.
3. **`run\windows\q_start.vbs`**: Script em Visual Basic que chama o `run_bagre.bat` de forma silenciosa.

**Como configurar a inicialização automática:**

- **Modo Automático (Recomendado):**
  Dê um duplo clique no arquivo **`run\windows\criar_tarefa.bat`** (ou execute como Administrador). Ele criará a tarefa no Agendador de Tarefas configurada para acionar o `q_start.vbs` assim que o usuário fizer logon.

- **Modo Manual:**
  1. Abra o **Agendador de Tarefas** do Windows (`taskschd.msc`).
  2. Clique em **Criar Tarefa Básica...**
  3. Dê um nome (ex: "BagreBot") e escolha o disparador **"Ao fazer logon"**.
  4. Na aba de Ação escolha "Iniciar um programa".
  5. Em Programa/script, insira `wscript.exe` e nos argumentos o caminho completo do **`run\windows\q_start.vbs`**.
  6. Conclua a tarefa. O bot iniciará em segundo plano sempre que você fizer logon!

