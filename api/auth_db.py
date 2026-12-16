import base64
import hashlib
import hmac
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DB_PATH = Path(__file__).resolve().parent.parent / "documind.db"
SECRET_KEY = os.getenv("JWT_SECRET_KEY").encode()
if not SECRET_KEY:
    raise ValueError("JWT_SECRET_KEY environment variable is not set.")
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources TEXT NOT NULL DEFAULT '[]',
                created_at INTEGER NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );
            """
        )
        # Safely migrate existing documind.db files that were created before the sources column existed
        try:
            conn.execute("ALTER TABLE messages ADD COLUMN sources TEXT NOT NULL DEFAULT '[]';")
        except sqlite3.OperationalError:
            pass


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    return f"{salt.hex()}:{dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, hash_hex = stored.split(":", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 100_000)
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def create_token(user_id: str, email: str) -> str:
    payload = json.dumps({"sub": user_id, "email": email, "exp": int(time.time()) + TOKEN_TTL_SECONDS}).encode()
    b64 = base64.urlsafe_b64encode(payload).decode()
    sig = hmac.new(SECRET_KEY, b64.encode(), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def decode_token(token: str) -> dict | None:
    try:
        b64, sig = token.split(".", 1)
        expected_sig = hmac.new(SECRET_KEY, b64.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        payload = json.loads(base64.urlsafe_b64decode(b64.encode()).decode())
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def create_user(name: str, email: str, password: str) -> dict:
    user_id = str(uuid.uuid4())
    now = int(time.time() * 1000)
    clean_email = email.strip().lower()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO users (id, name, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, name.strip(), clean_email, hash_password(password), now),
        )
    return {"id": user_id, "name": name.strip(), "email": clean_email}


def authenticate_user(email: str, password: str) -> dict | None:
    clean_email = email.strip().lower()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        return None
    return {"id": row["id"], "name": row["name"], "email": row["email"]}


def _parse_sources(raw_sources: str | None) -> list:
    if not raw_sources:
        return []
    try:
        parsed = json.loads(raw_sources)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


def get_user_conversations(user_id: str) -> list[dict]:
    with get_conn() as conn:
        convs = conn.execute(
            "SELECT id, title, created_at, updated_at FROM conversations WHERE user_id = ? ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()
        result = []
        for conv in convs:
            msgs = conn.execute(
                "SELECT id, role, content, sources, created_at FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (conv["id"],),
            ).fetchall()
            result.append({
                "id": conv["id"],
                "title": conv["title"],
                "createdAt": conv["created_at"],
                "updatedAt": conv["updated_at"],
                "messages": [
                    {
                        "id": m["id"],
                        "role": m["role"],
                        "content": m["content"],
                        "sources": _parse_sources(m["sources"]),
                        "createdAt": m["created_at"],
                        "pending": False,
                    }
                    for m in msgs
                ],
            })
        return result


def get_recent_history(user_id: str, conversation_id: str, limit: int = 8) -> list[dict]:
    with get_conn() as conn:
        owner = conn.execute(
            "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if not owner:
            return []
        rows = conn.execute("SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY created_at DESC LIMIT ?",(conversation_id, limit),).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def save_chat_turn(
    user_id: str,
    conversation_id: str | None,
    title: str,
    user_msg: str,
    assistant_msg: str,
    sources: list[dict | str] | None = None,) -> str:
    now = int(time.time() * 1000)
    serialized_sources = json.dumps(sources or [])
    with get_conn() as conn:
        conv_id = conversation_id
        if conv_id:
            existing = conn.execute("SELECT id FROM conversations WHERE id = ? AND user_id = ?",(conv_id, user_id),).fetchone()
            if not existing:
                conv_id = None

        if not conv_id:
            conv_id = str(uuid.uuid4())
            conn.execute("INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",(conv_id, user_id, title[:80], now, now),)
        else:
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ? AND user_id = ?",(now + 1, conv_id, user_id),)

        conn.execute("INSERT INTO messages (id, conversation_id, role, content, sources, created_at) VALUES (?, ?, ?, ?, ?, ?)",(str(uuid.uuid4()), conv_id, "user", user_msg, "[]", now),)
        conn.execute("INSERT INTO messages (id, conversation_id, role, content, sources, created_at) VALUES (?, ?, ?, ?, ?, ?)",(str(uuid.uuid4()), conv_id, "assistant", assistant_msg, serialized_sources, now + 1),)
    return conv_id


def rename_user_conversation(user_id: str, conversation_id: str, title: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("UPDATE conversations SET title = ? WHERE id = ? AND user_id = ?",(title.strip()[:80], conversation_id, user_id),)
        return cur.rowcount > 0


def delete_user_conversation(user_id: str, conversation_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM conversations WHERE id = ? AND user_id = ?",(conversation_id, user_id),)
        return cur.rowcount > 0


def clear_user_conversations(user_id: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM conversations WHERE user_id = ?", (user_id,))