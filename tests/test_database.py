import auth
import database as db
from helpers import unique_email


def _new_user(prefix="db"):
    email = unique_email(prefix)
    return db.create_user(email, "Guru DB", auth.hash_password("rahasia123"), {"nama_penyusun": "Guru DB"})


def test_pragma_dan_index_aktif():
    with db._connect() as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 30000
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        indexes = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    assert "idx_documents_user_id" in indexes
    assert "idx_modules_user_id" in indexes
    assert "idx_sessions_user_id" in indexes


def test_session_login_kedaluwarsa_dan_logout():
    user = _new_user("sesi")
    db.create_session(user["id"], "token-aktif")
    assert db.get_user_by_session("token-aktif")["id"] == user["id"]

    db.create_session(user["id"], "token-kedaluwarsa", days_valid=-1)
    assert db.get_user_by_session("token-kedaluwarsa") is None

    db.delete_session("token-aktif")
    assert db.get_user_by_session("token-aktif") is None
    assert db.get_user_by_session("") is None


def test_hapus_sesi_kedaluwarsa_dan_semua_sesi_pengguna():
    user = _new_user("bersih")
    db.create_session(user["id"], "token-a")
    db.create_session(user["id"], "token-b")
    db.create_session(user["id"], "token-lama", days_valid=-1)

    assert db.delete_expired_sessions() >= 1
    assert db.get_user_by_session("token-lama") is None
    assert db.get_user_by_session("token-a")["id"] == user["id"]

    assert db.delete_user_sessions(user["id"]) >= 2
    assert db.get_user_by_session("token-a") is None
    assert db.get_user_by_session("token-b") is None


def test_prune_dokumen_lama_dan_simpan_pdf_path():
    user = _new_user("prune")
    ids = []
    for i in range(4):
        saved = db.save_document(
            user_id=user["id"],
            module_id=None,
            doc_type="rpp",
            title=f"Dok {i}",
            mata_pelajaran="Matematika",
            fase_kelas="Fase E",
            provider_used="Mock",
            json_content="{}",
            json_path=f"/tmp/dok{i}.json",
            docx_path=f"/tmp/dok{i}.docx",
        )
        ids.append(saved["id"])

    removed = db.prune_old_documents(user["id"], keep=2)
    assert sorted(d["id"] for d in removed) == sorted(ids[:2])
    assert [d["id"] for d in db.list_documents(user["id"])] == [ids[3], ids[2]]

    db.update_document_json(user["id"], ids[3], "Judul Baru", "IPA", "Fase D", "{}", pdf_path="/tmp/baru.pdf")
    assert db.get_document(user["id"], ids[3])["pdf_path"] == "/tmp/baru.pdf"


def test_modul_terisolasi_per_pengguna_dan_cache():
    owner = _new_user("pemilik")
    other = _new_user("lain")

    module = db.save_module(owner["id"], "modul.pdf", "hash-abc", "1-all", "Teks modul referensi yang cukup panjang.")
    assert db.find_cached_module(owner["id"], "hash-abc", "1-all")["id"] == module["id"]
    assert db.find_cached_module(other["id"], "hash-abc", "1-all") is None
    assert db.get_module(other["id"], module["id"]) is None
    assert db.get_module(owner["id"], module["id"])["filename"] == "modul.pdf"
    assert all(m["id"] != module["id"] for m in db.list_modules(other["id"]))

    assert not db.delete_module(other["id"], module["id"])
    assert db.delete_module(owner["id"], module["id"])


def test_dokumen_terisolasi_dan_statistik():
    owner = _new_user("dok")
    other = _new_user("asing")
    module = db.save_module(owner["id"], "modul.txt", "hash-dok", "all", "Isi modul dokumen uji yang panjang.")

    saved = db.save_document(
        user_id=owner["id"],
        module_id=module["id"],
        doc_type="rpp",
        title="Persamaan Linear",
        mata_pelajaran="Matematika",
        fase_kelas="Fase E",
        provider_used="Mock (model)",
        json_content="{}",
        json_path="/tmp/tidak-ada.json",
        docx_path="/tmp/tidak-ada.docx",
    )

    assert db.get_document(other["id"], saved["id"]) is None
    assert db.list_documents(other["id"], limit=5) == []
    assert db.delete_document(other["id"], saved["id"]) is None

    detail = db.get_document(owner["id"], saved["id"])
    assert detail["title"] == "Persamaan Linear"

    db.update_document_json(owner["id"], saved["id"], "Topik Baru", "IPA", "Fase D", '{"a":1}')
    assert db.get_document(owner["id"], saved["id"])["title"] == "Topik Baru"

    stats = db.get_user_stats(owner["id"])
    assert stats["modules_count"] == 1
    assert stats["rpp_count"] == 1
    assert stats["total_docs"] == 1

    assert db.delete_document(owner["id"], saved["id"])["id"] == saved["id"]
    assert db.get_document(owner["id"], saved["id"]) is None
