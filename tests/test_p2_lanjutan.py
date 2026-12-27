import socket

import generation
from factories import rpp_model
from helpers import register_user, set_profile, unique_email, upload_sample_module
from routers import modules as modules_router
from soal_import import parse_questions_from_text


def _generate_rpp(client, monkeypatch, module_id, name="Uji"):
    monkeypatch.setattr(
        generation, "generate_rpp_from_module", lambda module_text, cfg: (rpp_model(), "Mock (uji)")
    )
    res = client.post("/api/rpp/generate", json={"module_id": module_id, "nama_dokumen": name})
    assert res.status_code == 200, res.text
    return res.json()


def test_batas_generate_harian_per_akun(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)
    monkeypatch.setenv("MAX_GENERATE_PER_DAY", "2")

    _generate_rpp(client, monkeypatch, module_id, "Kuota Satu")
    _generate_rpp(client, monkeypatch, module_id, "Kuota Dua")

    res = client.post("/api/rpp/generate", json={"module_id": module_id, "nama_dokumen": "Kuota Tiga"})
    assert res.status_code == 429
    assert "Batas generate harian" in res.json()["detail"]

    usage = client.get("/api/usage").json()
    assert usage["today_total"] == 2
    assert usage["today"]["rpp"] == 2
    assert usage["daily_limit"] == 2


def test_riwayat_versi_dokumen_dan_pulihkan(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)
    gen = _generate_rpp(client, monkeypatch, module_id, "Uji Versi")
    doc_id = gen["document_id"]

    detail = client.get(f"/api/documents/{doc_id}").json()
    original = detail["data"]["lampiran"]["ringkasan_materi"]
    assert detail["data"]["identitas"]["topik_materi"] == "Persamaan Linear"
    detail["data"]["lampiran"]["ringkasan_materi"] = "Ringkasan versi kedua."
    res = client.put(f"/api/documents/{doc_id}", json=detail["data"])
    assert res.status_code == 200, res.text

    versions = client.get(f"/api/documents/{doc_id}/versions").json()["versions"]
    assert len(versions) == 1

    res = client.post(f"/api/documents/{doc_id}/versions/{versions[0]['id']}/restore")
    assert res.status_code == 200, res.text
    restored = client.get(f"/api/documents/{doc_id}").json()["data"]
    assert restored["lampiran"]["ringkasan_materi"] == original
    # Versi sebelum dipulihkan ikut tersimpan.
    assert len(client.get(f"/api/documents/{doc_id}/versions").json()["versions"]) == 2


def test_berbagi_dokumen_lewat_tautan_publik(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)
    gen = _generate_rpp(client, monkeypatch, module_id, "Uji Bagikan")
    doc_id = gen["document_id"]

    share = client.post(f"/api/documents/{doc_id}/share")
    assert share.status_code == 200, share.text
    token = share.json()["token"]

    info = client.get(f"/api/share/{token}")
    assert info.status_code == 200
    assert info.json()["title"] == "Persamaan Linear"
    assert "docx" in info.json()["downloads"]

    page = client.get(f"/share/{token}")
    assert page.status_code == 200
    assert "Persamaan Linear" in page.text

    dl = client.get(f"/api/share/{token}/download/docx")
    assert dl.status_code == 200
    assert len(dl.content) > 1000

    assert client.delete(f"/api/documents/{doc_id}/share").status_code == 200
    assert client.get(f"/api/share/{token}").status_code == 404
    assert client.get(f"/share/{token}").status_code == 404


class _FakeResponse:
    def __init__(self, data, content_type="text/plain; charset=utf-8", url="https://example.com/bahan.txt"):
        self._data = data
        self.headers = {"Content-Type": content_type}
        self.status = 200
        self._url = url

    def read(self, n=-1):
        return self._data if n < 0 else self._data[:n]

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_impor_modul_dari_url_dan_tolak_alamat_internal(client, monkeypatch):
    register_user(client)

    bad = client.post("/api/modules/import-url", json={"url": "http://127.0.0.1:8000/rahasia"})
    assert bad.status_code == 400
    bad2 = client.post("/api/modules/import-url", json={"url": "file:///etc/passwd"})
    assert bad2.status_code == 400

    monkeypatch.setattr(
        modules_router.socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )

    text = "Modul matematika tentang persamaan linear untuk kelas X semester satu. " * 3
    monkeypatch.setattr(
        modules_router.urllib.request,
        "urlopen",
        lambda req, timeout=15: _FakeResponse(text.encode("utf-8")),
    )
    res = client.post("/api/modules/import-url", json={"url": "https://example.com/bahan.txt"})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["module"]["filename"] == "bahan.txt"
    assert data["module"]["char_count"] == len(text.strip())

    res2 = client.post("/api/modules/import-url", json={"url": "https://example.com/bahan.txt"})
    assert res2.status_code == 200
    assert res2.json()["cached"] is True


def test_reset_password_lewat_token(client, monkeypatch):
    monkeypatch.setenv("RESET_LINK_DEBUG", "true")
    email = register_user(client)
    client.post("/api/auth/logout")

    res = client.post("/api/auth/forgot-password", json={"email": email})
    assert res.status_code == 200
    token = res.json().get("reset_token")
    assert token

    res = client.post("/api/auth/reset-password", json={"token": token, "new_password": "baru12345"})
    assert res.status_code == 200, res.text

    # Token sekali pakai.
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "lagi12345"}).status_code == 400
    assert client.post("/api/auth/login", json={"email": email, "password": "rahasia123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": email, "password": "baru12345"}).status_code == 200

    # Email tidak terdaftar tetap dapat respons umum tanpa token.
    res = client.post("/api/auth/forgot-password", json={"email": unique_email("tidak-ada")})
    assert res.status_code == 200
    assert "reset_token" not in res.json()


def test_impor_bank_soal_dari_teks(client):
    register_user(client)
    text = (
        "1. Hasil dari 2 + 3 adalah ...\n"
        "A. 4\n"
        "B. 5\n"
        "C. 6\n"
        "D. 7\n"
        "Kunci: B\n"
        "Pembahasan: 2 + 3 = 5.\n\n"
        "2. Berapakah nilai x jika x - 1 = 2?\n"
        "A. 1\n"
        "B. 2\n"
        "C. 3\n"
        "D. 4\n"
        "Jawaban: C\n"
    )
    res = client.post("/api/soal/import", data={"text": text})
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["count"] == 2
    assert out["items"][0]["kunci_jawaban"] == "B"
    assert out["items"][0]["opsi_b"] == "5"
    assert out["items"][0]["pembahasan"] == "2 + 3 = 5."
    assert out["items"][1]["kunci_jawaban"] == "C"


def test_parser_soal_abaikan_teks_tanpa_opsi():
    assert parse_questions_from_text("Teks biasa tanpa nomor dan opsi.") == []
    items = parse_questions_from_text("1. Soal tanpa opsi\nhanya teks")
    assert items == []
