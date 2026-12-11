import os
import re
import html
import logging
import json
import yt_dlp
import uuid
from PIL import Image
import sys
import shutil
import time
import tempfile
import threading
import io
import glob
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
import asyncio
import httpx
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
from src.queue_store import PersistentDownloadQueue, QueueItem

# Fila de downloads persistente (SQLite) com prioridade e round-robin
download_queue: PersistentDownloadQueue | None = None

def get_queue() -> PersistentDownloadQueue:
    """Retorna a instância singleton da fila persistente de downloads."""
    global download_queue
    if download_queue is None:
        download_queue = PersistentDownloadQueue()
    return download_queue

def init_download_queue() -> int:
    """Inicializa a fila persistente e recupera itens interrompidos, retornando o total pendente."""
    return get_queue().recover_inflight()

# Dicionário para links de playlists: guarda dict com 'url', 'time' e 'msg_id'
url_cache = {}
CACHE_EXPIRATION_SECONDS = 3600  # 1 hora

def clean_url_cache():
    """Remove entradas do cache que já expiraram."""
    current_time = time.time()
    expired_keys = [k for k, v in url_cache.items() if current_time - v['time'] > CACHE_EXPIRATION_SECONDS]
    for k in expired_keys:
        del url_cache[k]
        logger.info(f"Limpo do cache: {k}")

handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(logging.Formatter('%(asctime)s | %(name)s | %(levelname)s | %(message)s'))

logging.basicConfig(
    level=logging.INFO,
    handlers=[handler]
)

logger = logging.getLogger(__name__)
YTDLP_LOGGER = logging.getLogger('yt_dlp')

def setup_ffmpeg_path():
    """Garante que o executável FFmpeg seja encontrado mesmo se não estiver no PATH global."""
    if shutil.which("ffmpeg"):
        return

    possible_dirs = [
        r"C:\ffmpeg\bin",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "ffmpeg", "bin"),
        os.path.expanduser(r"~\ffmpeg\bin"),
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ffmpeg", "bin"),
    ]
    for d in possible_dirs:
        exe = os.path.join(d, "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
        if os.path.isfile(exe):
            os.environ["PATH"] = f"{d}{os.pathsep}{os.environ.get('PATH', '')}"
            logger.info(f"FFmpeg localizado em '{d}' e adicionado ao PATH de execução.")
            if sys.platform == "win32":
                try:
                    import winreg
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
                        current_path, reg_type = winreg.QueryValueEx(key, "Path")
                        paths = [p.strip() for p in current_path.split(";") if p.strip()]
                        if d not in paths:
                            new_path = f"{current_path.rstrip(';')};{d}"
                            winreg.SetValueEx(key, "Path", 0, reg_type, new_path)
                            logger.info(f"Caminho do FFmpeg '{d}' registrado no PATH de usuário do Windows.")
                except Exception as e:
                    logger.debug(f"Não foi possível salvar no registro do Windows: {e}")
            break

setup_ffmpeg_path()

# --- FUNÇÕES AUXILIARES ---

def prepare_telegram_thumb(input_bytes_io):
    """Corta a imagem para 1:1, redimensiona para 320x320 e salva num buffer JPG na memória."""
    if not input_bytes_io:
        return None
    try:
        with Image.open(input_bytes_io) as img:
            img = img.convert("RGB")
            
            # Corta a imagem para ser quadrada
            width, height = img.size
            min_dim = min(width, height)
            left = (width - min_dim) / 2
            top = (height - min_dim) / 2
            img = img.crop((left, top, left + min_dim, top + min_dim))
            
            # Redimensiona para 320x320 e salva
            img.thumbnail((320, 320))
            output_io = io.BytesIO()
            img.save(output_io, "JPEG", quality=50, optimize=True)
            output_io.seek(0)
            output_io.name = "thumb_final.jpg"
            return output_io
    except Exception as e:
        logger.error(f"Erro no Pillow: {e}")
        return None

def sanitize_filename(name: str) -> str:
    sanitized = re.sub(r'[^\w\s-]', '', name)
    sanitized = re.sub(r'\s+', '_', sanitized).strip()
    return sanitized[:100]

def is_youtube_url(url: str) -> bool:
    return bool(re.match(r'^(https?://)?(www\.)?(youtube\.com|youtu\.be)/.+$', url))

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_TELEGRAM_AUDIO_BYTES = 50 * 1024 * 1024  # Limite da Bot API em nuvem (50 MB)

class AudioTooLargeError(Exception):
    """Erro levantado quando o áudio excede o limite de envio do Telegram."""

def get_cookies_file() -> str | None:
    """Retorna o caminho de um arquivo cookies.txt válido, se configurado ou presente na raiz."""
    configured = os.getenv("YTDLP_COOKIES_FILE", "").strip()
    if configured:
        candidate = configured if os.path.isabs(configured) else os.path.join(PROJECT_ROOT, configured)
        if os.path.isfile(candidate):
            return candidate
        logger.warning(f"Arquivo de cookies configurado em YTDLP_COOKIES_FILE não encontrado: '{candidate}'.")
        return None

    default_path = os.path.join(PROJECT_ROOT, "cookies.txt")
    return default_path if os.path.isfile(default_path) else None

def get_work_dir() -> str:
    """Retorna o diretório de trabalho temporário em disco, garantindo sua existência."""
    configured = os.getenv("WORK_DIR", "").strip()
    if configured:
        work_dir = configured if os.path.isabs(configured) else os.path.join(PROJECT_ROOT, configured)
    else:
        work_dir = os.path.join(PROJECT_ROOT, "work")
    os.makedirs(work_dir, exist_ok=True)
    return work_dir

def cleanup_stale_work_dir() -> int:
    """Remove subdiretórios job_* remanescentes de execuções anteriores e retorna o total removido."""
    work_dir = get_work_dir()
    removed = 0
    for entry in os.scandir(work_dir):
        if entry.is_dir() and entry.name.startswith("job_"):
            try:
                shutil.rmtree(entry.path)
                removed += 1
            except Exception as e:
                logger.warning(f"Não foi possível remover diretório antigo '{entry.path}': {e}")
    return removed

def _normalize_url(url: str) -> str:
    """Garante que a URL tenha esquema http(s):// para links HTML do Telegram."""
    return url if url.startswith(('http://', 'https://')) else f"https://{url}"

def _format_error_link(url: str, label: str = "isso") -> str:
    """Formata um link HTML seguro para mensagens de erro no Telegram."""
    escaped_url = html.escape(_normalize_url(url), quote=True)
    return f'<a href="{escaped_url}">{html.escape(label)}</a>'

_ERROR_PATTERNS = (
    (("entity too large", "file is too big", "413"), "arquivo", "grande demais"),
    (("private video",), "isso", "acho que {link} é vídeo privado"),
    (("sign in to confirm your age", "age-restricted", "age restricted"), "isso", "acho que {link} tem restrição de idade"),
    (("not available in your country", "not made this video available in your country", "geo-restricted", "geo restricted"), "isso", "acho que {link} ta indisponível na região"),
    (("members-only", "join this channel"), "isso", "acho que {link} é só pra membros"),
    (("live event will begin", "premieres in", "is live"), "isso", "{link} ainda é live/estreia"),
    (("video unavailable", "this video has been removed", "copyright claim", "account associated with this video has been terminated"), "isso", "acho que {link} ta indisponível ou foi removido"),
)

def format_download_error(exc: Exception, url: str) -> str:
    """Mapeia exceções de download/envio para mensagens amigáveis em HTML com link do vídeo."""
    if isinstance(exc, AudioTooLargeError):
        return f'❌ Deu erro aqui k, {_format_error_link(url, "arquivo")} grande demais'

    msg = str(exc).lower()
    for keywords, label, template in _ERROR_PATTERNS:
        if any(kw in msg for kw in keywords):
            link = _format_error_link(url, label)
            body = template.format(link=link) if "{link}" in template else f"{link} {template}"
            return f"❌ Deu erro aqui k, {body}"

    return f'❌ Deu erro aqui k, acho que {_format_error_link(url, "isso")} ta bloqueado'

# --- FUNÇÃO DE DOWNLOAD ---

def clean_youtube_url(url: str) -> str:
    """Remove list e index da URL para forçar download como single video."""
    parsed_url = urlparse(url)
    query_params = parse_qs(parsed_url.query)
    query_params.pop('list', None)
    query_params.pop('index', None)
    new_query = urlencode(query_params, doseq=True)
    return urlunparse(parsed_url._replace(query=new_query))

def _aria2c_available() -> bool:
    """Verifica se o aria2c está disponível no PATH do sistema."""
    return shutil.which('aria2c') is not None

def _should_use_aria2c() -> bool:
    """Ativa aria2c apenas quando explicitamente habilitado via USE_ARIA2C e presente no PATH."""
    enabled = os.getenv("USE_ARIA2C", "").strip().lower() in ("1", "true", "yes", "on")
    return enabled and _aria2c_available()

def fetch_yt_audio(url: str, target_dir: str):
    """Baixa o áudio diretamente para target_dir no disco, sem carregar o arquivo inteiro na RAM."""
    use_aria2c = _should_use_aria2c()
    ydl_opts = {
        'format': 'm4a/bestaudio/best',
        'quiet': True,
        'noplaylist': True,
        'outtmpl': os.path.join(target_dir, '%(id)s.%(ext)s'),
    }
    cookies_file = get_cookies_file()
    if cookies_file:
        ydl_opts['cookiefile'] = cookies_file
        logger.info(f"Usando cookies de '{cookies_file}'.")
    if use_aria2c:
        # aria2c: 16 conexões paralelas ao CDN — opt-in via USE_ARIA2C=true
        ydl_opts['external_downloader'] = 'aria2c'
        ydl_opts['external_downloader_args'] = ['-x', '16', '-s', '16', '-k', '1M']
        logger.info("Usando aria2c para download (16 conexões).")
    else:
        ydl_opts['concurrent_fragment_downloads'] = 4
        logger.info("Usando downloader interno do yt-dlp (4 fragmentos concorrentes).")

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        prepared_path = ydl.prepare_filename(info)

    video_title = info.get('title') or 'audio'
    sanitized_title = sanitize_filename(video_title) or 'audio'

    if prepared_path and os.path.isfile(prepared_path):
        downloaded_path = prepared_path
    else:
        files = [f for f in glob.glob(os.path.join(target_dir, '*')) if os.path.isfile(f)]
        if not files:
            raise FileNotFoundError("yt-dlp não gerou nenhum arquivo.")
        downloaded_path = files[0]

    ext = os.path.splitext(downloaded_path)[1] or '.m4a'
    final_path = os.path.join(target_dir, f"{sanitized_title}{ext}")
    if os.path.abspath(downloaded_path) != os.path.abspath(final_path):
        shutil.move(downloaded_path, final_path)

    return final_path, video_title, info

async def fetch_telegram_thumb(info: dict) -> io.BytesIO | None:
    """Baixa e prepara a thumbnail de forma assíncrona via httpx sem bloquear o download."""
    thumbnails = info.get('thumbnails') or []
    if not thumbnails:
        return None
    best_thumb_url = thumbnails[-1].get('url')
    if not best_thumb_url:
        return None
    try:
        headers = info.get('http_headers') or {}
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            resp = await client.get(best_thumb_url, headers=headers)
            resp.raise_for_status()
        return await asyncio.to_thread(prepare_telegram_thumb, io.BytesIO(resp.content))
    except Exception as e:
        logger.error(f"Erro ao processar thumbnail de forma assíncrona: {e}")
        return None
    
async def _safe_edit_status(bot, chat_id: int, message_id: int, text: str, parse_mode: str | None = None) -> None:
    """Edita a mensagem de status ignorando erro caso o texto já seja idêntico (ex.: retomada pós-reinício)."""
    try:
        kwargs = {"chat_id": chat_id, "message_id": message_id, "text": text}
        if parse_mode is not None:
            kwargs["parse_mode"] = parse_mode
        await bot.edit_message_text(**kwargs)
    except BadRequest as e:
        if "message is not modified" not in str(e).lower():
            raise

async def worker_download(bot):
    """Tarefa assíncrona que consome a fila persistente."""
    queue = get_queue()
    while True:
        item: QueueItem | None = None
        try:
            item = await queue.get()
            await _process_download(bot, item)
        except Exception as e:
            logger.exception(f"Erro no worker: {e}")
        finally:
            if item is not None and item.id is not None:
                try:
                    await queue.complete(item.id)
                except Exception as e:
                    logger.exception(f"Erro ao remover item {item.id} da fila persistente: {e}")

async def _process_download(bot, item: QueueItem):
    # Processamento em disco usando diretório de trabalho temporário por job
    chat_id = item.chat_id
    url = item.url
    status_message_id: int | None = item.status_msg_id
    job_dir = tempfile.mkdtemp(prefix="job_", dir=get_work_dir())

    try:
        if status_message_id is None and not item.is_playlist_item:
            try:
                sent = await bot.send_message(chat_id=chat_id, text="⏳ Xo vê aqui...")
                status_message_id = sent.message_id
            except Exception:
                pass

        if status_message_id is not None:
            await _safe_edit_status(bot, chat_id, status_message_id, "📥 Blz, baixando aqui...")

        # Envia o fetch pesado pro background (timeout de 5 minutos)
        try:
            audio_path, video_title, info = await asyncio.wait_for(
                asyncio.to_thread(fetch_yt_audio, url, job_dir),
                timeout=300
            )
        except asyncio.TimeoutError:
            if status_message_id is not None:
                await _safe_edit_status(bot, chat_id, status_message_id, "❌ Demorou demais, desisti k")
            return
        except Exception as e:
            logger.exception(f"Erro ao baixar áudio de {url}: {e}")
            if status_message_id is not None:
                await _safe_edit_status(
                    bot,
                    chat_id,
                    status_message_id,
                    format_download_error(e, url),
                    parse_mode='HTML',
                )
            return

        audio_size = os.path.getsize(audio_path)
        if audio_size > MAX_TELEGRAM_AUDIO_BYTES:
            logger.warning(f"Áudio grande demais ({audio_size} bytes > {MAX_TELEGRAM_AUDIO_BYTES} bytes) para {url}")
            if status_message_id is not None:
                await _safe_edit_status(
                    bot,
                    chat_id,
                    status_message_id,
                    format_download_error(AudioTooLargeError(f"{audio_size} bytes"), url),
                    parse_mode='HTML',
                )
            return

        if status_message_id is not None:
            await _safe_edit_status(bot, chat_id, status_message_id, f"📦 {video_title}\n🚀 To mandando aqui...")

        thumb_buffer = await fetch_telegram_thumb(info)

        # 4. Envio do Áudio direto do disco (sem carregar arquivo inteiro na RAM)
        uploader = info.get('uploader') or info.get('channel') or 'Desconhecido'
        raw_duration = info.get('duration')
        duration = int(raw_duration) if raw_duration is not None else None
        safe_title = html.escape(video_title)
        safe_uploader = html.escape(uploader)
        escaped_url = html.escape(_normalize_url(url), quote=True)
        caption_text = f"<b>🎧 {safe_title}</b>\n👤 <code>{safe_uploader}</code>\n\n🔗 <a href='{escaped_url}'>Link Original</a>"

        with open(audio_path, "rb") as audio_file:
            await bot.send_audio(
                chat_id=chat_id,
                audio=audio_file,
                filename=os.path.basename(audio_path),
                caption=caption_text,
                parse_mode='HTML',
                title=video_title,
                performer=uploader,
                duration=duration,
                thumbnail=thumb_buffer,
                read_timeout=180,
                write_timeout=180,
                connect_timeout=180
            )

        if status_message_id is not None:
            await bot.delete_message(chat_id=chat_id, message_id=status_message_id)

    except Exception as e:
        logger.exception(f"Erro crítico assíncrono em {url}: {e}")
        if status_message_id is not None:
            try:
                await _safe_edit_status(
                    bot,
                    chat_id,
                    status_message_id,
                    format_download_error(e, url),
                    parse_mode='HTML',
                )
            except Exception:
                pass

    finally:
        if item.user_message_id:
            try:
                await bot.delete_message(chat_id=chat_id, message_id=item.user_message_id)
            except Exception:
                pass
        shutil.rmtree(job_dir, ignore_errors=True)

# --- O RESTO DO CÓDIGO (START, HANDLE_MESSAGE, BUTTON_CALLBACK, MAIN) MANTIDO IGUAL ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_html(f"Quié?, {update.effective_user.mention_html()}!\n\nManda um link do YouTube.")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message_text = update.message.text.strip()
    if is_youtube_url(message_text) and len(message_text.split()) == 1:
        clean_url_cache()  # Limpa links vehlos a cada nova mensagem
        if 'list=' in message_text:
            link_id = str(uuid.uuid4())[:8] 
            url_cache[link_id] = {'url': message_text, 'time': time.time(), 'msg_id': update.message.message_id}
            keyboard = [
                [InlineKeyboardButton("🎵 Baixar só esse vídeo", callback_data=f"single|{link_id}")],
                [InlineKeyboardButton("🎶 Baixar a playlist toda", callback_data=f"playlist|{link_id}")],
            ]
            await update.message.reply_text('Link de playlist. Quer o que meu fi?', reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            # É vídeo normal
            url_limpa = clean_youtube_url(message_text)
            chat_id = update.effective_chat.id
            user_id = update.effective_user.id if update.effective_user else chat_id
            await get_queue().enqueue(QueueItem(
                chat_id=chat_id,
                user_id=user_id,
                url=url_limpa,
                priority=1,
                is_playlist_item=False,
                user_message_id=update.message.message_id,
                status_msg_id=None,
            ))

def fetch_yt_playlist(url: str):
    ydl_opts = {'extract_flat': 'in_playlist', 'quiet': True, 'noplaylist': False}
    cookies_file = get_cookies_file()
    if cookies_file:
        ydl_opts['cookiefile'] = cookies_file
        logger.info(f"Usando cookies de '{cookies_file}'.")
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        return info.get('entries', [])

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    action, data_id = query.data.split('|', 1)
    url_data = url_cache.get(data_id)
    url = url_data['url'] if url_data else None
    
    if not url:
        if query.message:
            await query.edit_message_text(text="❌ Deu erro aqui k, o link expirou.")
        else:
            await context.bot.send_message(chat_id=query.from_user.id, text="❌ O link expirou, tenta mandar de novo pra ver se vai k")
        return

    # Se query.message é None, o clique veio do modo Inline (manda pro privado de quem clicou)
    target_chat_id = query.message.chat_id if query.message else query.from_user.id
    user_id = query.from_user.id

    if action == 'single':
        query_msg_id = None
        if query.message:
            await query.edit_message_text(text="Tá, baixar só esse aí...")
            query_msg_id = query.message.message_id
        else:
            msg = await context.bot.send_message(chat_id=target_chat_id, text="🚀 Xo botar esse na frente aqui...")
            query_msg_id = msg.message_id
        
        url_limpa = clean_youtube_url(url)
        await get_queue().enqueue(QueueItem(
            chat_id=target_chat_id,
            user_id=user_id,
            url=url_limpa,
            priority=1,
            is_playlist_item=False,
            user_message_id=url_data.get('msg_id'),
            status_msg_id=query_msg_id,
        ))
    
    elif action == 'playlist':
        if query.message:
            await query.edit_message_text(text="🤖 Ok, vou fuçar aqui essa playlist. Guenta aí que eu vou mandando")
            # Em playlist deleta o comando de link da URL
            if url_data.get('msg_id'):
                try: await context.bot.delete_message(chat_id=target_chat_id, message_id=url_data.get('msg_id'))
                except: pass
        else:
            await context.bot.send_message(chat_id=target_chat_id, text="🤖 Extraindo a playlist...")

        # Roda a extração crua na fila Nível 2
        try:
            entries = await asyncio.to_thread(fetch_yt_playlist, url)
            if entries:
                items = [
                    QueueItem(
                        chat_id=target_chat_id,
                        user_id=user_id,
                        url=video_url,
                        priority=2,
                        is_playlist_item=True,
                        user_message_id=None,
                        status_msg_id=None,
                    )
                    for entry in entries
                    if (video_url := entry.get('url'))
                ]
                await get_queue().enqueue_many(items)
                
                if query.message:
                    await query.edit_message_text(text=f"📥 {len(items)} músicas entraram na fila. Vai indo de pouquin")
                else:
                    await context.bot.send_message(chat_id=target_chat_id, text=f"📥 {len(items)} músicas prontas para baixar. Vai indo de pouquin")
            else:
                await context.bot.send_message(chat_id=target_chat_id, text="Tem pora ninhuma nessa playlist k")
        except Exception as e:
            logger.error(f"Erro ao extrair playlist: {e}")
            await context.bot.send_message(chat_id=target_chat_id, text="❌ Vish, deu um problema pra ler essa playlist")

    # Após o uso (seja single ou playlist), descarta o cache daquele botão para não ser reutilizado ou ocupar memória.
    if data_id in url_cache:
        del url_cache[data_id]