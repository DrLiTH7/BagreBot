import asyncio
import logging
import sys
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, CallbackQueryHandler
from config import TELEGRAM_TOKEN
from src.funcs import (
    start,
    handle_message,
    button_callback,
    worker_download,
    init_download_queue,
    cleanup_stale_work_dir,
)

logger = logging.getLogger(__name__)
_worker_tasks = []

async def post_init(application):
    removed = cleanup_stale_work_dir()
    if removed > 0:
        logger.info(f"Limpeza inicial: {removed} diretório(s) temporário(s) antigo(s) removido(s).")

    pending = init_download_queue()
    if pending > 0:
        logger.info(f"Fila persistente: retomando {pending} item(ns) pendente(s).")

    # Mantém referência das tasks para evitar coleta pelo garbage collector
    for _ in range(4):
        task = asyncio.create_task(worker_download(application.bot))
        _worker_tasks.append(task)

def main() -> None:
    if sys.platform != "win32":
        try:
            import uvloop
            uvloop.install()
            logger.info("uvloop ativado.")
        except ImportError:
            pass

    application = (
        ApplicationBuilder()
        .token(TELEGRAM_TOKEN)
        .post_init(post_init)
        .read_timeout(10)
        .connect_timeout(10)
        .job_queue(None)
        .build()
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_handler(CallbackQueryHandler(button_callback))
    
    application.run_polling(poll_interval=0, timeout=30)

if __name__ == '__main__':
    main()