import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Jalankan aplikasi di folder sandbox agar test tidak mengubah data proyek asli.
_SANDBOX = Path(tempfile.mkdtemp(prefix="guru_ai_test_"))
shutil.copytree(ROOT / "templates", _SANDBOX / "templates")
shutil.copytree(ROOT / "static", _SANDBOX / "static")
os.chdir(_SANDBOX)

os.environ["COOKIE_SECURE"] = "false"
os.environ["REGISTRATION_MODE"] = "invite"
os.environ["REGISTRATION_INVITE_CODE"] = "undangan-uji"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["MAX_MODULE_TEXT_CHARS"] = "60000"
os.environ["AI_CACHE_ENABLED"] = "false"

import database as db  # noqa: E402

db.DB_PATH = str(_SANDBOX / "data" / "guru_ai.db")
db.init_db()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402


@pytest.fixture()
def client():
    with TestClient(server.app) as c:
        yield c
