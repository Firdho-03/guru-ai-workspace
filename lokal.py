"""Jalankan Guru AI Workspace dalam mode uji lokal (DEMO_MODE).

Mode ini tidak memanggil provider AI luar: hasil generate berupa contoh yang
disusun dari teks modul referensi. Cocok untuk mencoba semua fitur di komputer
sendiri tanpa API key.

Cara pakai:
    python lokal.py              # http://127.0.0.1:8000
    python lokal.py --port 8010
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOKAL_ENV = ROOT / ".env.lokal"

# Nilai bawaan mode uji lokal. Bisa ditimpa lewat .env.lokal atau environment.
DEFAULTS = {
    "DEMO_MODE": "true",
    "COOKIE_SECURE": "false",
    "REGISTRATION_MODE": "open",
    "RATE_LIMIT_ENABLED": "false",
    "ENABLE_API_DOCS": "true",
    "RESET_LINK_DEBUG": "true",
    "AI_CACHE_ENABLED": "false",
    "APP_BASE_URL": "http://127.0.0.1:8000",
    "STORAGE_DIR": ".lokal",
}


def _load_env() -> None:
    from dotenv import dotenv_values

    if LOKAL_ENV.is_file():
        for key, value in dotenv_values(LOKAL_ENV).items():
            if value is not None:
                os.environ[key] = value
    for key, value in DEFAULTS.items():
        os.environ.setdefault(key, value)


def main() -> int:
    parser = argparse.ArgumentParser(description="Jalankan Guru AI Workspace mode uji lokal.")
    parser.add_argument("--host", default="127.0.0.1", help="Alamat bind (default 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8000, help="Port (default 8000).")
    parser.add_argument("--reload", action="store_true", help="Muat ulang otomatis saat kode berubah.")
    args = parser.parse_args()

    os.chdir(ROOT)
    _load_env()
    os.environ["APP_BASE_URL"] = f"http://127.0.0.1:{args.port}"

    try:
        import uvicorn
    except ImportError:
        print("Dependensi belum terpasang. Jalankan dulu:")
        print("  pip install -r requirements.txt")
        return 1

    storage = Path(os.environ["STORAGE_DIR"])
    if not storage.is_absolute():
        storage = ROOT / storage
    storage.mkdir(parents=True, exist_ok=True)

    print("Guru AI Workspace — MODE UJI LOKAL")
    print("  Hasil generate memakai contoh otomatis (tanpa API key).")
    print(f"  Buka: http://127.0.0.1:{args.port}")
    print(f"  Data uji: {storage}")
    print("  Hentikan dengan Ctrl+C.")
    uvicorn.run(
        "server:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        proxy_headers=False,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
