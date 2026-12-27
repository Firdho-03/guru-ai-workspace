import datetime
import json
import os
import sqlite3
from typing import List, Optional

DB_PATH = os.path.join("data", "guru_ai.db")


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    # WAL + busy_timeout mengurangi risiko "database is locked" saat banyak penulisan.
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")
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

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL DEFAULT 0,
                action TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                ip TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_cache (
                cache_key TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                provider TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS usage_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS document_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                json_content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS document_shares (
                token TEXT PRIMARY KEY,
                document_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS password_resets (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS academic_calendars (
                user_id INTEGER NOT NULL,
                tahun_pelajaran TEXT NOT NULL,
                semester INTEGER NOT NULL,
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                holidays_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, tahun_pelajaran, semester)
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                nis TEXT NOT NULL DEFAULT '',
                nama TEXT NOT NULL,
                kelas TEXT NOT NULL DEFAULT '',
                jenis_kelamin TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                tanggal TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'hadir',
                keterangan TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(student_id, tanggal),
                FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS grades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                mata_pelajaran TEXT NOT NULL,
                jenis TEXT NOT NULL DEFAULT 'Sumatif',
                nilai REAL NOT NULL DEFAULT 0,
                kktp REAL NOT NULL DEFAULT 75,
                created_at TEXT NOT NULL,
                UNIQUE(student_id, mata_pelajaran, jenis),
                FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
            )
            """
        )

        conn.execute("CREATE INDEX IF NOT EXISTS idx_documents_user_id ON documents(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_students_user_id ON students(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_attendance_user_date ON attendance(user_id, tanggal)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_grades_user_mapel ON grades(user_id, mata_pelajaran)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_usage_user_id ON usage_events(user_id, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_versions_doc_id ON document_versions(document_id, id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_modules_user_id ON modules(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON audit_logs(user_id, id)")

        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (_now_str(),))
        conn.commit()


# ================= AUDIT LOG =================

def add_audit_log(user_id: int, action: str, detail: str = "", ip: str = ""):
    with _connect() as conn:
        conn.execute(
            "INSERT INTO audit_logs (user_id, action, detail, ip, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, action, detail[:500], ip[:64], _now_str()),
        )
        conn.commit()


def list_audit_logs(user_id: int, limit: int = 50) -> List[dict]:
    limit = max(1, min(200, int(limit)))
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, action, detail, ip, created_at
            FROM audit_logs
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


# ================= AI CACHE =================

def get_ai_cache(cache_key: str) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM ai_cache WHERE cache_key = ?", (cache_key,)).fetchone()
        return dict(row) if row else None


def save_ai_cache(cache_key: str, kind: str, provider: str, payload: str, max_entries: int = 500):
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO ai_cache (cache_key, kind, provider, payload, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                provider = excluded.provider,
                payload = excluded.payload,
                created_at = excluded.created_at
            """,
            (cache_key, kind, provider, payload, _now_str()),
        )
        if max_entries > 0:
            conn.execute(
                """
                DELETE FROM ai_cache WHERE cache_key IN (
                    SELECT cache_key FROM ai_cache ORDER BY created_at DESC, rowid DESC LIMIT -1 OFFSET ?
                )
                """,
                (max_entries,),
            )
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


def delete_expired_sessions() -> int:
    """Bersihkan semua sesi yang sudah kedaluwarsa."""
    with _connect() as conn:
        cur = conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (_now_str(),))
        conn.commit()
        return cur.rowcount


def delete_user_sessions(user_id: int) -> int:
    """Hapus semua sesi milik satu akun (logout semua perangkat)."""
    with _connect() as conn:
        cur = conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        conn.commit()
        return cur.rowcount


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
    pdf_path: Optional[str] = None,
):
    sets = ["title = ?", "mata_pelajaran = ?", "fase_kelas = ?", "json_content = ?"]
    params: list = [title, mata_pelajaran, fase_kelas, json_content]
    if pdf_path is not None:
        sets.append("pdf_path = ?")
        params.append(pdf_path)
    params.extend([doc_id, user_id])
    with _connect() as conn:
        conn.execute(
            f"UPDATE documents SET {', '.join(sets)} WHERE id = ? AND user_id = ?",
            params,
        )
        conn.commit()


def prune_old_documents(user_id: int, keep: int) -> List[dict]:
    """Hapus dokumen terlama milik akun sampai tersisa maksimal `keep` dokumen."""
    keep = max(0, keep)
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM documents
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT -1 OFFSET ?
            """,
            (user_id, keep),
        ).fetchall()
        if not rows:
            return []
        ids = [r["id"] for r in rows]
        placeholders = ",".join("?" for _ in ids)
        conn.execute(
            f"DELETE FROM documents WHERE user_id = ? AND id IN ({placeholders})",
            [user_id, *ids],
        )
        conn.commit()
        return [dict(r) for r in rows]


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
        "perencanaan_count": counts.get("atp", 0) + counts.get("prota", 0) + counts.get("promes", 0),
        "rapor_count": counts.get("rapor", 0),
        "semester_count": counts.get("semester", 0),
        "total_docs": rpp_c + soal_c + ppt_c,
    }


# ================= USAGE TRACKING =================

def log_usage(user_id: int, kind: str):
    with _connect() as conn:
        conn.execute(
            "INSERT INTO usage_events (user_id, kind, created_at) VALUES (?, ?, ?)",
            (user_id, kind, _now_str()),
        )
        conn.commit()


def get_usage_summary(user_id: int) -> dict:
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    with _connect() as conn:
        today_rows = conn.execute(
            """
            SELECT kind, COUNT(*) AS cnt FROM usage_events
            WHERE user_id = ? AND created_at >= ?
            GROUP BY kind
            """,
            (user_id, today),
        ).fetchall()
        total_rows = conn.execute(
            "SELECT kind, COUNT(*) AS cnt FROM usage_events WHERE user_id = ? GROUP BY kind",
            (user_id,),
        ).fetchall()
    today_counts = {r["kind"]: int(r["cnt"]) for r in today_rows}
    total_counts = {r["kind"]: int(r["cnt"]) for r in total_rows}
    return {
        "today": today_counts,
        "today_total": sum(today_counts.values()),
        "total": total_counts,
        "total_all": sum(total_counts.values()),
    }


# ================= DOCUMENT VERSIONS =================

def add_document_version(user_id: int, doc: dict, max_keep: int = 20):
    """Simpan salinan isi dokumen sebelum diubah."""
    with _connect() as conn:
        conn.execute(
            "INSERT INTO document_versions (document_id, user_id, title, json_content, created_at) VALUES (?, ?, ?, ?, ?)",
            (doc["id"], user_id, doc.get("title", ""), doc.get("json_content", "{}"), _now_str()),
        )
        conn.execute(
            """
            DELETE FROM document_versions WHERE document_id = ? AND user_id = ? AND id NOT IN (
                SELECT id FROM document_versions WHERE document_id = ? AND user_id = ? ORDER BY id DESC LIMIT ?
            )
            """,
            (doc["id"], user_id, doc["id"], user_id, max(1, max_keep)),
        )
        conn.commit()


def list_document_versions(user_id: int, doc_id: int) -> List[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, created_at FROM document_versions
            WHERE document_id = ? AND user_id = ? ORDER BY id DESC
            """,
            (doc_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]


def get_document_version(user_id: int, doc_id: int, version_id: int) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM document_versions WHERE id = ? AND document_id = ? AND user_id = ?",
            (version_id, doc_id, user_id),
        ).fetchone()
        return dict(row) if row else None


# ================= DOCUMENT SHARES =================

def create_document_share(user_id: int, doc_id: int, token: str, days: int = 7) -> dict:
    now = datetime.datetime.now()
    created = now.strftime("%Y-%m-%d %H:%M:%S")
    expires = (now + datetime.timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    with _connect() as conn:
        conn.execute("DELETE FROM document_shares WHERE expires_at <= ?", (created,))
        conn.execute(
            "INSERT INTO document_shares (token, document_id, user_id, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
            (token, doc_id, user_id, created, expires),
        )
        conn.commit()
    return {"token": token, "created_at": created, "expires_at": expires}


def get_document_share(token: str) -> Optional[dict]:
    if not token:
        return None
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT s.token, s.expires_at, s.created_at AS shared_at, d.*
            FROM document_shares s
            JOIN documents d ON d.id = s.document_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        if data["expires_at"] <= _now_str():
            conn.execute("DELETE FROM document_shares WHERE token = ?", (token,))
            conn.commit()
            return None
        return data


def delete_document_shares(user_id: int, doc_id: int) -> int:
    with _connect() as conn:
        cur = conn.execute(
            "DELETE FROM document_shares WHERE document_id = ? AND user_id = ?",
            (doc_id, user_id),
        )
        conn.commit()
        return cur.rowcount


# ================= PASSWORD RESET =================

def create_password_reset(user_id: int, token_hash: str, hours: int = 1):
    now = datetime.datetime.now()
    created = now.strftime("%Y-%m-%d %H:%M:%S")
    expires = (now + datetime.timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
    with _connect() as conn:
        conn.execute("DELETE FROM password_resets WHERE expires_at <= ?", (created,))
        conn.execute(
            "INSERT INTO password_resets (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (token_hash, user_id, expires, created),
        )
        conn.commit()


def consume_password_reset(token_hash: str) -> Optional[int]:
    now = _now_str()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM password_resets WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM password_resets WHERE token_hash = ?", (token_hash,))
        conn.commit()
        if row["expires_at"] <= now:
            return None
        return int(row["user_id"])


def update_user_password(user_id: int, password_hash: str):
    with _connect() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (password_hash, user_id),
        )
        conn.commit()


# ================= KALENDER PENDIDIKAN =================

def save_calendar(user_id: int, tahun_pelajaran: str, semester: int, start_date: str, end_date: str, holidays: list) -> dict:
    now = _now_str()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO academic_calendars (user_id, tahun_pelajaran, semester, start_date, end_date, holidays_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, tahun_pelajaran, semester) DO UPDATE SET
                start_date = excluded.start_date,
                end_date = excluded.end_date,
                holidays_json = excluded.holidays_json,
                updated_at = excluded.updated_at
            """,
            (user_id, tahun_pelajaran, int(semester), start_date, end_date,
             json.dumps(holidays, ensure_ascii=False), now),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM academic_calendars WHERE user_id = ? AND tahun_pelajaran = ? AND semester = ?",
            (user_id, tahun_pelajaran, int(semester)),
        ).fetchone()
        return dict(row)


def get_calendar(user_id: int, tahun_pelajaran: str, semester: int) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM academic_calendars WHERE user_id = ? AND tahun_pelajaran = ? AND semester = ?",
            (user_id, tahun_pelajaran, int(semester)),
        ).fetchone()
        return dict(row) if row else None


# ================= SISWA =================

def add_student(user_id: int, nis: str, nama: str, kelas: str = "", jenis_kelamin: str = "") -> dict:
    now = _now_str()
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO students (user_id, nis, nama, kelas, jenis_kelamin, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, nis.strip()[:40], nama.strip()[:120], kelas.strip()[:40], jenis_kelamin.strip()[:10], now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM students WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def list_students(user_id: int, kelas: str = "") -> List[dict]:
    with _connect() as conn:
        if kelas:
            rows = conn.execute(
                "SELECT * FROM students WHERE user_id = ? AND kelas = ? ORDER BY nama COLLATE NOCASE",
                (user_id, kelas),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM students WHERE user_id = ? ORDER BY kelas COLLATE NOCASE, nama COLLATE NOCASE",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def get_student(user_id: int, student_id: int) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM students WHERE id = ? AND user_id = ?",
            (student_id, user_id),
        ).fetchone()
        return dict(row) if row else None


def delete_student(user_id: int, student_id: int) -> bool:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM students WHERE id = ? AND user_id = ?", (student_id, user_id))
        conn.commit()
        return cur.rowcount > 0


# ================= ABSENSI =================

def upsert_attendance(user_id: int, student_id: int, tanggal: str, status: str, keterangan: str = "") -> dict:
    now = _now_str()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO attendance (user_id, student_id, tanggal, status, keterangan, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id, tanggal) DO UPDATE SET
                status = excluded.status,
                keterangan = excluded.keterangan,
                created_at = excluded.created_at
            """,
            (user_id, student_id, tanggal, status, keterangan.strip()[:200], now),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM attendance WHERE student_id = ? AND tanggal = ?",
            (student_id, tanggal),
        ).fetchone()
        return dict(row)


def list_attendance(user_id: int, tanggal: Optional[str] = None) -> List[dict]:
    with _connect() as conn:
        if tanggal:
            rows = conn.execute(
                "SELECT * FROM attendance WHERE user_id = ? AND tanggal = ?",
                (user_id, tanggal),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM attendance WHERE user_id = ? ORDER BY tanggal DESC, student_id",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def attendance_summary(user_id: int) -> List[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT student_id,
                   SUM(CASE WHEN status = 'hadir' THEN 1 ELSE 0 END) AS hadir,
                   SUM(CASE WHEN status = 'sakit' THEN 1 ELSE 0 END) AS sakit,
                   SUM(CASE WHEN status = 'izin' THEN 1 ELSE 0 END) AS izin,
                   SUM(CASE WHEN status = 'alfa' THEN 1 ELSE 0 END) AS alfa,
                   COUNT(*) AS total
            FROM attendance WHERE user_id = ?
            GROUP BY student_id
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


# ================= NILAI =================

def upsert_grade(user_id: int, student_id: int, mata_pelajaran: str, jenis: str, nilai: float, kktp: float = 75) -> dict:
    now = _now_str()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO grades (user_id, student_id, mata_pelajaran, jenis, nilai, kktp, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id, mata_pelajaran, jenis) DO UPDATE SET
                nilai = excluded.nilai,
                kktp = excluded.kktp,
                created_at = excluded.created_at
            """,
            (user_id, student_id, mata_pelajaran.strip()[:120], jenis.strip()[:60], float(nilai), float(kktp), now),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM grades WHERE student_id = ? AND mata_pelajaran = ? AND jenis = ?",
            (student_id, mata_pelajaran.strip()[:120], jenis.strip()[:60]),
        ).fetchone()
        return dict(row)


def list_grades(user_id: int, mata_pelajaran: str = "") -> List[dict]:
    with _connect() as conn:
        if mata_pelajaran:
            rows = conn.execute(
                "SELECT * FROM grades WHERE user_id = ? AND mata_pelajaran = ? ORDER BY student_id, jenis",
                (user_id, mata_pelajaran),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM grades WHERE user_id = ? ORDER BY mata_pelajaran, student_id, jenis",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def delete_grade(user_id: int, grade_id: int) -> bool:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM grades WHERE id = ? AND user_id = ?", (grade_id, user_id))
        conn.commit()
        return cur.rowcount > 0
