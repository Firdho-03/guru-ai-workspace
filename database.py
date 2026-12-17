import datetime
import json
import os
import sqlite3
from typing import List, Optional

DB_PATH = os.path.join("data", "guru_ai.db")


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _now_str() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_db():
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                profile_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )

        mod_table = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='modules'"
        ).fetchone()

        if not mod_table:
            conn.execute(
                """
                CREATE TABLE modules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    filename TEXT NOT NULL,
                    file_hash TEXT NOT NULL,
                    page_range TEXT NOT NULL,
                    char_count INTEGER NOT NULL,
                    extracted_text TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(user_id, file_hash, page_range)
                )
                """
            )
        else:
            cols = [r["name"] for r in conn.execute("PRAGMA table_info(modules)").fetchall()]
            if "user_id" not in cols:
                conn.execute("ALTER TABLE modules RENAME TO modules_legacy")
                conn.execute(
                    """
                    CREATE TABLE modules (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL DEFAULT 0,
                        filename TEXT NOT NULL,
                        file_hash TEXT NOT NULL,
                        page_range TEXT NOT NULL,
                        char_count INTEGER NOT NULL,
                        extracted_text TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        UNIQUE(user_id, file_hash, page_range)
                    )
                    """
                )
                conn.execute(
                    """
                    INSERT INTO modules (id, user_id, filename, file_hash, page_range, char_count, extracted_text, created_at)
                    SELECT id, 0, filename, file_hash, page_range, char_count, extracted_text, created_at
                    FROM modules_legacy
                    """
                )
                conn.execute("DROP TABLE modules_legacy")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL DEFAULT 0,
                module_id INTEGER,
                doc_type TEXT NOT NULL DEFAULT 'rpp',
                title TEXT NOT NULL,
                mata_pelajaran TEXT NOT NULL,
                fase_kelas TEXT NOT NULL,
                provider_used TEXT NOT NULL,
                json_content TEXT NOT NULL,
                json_path TEXT NOT NULL,
                docx_path TEXT NOT NULL DEFAULT '',
                xlsx_path TEXT NOT NULL DEFAULT '',
                pptx_path TEXT NOT NULL DEFAULT '',
                pdf_path TEXT NOT NULL DEFAULT '',
                zip_path TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(module_id) REFERENCES modules(id) ON DELETE SET NULL
            )
            """
        )

        for col_sql in (
            "ALTER TABLE documents ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE documents ADD COLUMN xlsx_path TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE documents ADD COLUMN pptx_path TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE documents ADD COLUMN pdf_path TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE documents ADD COLUMN zip_path TEXT NOT NULL DEFAULT ''",
        ):
            try:
                conn.execute(col_sql)
            except sqlite3.OperationalError:
                pass

        conn.commit()


# ================= USERS & SESSIONS =================

def count_users() -> int:
    with _connect() as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        return int(row["cnt"])


def get_user_by_email(email: str) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email.strip().lower(),),
        ).fetchone()
        return dict(row) if row else None


def create_user(email: str, full_name: str, password_hash: str, initial_profile: dict) -> dict:
    now = _now_str()
    profile_str = json.dumps(initial_profile, ensure_ascii=False)
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO users (email, full_name, password_hash, profile_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (email.strip().lower(), full_name.strip(), password_hash, profile_str, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def claim_legacy_data_for_user(user_id: int):
    with _connect() as conn:
        conn.execute("UPDATE modules SET user_id = ? WHERE user_id = 0", (user_id,))
        conn.execute("UPDATE documents SET user_id = ? WHERE user_id = 0", (user_id,))
        conn.commit()


def save_user_profile(user_id: int, profile: dict):
    profile_str = json.dumps(profile, ensure_ascii=False)
    with _connect() as conn:
        conn.execute(
            "UPDATE users SET profile_json = ? WHERE id = ?",
            (profile_str, user_id),
        )
        conn.commit()


def create_session(user_id: int, token: str, days_valid: int = 14):
    now = datetime.datetime.now()
    expires = now + datetime.timedelta(days=days_valid)
    with _connect() as conn:
        conn.execute(
            "INSERT INTO sessions (token, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (token, user_id, expires.strftime("%Y-%m-%d %H:%M:%S"), now.strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()


def get_user_by_session(token: str) -> Optional[dict]:
    if not token:
        return None
    now = _now_str()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT u.*, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        if not row:
            return None
        if row["expires_at"] <= now:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
            return None
        return dict(row)


def delete_session(token: str):
    if not token:
        return
    with _connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()


# ================= MODULES =================

def find_cached_module(user_id: int, file_hash: str, page_range: str) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM modules WHERE user_id = ? AND file_hash = ? AND page_range = ?",
            (user_id, file_hash, page_range),
        ).fetchone()
        return dict(row) if row else None


def save_module(user_id: int, filename: str, file_hash: str, page_range: str, extracted_text: str) -> dict:
    now = _now_str()
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO modules (user_id, filename, file_hash, page_range, char_count, extracted_text, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, filename, file_hash, page_range, len(extracted_text), extracted_text, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM modules WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def list_modules(user_id: int) -> List[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, filename, page_range, char_count, created_at,
                   substr(extracted_text, 1, 220) AS preview
            FROM modules
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_module(user_id: int, module_id: int) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM modules WHERE id = ? AND user_id = ?",
            (module_id, user_id),
        ).fetchone()
        return dict(row) if row else None


def delete_module(user_id: int, module_id: int) -> bool:
    with _connect() as conn:
        cur = conn.execute(
            "DELETE FROM modules WHERE id = ? AND user_id = ?",
            (module_id, user_id),
        )
        conn.commit()
        return cur.rowcount > 0


# ================= DOCUMENTS & STATS =================

def save_document(
    user_id: int,
    module_id: Optional[int],
    doc_type: str,
    title: str,
    mata_pelajaran: str,
    fase_kelas: str,
    provider_used: str,
    json_content: str,
    json_path: str,
    docx_path: str = "",
    xlsx_path: str = "",
    pptx_path: str = "",
    pdf_path: str = "",
    zip_path: str = "",
) -> dict:
    now = _now_str()
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO documents (
                user_id, module_id, doc_type, title, mata_pelajaran, fase_kelas,
                provider_used, json_content, json_path, docx_path, xlsx_path,
                pptx_path, pdf_path, zip_path, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                module_id,
                doc_type,
                title,
                mata_pelajaran,
                fase_kelas,
                provider_used,
                json_content,
                json_path,
                docx_path,
                xlsx_path,
                pptx_path,
                pdf_path,
                zip_path,
                now,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def list_documents(user_id: int, limit: Optional[int] = None) -> List[dict]:
    sql = """
        SELECT id, module_id, doc_type, title, mata_pelajaran, fase_kelas,
               provider_used, docx_path, xlsx_path, pptx_path, pdf_path, zip_path, created_at
        FROM documents
        WHERE user_id = ?
        ORDER BY id DESC
    """
    params: list = [user_id]
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    with _connect() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def get_document(user_id: int, doc_id: int) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE id = ? AND user_id = ?",
            (doc_id, user_id),
        ).fetchone()
        return dict(row) if row else None


def update_document_json(
    user_id: int,
    doc_id: int,
    title: str,
    mata_pelajaran: str,
    fase_kelas: str,
    json_content: str,
):
    with _connect() as conn:
        conn.execute(
            """
            UPDATE documents
            SET title = ?, mata_pelajaran = ?, fase_kelas = ?, json_content = ?
            WHERE id = ? AND user_id = ?
            """,
            (title, mata_pelajaran, fase_kelas, json_content, doc_id, user_id),
        )
        conn.commit()


def delete_document(user_id: int, doc_id: int) -> Optional[dict]:
    doc = get_document(user_id, doc_id)
    if not doc:
        return None
    with _connect() as conn:
        conn.execute(
            "DELETE FROM documents WHERE id = ? AND user_id = ?",
            (doc_id, user_id),
        )
        conn.commit()
    return doc


def get_user_stats(user_id: int) -> dict:
    with _connect() as conn:
        mod_row = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(SUM(char_count), 0) AS chars FROM modules WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        doc_rows = conn.execute(
            "SELECT doc_type, COUNT(*) AS cnt FROM documents WHERE user_id = ? GROUP BY doc_type",
            (user_id,),
        ).fetchall()

    counts = {r["doc_type"]: int(r["cnt"]) for r in doc_rows}
    rpp_c = counts.get("rpp", 0)
    soal_c = counts.get("soal", 0)
    ppt_c = counts.get("ppt", 0)
    paket_c = counts.get("paket", 0)

    return {
        "modules_count": int(mod_row["cnt"]),
        "total_chars": int(mod_row["chars"]),
        "rpp_count": rpp_c,
        "soal_count": soal_c,
        "ppt_count": ppt_c,
        "paket_count": paket_c,
        "total_docs": rpp_c + soal_c + ppt_c,
    }