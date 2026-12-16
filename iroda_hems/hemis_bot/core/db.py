import sqlite3
from contextlib import contextmanager
from .config import DB_NAME


@contextmanager
def _conn():
    """SQLite bazasiga xavfsiz ulanish yaratish."""
    conn = sqlite3.connect(DB_NAME)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Bot yonganda accounts jadvalini yaratadi."""
    with _conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                telegram_id INTEGER,
                role TEXT,
                login TEXT,
                token TEXT,
                PRIMARY KEY (telegram_id, role)
            )
            """
        )
    print("📊 SQLite ma'lumotlar bazasi tayyor.")


def save_user(telegram_id, role, login, token):
    """Foydalanuvchi ma'lumotlarini saqlash yoki yangilash."""
    with _conn() as conn:
        conn.execute(
            """
            INSERT INTO accounts (telegram_id, role, login, token)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(telegram_id, role)
            DO UPDATE SET login = excluded.login, token = excluded.token
            """,
            (int(telegram_id), str(role), str(login), str(token)),
        )


def get_token(telegram_id, role):
    """Foydalanuvchi tokenini bazadan o'qib olish."""
    with _conn() as conn:
        cur = conn.execute(
            "SELECT token FROM accounts WHERE telegram_id = ? AND role = ?",
            (int(telegram_id), str(role)),
        )
        row = cur.fetchone()
    return row[0] if row else None


def delete_user(telegram_id, role):
    """Foydalanuvchi tizimdan chiqqanda ma'lumotlarini o'chirish."""
    with _conn() as conn:
        conn.execute(
            "DELETE FROM accounts WHERE telegram_id = ? AND role = ?",
            (int(telegram_id), str(role)),
        )