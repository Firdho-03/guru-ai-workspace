import os

APP_VERSION = "1.0.0"
# Semua berkas yang ditulis aplikasi (database, output, logo, template) berada di bawah STORAGE_DIR.
# Di Render, arahkan ke persistent disk, misal /app/storage.
STORAGE_DIR = os.getenv("STORAGE_DIR", ".").strip() or "."
DATA_DIR = os.path.join(STORAGE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "guru_ai.db")
OUTPUT_BASE_DIR = os.path.join(STORAGE_DIR, "output")
TEMPLATE_PATH = os.path.join(STORAGE_DIR, "templates", "template_rpp.docx")
LOGO_BASE_DIR = os.path.join(STORAGE_DIR, "config", "logos")
SESSION_COOKIE_NAME = "guru_ai_session"

MAX_MODULE_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_LOGO_BYTES = 3 * 1024 * 1024     # 3 MB
MAX_JSON_BYTES = 1 * 1024 * 1024     # 1 MB
MAX_DOCUMENTS_PER_USER_DEFAULT = 100
AI_CACHE_MAX_ENTRIES_DEFAULT = 500

BULAN_ID = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def demo_mode() -> bool:
    """Mode uji lokal: hasil AI dibuat contoh deterministik tanpa memanggil provider."""
    return env_bool("DEMO_MODE", False)


def env_int(name: str, default: int) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        return int(raw)
    except ValueError:
        return default


def max_documents_per_user() -> int:
    """Batas dokumen per akun. 0 = tanpa batas."""
    return max(0, env_int("MAX_DOCUMENTS_PER_USER", MAX_DOCUMENTS_PER_USER_DEFAULT))


def ai_cache_enabled() -> bool:
    """Cache hasil AI per modul + parameter agar generate berulang tidak memanggil AI lagi."""
    return env_bool("AI_CACHE_ENABLED", True)


def ai_cache_max_entries() -> int:
    return max(1, env_int("AI_CACHE_MAX_ENTRIES", AI_CACHE_MAX_ENTRIES_DEFAULT))


MAX_GENERATE_PER_DAY_DEFAULT = 100
MAX_VERSIONS_PER_DOCUMENT_DEFAULT = 20
SHARE_EXPIRE_DAYS_DEFAULT = 7
RESET_PASSWORD_HOURS_DEFAULT = 1


def max_generate_per_day() -> int:
    """Batas generate per akun per hari. 0 = tanpa batas."""
    return max(0, env_int("MAX_GENERATE_PER_DAY", MAX_GENERATE_PER_DAY_DEFAULT))


def max_versions_per_document() -> int:
    return max(1, env_int("MAX_VERSIONS_PER_DOCUMENT", MAX_VERSIONS_PER_DOCUMENT_DEFAULT))


def share_expire_days() -> int:
    return max(1, env_int("SHARE_EXPIRE_DAYS", SHARE_EXPIRE_DAYS_DEFAULT))


def reset_password_hours() -> int:
    return max(1, env_int("RESET_PASSWORD_HOURS", RESET_PASSWORD_HOURS_DEFAULT))


def app_base_url() -> str:
    raw = os.getenv("APP_BASE_URL", "").strip()
    if not raw:
        # Render mengisi RENDER_EXTERNAL_URL dengan alamat publik layanan.
        raw = os.getenv("RENDER_EXTERNAL_URL", "").strip()
    if not raw:
        # Railway mengisi RAILWAY_PUBLIC_DOMAIN (tanpa skema).
        domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
        if domain:
            raw = domain if domain.startswith("http") else f"https://{domain}"
    if not raw:
        raw = "http://127.0.0.1:8000"
    return raw.rstrip("/")
