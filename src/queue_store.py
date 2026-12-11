import asyncio
import os
import sqlite3
import threading
import time
from dataclasses import dataclass

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass
class QueueItem:
    """Representa um item serializável na fila persistente de downloads."""

    chat_id: int
    user_id: int
    url: str
    priority: int = 1  # 1 = vídeo avulso, 2 = item de playlist
    is_playlist_item: bool = False
    user_message_id: int | None = None
    status_msg_id: int | None = None
    id: int | None = None


class PersistentDownloadQueue:
    """Fila persistente baseada em SQLite com prioridade e revezamento round-robin entre usuários."""

    def __init__(self, db_path: str | None = None):
        if db_path is None:
            configured = os.getenv("QUEUE_DB_PATH", "").strip()
            if configured:
                db_path = configured if os.path.isabs(configured) else os.path.join(PROJECT_ROOT, configured)
            else:
                db_path = os.path.join(PROJECT_ROOT, "bagre_queue.db")

        self.db_path = db_path
        parent = os.path.dirname(self.db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)

        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._turn = 0
        self._user_last_served: dict[int, int] = {}
        self._event_loop: asyncio.AbstractEventLoop | None = None
        self._event: asyncio.Event | None = None

        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS download_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    url TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 1,
                    is_playlist_item INTEGER NOT NULL DEFAULT 0,
                    user_message_id INTEGER,
                    status_msg_id INTEGER,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at REAL NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_queue_status_priority
                ON download_queue (status, priority, id)
                """
            )
            self._conn.commit()

    def _get_event(self) -> asyncio.Event:
        loop = asyncio.get_running_loop()
        if self._event is None or self._event_loop is not loop:
            self._event_loop = loop
            self._event = asyncio.Event()
        return self._event

    def _wake_workers(self) -> None:
        if self._event is not None and self._event_loop is not None and not self._event_loop.is_closed():
            try:
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is self._event_loop:
                self._event.set()
            else:
                self._event_loop.call_soon_threadsafe(self._event.set)

    def recover_inflight(self) -> int:
        """Recoloca itens interrompidos ('processing') de volta em 'pending' e retorna o total pendente."""
        with self._lock:
            self._conn.execute(
                "UPDATE download_queue SET status = 'pending' WHERE status = 'processing'"
            )
            row = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM download_queue WHERE status = 'pending'"
            ).fetchone()
            self._conn.commit()
            pending = int(row["cnt"]) if row else 0
        if pending > 0:
            self._wake_workers()
        return pending

    def _enqueue_sync(self, item: QueueItem) -> int:
        now = time.time()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO download_queue (
                    chat_id, user_id, url, priority, is_playlist_item,
                    user_message_id, status_msg_id, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    item.chat_id,
                    item.user_id,
                    item.url,
                    item.priority,
                    int(item.is_playlist_item),
                    item.user_message_id,
                    item.status_msg_id,
                    now,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    async def enqueue(self, item: QueueItem) -> int:
        """Insere um item na fila persistente e acorda os workers."""
        row_id = self._enqueue_sync(item)
        self._wake_workers()
        return row_id

    def _enqueue_many_sync(self, items: list[QueueItem]) -> list[int]:
        if not items:
            return []
        now = time.time()
        inserted_ids: list[int] = []
        with self._lock:
            with self._conn:
                for item in items:
                    cur = self._conn.execute(
                        """
                        INSERT INTO download_queue (
                            chat_id, user_id, url, priority, is_playlist_item,
                            user_message_id, status_msg_id, status, created_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                        """,
                        (
                            item.chat_id,
                            item.user_id,
                            item.url,
                            item.priority,
                            int(item.is_playlist_item),
                            item.user_message_id,
                            item.status_msg_id,
                            now,
                        ),
                    )
                    inserted_ids.append(int(cur.lastrowid))
        return inserted_ids

    async def enqueue_many(self, items: list[QueueItem]) -> list[int]:
        """Insere múltiplos itens (ex.: playlist) em uma única transação e acorda os workers."""
        ids = self._enqueue_many_sync(items)
        if ids:
            self._wake_workers()
        return ids

    def _claim_next_sync(self) -> QueueItem | None:
        with self._lock:
            with self._conn:
                prio_row = self._conn.execute(
                    "SELECT MIN(priority) AS min_prio FROM download_queue WHERE status = 'pending'"
                ).fetchone()
                if prio_row is None or prio_row["min_prio"] is None:
                    return None
                min_prio = int(prio_row["min_prio"])

                candidates = self._conn.execute(
                    """
                    SELECT user_id, MIN(id) AS first_id
                    FROM download_queue
                    WHERE status = 'pending' AND priority = ?
                    GROUP BY user_id
                    """,
                    (min_prio,),
                ).fetchall()
                if not candidates:
                    return None

                chosen_user_id, chosen_item_id = min(
                    ((int(r["user_id"]), int(r["first_id"])) for r in candidates),
                    key=lambda pair: (self._user_last_served.get(pair[0], 0), pair[1]),
                )

                self._conn.execute(
                    "UPDATE download_queue SET status = 'processing' WHERE id = ?",
                    (chosen_item_id,),
                )
                row = self._conn.execute(
                    """
                    SELECT id, chat_id, user_id, url, priority, is_playlist_item,
                           user_message_id, status_msg_id
                    FROM download_queue
                    WHERE id = ?
                    """,
                    (chosen_item_id,),
                ).fetchone()

                self._turn += 1
                self._user_last_served[chosen_user_id] = self._turn

                return QueueItem(
                    id=int(row["id"]),
                    chat_id=int(row["chat_id"]),
                    user_id=int(row["user_id"]),
                    url=row["url"],
                    priority=int(row["priority"]),
                    is_playlist_item=bool(row["is_playlist_item"]),
                    user_message_id=row["user_message_id"],
                    status_msg_id=row["status_msg_id"],
                )

    async def get(self) -> QueueItem:
        """Retorna o próximo item elegível respeitando prioridade e round-robin entre usuários."""
        event = self._get_event()
        while True:
            item = self._claim_next_sync()
            if item is not None:
                return item
            event.clear()
            # Re-checa após limpar o evento para evitar corrida com enqueue concorrente
            item = self._claim_next_sync()
            if item is not None:
                return item
            await event.wait()

    async def complete(self, item_id: int) -> None:
        """Remove o item concluído (ou descartado após erro) da fila persistente."""
        with self._lock:
            self._conn.execute("DELETE FROM download_queue WHERE id = ?", (item_id,))
            self._conn.commit()

    def pending_count(self) -> int:
        """Retorna a quantidade atual de itens com status 'pending'."""
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM download_queue WHERE status = 'pending'"
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def close(self) -> None:
        """Fecha a conexão SQLite subjacente."""
        with self._lock:
            self._conn.close()
