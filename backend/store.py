import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from .config import DB_PATH


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def initialize():
    with closing(connect()) as conn, conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY, filename TEXT NOT NULL, stored_name TEXT NOT NULL,
            chunks INTEGER NOT NULL, uploaded_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT, document_id TEXT NOT NULL,
            filename TEXT NOT NULL, page_number INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL, content TEXT NOT NULL, embedding TEXT NOT NULL,
            FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
            role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, id)")


def add_document(doc_id, filename, stored_name, chunk_rows):
    now = datetime.now(timezone.utc).isoformat()
    with closing(connect()) as conn, conn:
        conn.execute("INSERT INTO documents VALUES (?, ?, ?, ?, ?)",
                     (doc_id, filename, stored_name, len(chunk_rows), now))
        conn.executemany(
            "INSERT INTO chunks (document_id, filename, page_number, chunk_index, content, embedding) VALUES (?, ?, ?, ?, ?, ?)",
            [(doc_id, filename, page, idx, content, json.dumps(vector))
             for page, idx, content, vector in chunk_rows]
        )


def list_documents():
    with closing(connect()) as conn:
        rows = conn.execute("SELECT id, filename, chunks, uploaded_at FROM documents ORDER BY uploaded_at DESC").fetchall()
        return [dict(row) for row in rows]


def get_all_chunks():
    with closing(connect()) as conn:
        rows = conn.execute("SELECT id, document_id, filename, page_number, chunk_index, content, embedding FROM chunks").fetchall()
        return [dict(row) for row in rows]


def get_stored_name(doc_id):
    with closing(connect()) as conn:
        row = conn.execute("SELECT stored_name FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return row["stored_name"] if row else None


def delete_document(doc_id):
    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM chunks WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))


def find_by_filename(filename):
    with closing(connect()) as conn:
        rows = conn.execute("SELECT id, stored_name FROM documents WHERE filename = ?", (filename,)).fetchall()
        return [dict(r) for r in rows]


# ---------- saved chats ----------
def _now():
    return datetime.now(timezone.utc).isoformat()


def create_chat(title):
    chat_id = str(uuid.uuid4())
    now = _now()
    with closing(connect()) as conn, conn:
        conn.execute("INSERT INTO conversations VALUES (?, ?, ?, ?)", (chat_id, title, now, now))
    return chat_id


def chat_exists(chat_id):
    with closing(connect()) as conn:
        return conn.execute("SELECT 1 FROM conversations WHERE id = ?", (chat_id,)).fetchone() is not None


def list_chats():
    """Most recent first. Chats with no answered question are hidden."""
    with closing(connect()) as conn:
        rows = conn.execute("""SELECT id, title, updated_at FROM conversations c
            WHERE EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id)
            ORDER BY updated_at DESC LIMIT 100""").fetchall()
        return [dict(r) for r in rows]


def get_chat_messages(chat_id):
    with closing(connect()) as conn:
        rows = conn.execute("SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY id",
                            (chat_id,)).fetchall()
        return [dict(r) for r in rows]


def get_chat(chat_id):
    with closing(connect()) as conn:
        row = conn.execute("SELECT id, title FROM conversations WHERE id = ?", (chat_id,)).fetchone()
    if not row:
        return None
    return {**dict(row), "messages": get_chat_messages(chat_id)}


def add_exchange(chat_id, question, answer):
    now = _now()
    with closing(connect()) as conn, conn:
        conn.executemany(
            "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            [(chat_id, "user", question, now), (chat_id, "assistant", answer, now)])
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, chat_id))


def delete_chat(chat_id):
    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM messages WHERE conversation_id = ?", (chat_id,))
        conn.execute("DELETE FROM conversations WHERE id = ?", (chat_id,))
