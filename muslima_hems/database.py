import sqlite3
import json


DB_NAME = "users.db"


# =========================
# DATABASENI YARATISH
# =========================

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            cookies TEXT,
            last_section TEXT DEFAULT 'main',
            last_semester TEXT,
            notify INTEGER DEFAULT 0,
            snapshot TEXT
        )
    """)

    # Eski users.db bo'lsa, yangi ustunlarni qo'shamiz
    cursor.execute("PRAGMA table_info(users)")
    columns = [row[1] for row in cursor.fetchall()]

    if "last_section" not in columns:
        cursor.execute("""
            ALTER TABLE users
            ADD COLUMN last_section TEXT DEFAULT 'main'
        """)

    if "last_semester" not in columns:
        cursor.execute("""
            ALTER TABLE users
            ADD COLUMN last_semester TEXT
        """)

    if "notify" not in columns:
        cursor.execute("""
            ALTER TABLE users
            ADD COLUMN notify INTEGER DEFAULT 0
        """)

    if "snapshot" not in columns:
        cursor.execute("""
            ALTER TABLE users
            ADD COLUMN snapshot TEXT
        """)

    conn.commit()
    conn.close()


# =========================
# COOKIE SAQLASH
# =========================

def save_cookies(user_id, cookies):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cookies_json = json.dumps(cookies)

    cursor.execute("""
        INSERT INTO users (
            user_id,
            cookies
        )
        VALUES (?, ?)
        ON CONFLICT(user_id)
        DO UPDATE SET cookies = excluded.cookies
    """, (
        user_id,
        cookies_json
    ))

    conn.commit()
    conn.close()


# =========================
# COOKIE OLISH
# =========================

def get_cookies(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT cookies
        FROM users
        WHERE user_id = ?
    """, (user_id,))

    result = cursor.fetchone()

    conn.close()

    if result and result[0]:
        try:
            return json.loads(result[0])
        except json.JSONDecodeError:
            return None

    return None


# =========================
# OXIRGI JOYNI SAQLASH
# =========================

def save_last_position(
    user_id,
    section=None,
    semester=None
):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO users (
            user_id,
            last_section,
            last_semester
        )
        VALUES (?, ?, ?)

        ON CONFLICT(user_id)
        DO UPDATE SET
            last_section =
                COALESCE(excluded.last_section, users.last_section),

            last_semester =
                COALESCE(excluded.last_semester, users.last_semester)
    """, (
        user_id,
        section,
        semester
    ))

    conn.commit()
    conn.close()


# =========================
# OXIRGI JOYNI OLISH
# =========================

def get_last_position(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT last_section, last_semester
        FROM users
        WHERE user_id = ?
    """, (user_id,))

    result = cursor.fetchone()

    conn.close()

    if not result:
        return {
            "section": "main",
            "semester": None
        }

    return {
        "section": result[0] or "main",
        "semester": result[1]
    }


# =========================
# COOKIE + JOYNI O'CHIRISH
# =========================

def delete_cookies(user_id):
    """Sessiyani va oxirgi joyni tozalaydi. Qatorning o'zi o'chirilmaydi:
    bildirishnoma sozlamasi (notify) qayta kirgandan keyin ham saqlanadi."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE users
        SET cookies = NULL,
            snapshot = NULL,
            last_section = 'main',
            last_semester = NULL
        WHERE user_id = ?
    """, (user_id,))

    conn.commit()
    conn.close()


# Eski nom bilan ham ishlashi uchun
def delete_user(user_id):
    delete_cookies(user_id)


# =========================
# BILDIRISHNOMA
# =========================

def set_notify(user_id, enabled):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO users (user_id, notify)
        VALUES (?, ?)
        ON CONFLICT(user_id)
        DO UPDATE SET notify = excluded.notify
    """, (user_id, 1 if enabled else 0))

    conn.commit()
    conn.close()


def get_notify(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("SELECT notify FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    conn.close()

    return bool(row and row[0])


def get_notify_users():
    """Bildirishnoma yoqilgan va sessiyasi bor foydalanuvchilar."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT user_id FROM users
        WHERE notify = 1 AND cookies IS NOT NULL
    """)
    rows = cursor.fetchall()

    conn.close()

    return [r[0] for r in rows]


def save_snapshot(user_id, snapshot):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE users SET snapshot = ? WHERE user_id = ?",
        (json.dumps(snapshot, ensure_ascii=False), user_id)
    )

    conn.commit()
    conn.close()


def get_snapshot(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("SELECT snapshot FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    conn.close()

    if row and row[0]:
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return None

    return None