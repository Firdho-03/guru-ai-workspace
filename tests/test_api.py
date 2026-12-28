from pathlib import Path

import generation
import rate_limit
from routers import editors as editors_router
from factories import deck_model, rpp_model
from helpers import INVITE_CODE, profile_form, register_user, set_profile, unique_email, upload_sample_module


def test_security_headers_terpasang(client):
    res = client.get("/")
    assert res.status_code == 200
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "content-security-policy" in res.headers
    assert "frame-ancestors 'none'" in res.headers["content-security-policy"]


def test_index_memakai_sri_pada_aset_cdn():
    html = Path("static/index.html").read_text(encoding="utf-8")
    assert html.count("integrity=\"sha384-") >= 3
    assert 'crossorigin="anonymous"' in html


def test_registrasi_wajib_kode_undangan(client):
    register_user(client)  # pastikan sudah ada pengguna

    body = {
        "full_name": "Guru Baru",
        "email": unique_email("tanpa-kode"),
        "password": "rahasia123",
        "invite_code": "",
    }
    assert client.post("/api/auth/register", json=body).status_code == 403

    body["invite_code"] = "kode-salah"
    body["email"] = unique_email("kode-salah")
    assert client.post("/api/auth/register", json=body).status_code == 403

    body["invite_code"] = INVITE_CODE
    body["email"] = unique_email("kode-benar")
    assert client.post("/api/auth/register", json=body).status_code == 200


def test_mode_registrasi_closed_dan_open(client, monkeypatch):
    monkeypatch.setenv("REGISTRATION_MODE", "closed")
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Guru Tutup",
            "email": unique_email("tutup"),
            "password": "rahasia123",
            "invite_code": INVITE_CODE,
        },
    )
    assert res.status_code == 403

    monkeypatch.setenv("REGISTRATION_MODE", "open")
    email = unique_email("terbuka")
    res = client.post(
        "/api/auth/register",
        json={"full_name": "Guru Buka", "email": email, "password": "rahasia123", "invite_code": ""},
    )
    assert res.status_code == 200


def test_registrasi_email_ganda_ditolak(client):
    email = register_user(client)
    res = client.post(
        "/api/auth/register",
        json={"full_name": "Guru Ganda", "email": email, "password": "rahasia123", "invite_code": INVITE_CODE},
    )
    assert res.status_code == 409


def test_logout_dari_semua_perangkat(client):
    register_user(client)
    assert client.get("/api/auth/me").status_code == 200
    res = client.post("/api/auth/logout-all")
    assert res.status_code == 200
    assert res.json()["status"] == "logged_out_all"
    assert client.get("/api/auth/me").status_code == 401


def test_dokumentasi_api_dan_body_besar_ditutup(client):
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404

    huge = '{"email":"' + ("a" * (1024 * 1024)) + '","password":"x"}'
    res = client.post("/api/auth/login", content=huge, headers={"Content-Type": "application/json"})
    assert res.status_code == 413


def test_login_logout_dan_me(client):
    email = register_user(client)

    res = client.post("/api/auth/logout")
    assert res.status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    assert client.post("/api/auth/login", json={"email": email, "password": "salah"}).status_code == 401

    res = client.post("/api/auth/login", json={"email": email, "password": "rahasia123"})
    assert res.status_code == 200
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == email


def test_rate_limit_login_menolak_permintaan_berlebih(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.reset()
    try:
        payload = {"email": "tidak-ada@example.com", "password": "rahasia123"}
        for _ in range(10):
            assert client.post("/api/auth/login", json=payload).status_code == 401
        res = client.post("/api/auth/login", json=payload)
        assert res.status_code == 429
        assert "Retry-After" in res.headers
    finally:
        rate_limit.reset()


def test_profil_tersimpan(client):
    register_user(client)
    set_profile(client, satuan="SMA Negeri 1 Uji", penyusun="Siti Rahma, S.Pd.")

    res = client.get("/api/profile")
    assert res.status_code == 200
    data = res.json()
    assert data["satuan_pendidikan"] == "SMA Negeri 1 Uji"
    assert data["kop_surat"]["instansi"] == "DINAS PENDIDIKAN"
    assert data["kop_surat"]["gaya_kop"] == "formal"

    form = profile_form()
    form["gaya_kop"] = "ringkas"
    res = client.post("/api/profile", data=form)
    assert res.status_code == 200, res.text
    assert res.json()["profile"]["kop_surat"]["gaya_kop"] == "ringkas"

    form["gaya_kop"] = "tidak-dikenal"
    res = client.post("/api/profile", data=form)
    assert res.status_code == 200, res.text
    assert res.json()["profile"]["kop_surat"]["gaya_kop"] == "formal"


def test_logo_validasi_magic_bytes_dan_hapus_lewat_ui(client):
    register_user(client)
    set_profile(client)

    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    res = client.post(
        "/api/profile",
        data=profile_form(),
        files={"logo_kiri": ("logo.png", png, "image/png")},
    )
    assert res.status_code == 200, res.text
    logo_path = res.json()["profile"]["kop_surat"]["logo_kiri"]
    assert logo_path.endswith("logo_kiri.png")
    assert Path(logo_path).is_file()

    bad = client.post(
        "/api/profile",
        data=profile_form(),
        files={"logo_kanan": ("palsu.jpg", b"bukan gambar", "image/jpeg")},
    )
    assert bad.status_code == 400

    data = profile_form()
    data["hapus_logo_kiri"] = "true"
    res = client.post("/api/profile", data=data)
    assert res.status_code == 200, res.text
    assert res.json()["profile"]["kop_surat"]["logo_kiri"] == ""
    assert not Path(logo_path).exists()


def test_upload_modul_txt_dan_cache(client):
    register_user(client)
    module_id, text = upload_sample_module(client)
    assert module_id > 0

    text2 = text
    res = client.post(
        "/api/modules/upload",
        files={"file": ("modul.txt", text2.encode("utf-8"), "text/plain")},
        data={"start_page": "1"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["cached"] is True
    assert data["module"]["id"] == module_id
    assert data["module"]["char_count"] == len(text)


def test_generate_rpp_dengan_ai_mock_dan_unduh(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)

    monkeypatch.setattr(
        generation, "generate_rpp_from_module", lambda module_text, cfg: (rpp_model(), "Mock (model-uji)")
    )
    res = client.post("/api/rpp/generate", json={"module_id": module_id, "nama_dokumen": "Uji RPP"})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["provider_used"] == "Mock (model-uji)"
    assert data["docx_filename"] == "Uji_RPP.docx"
    assert data["pdf_filename"] == "Uji_RPP.pdf"

    download = client.get(data["download_url"])
    assert download.status_code == 200
    assert len(download.content) > 1000

    pdf_download = client.get(data["download_pdf_url"])
    assert pdf_download.status_code == 200
    assert pdf_download.content[:5] == b"%PDF-"

    docs = client.get("/api/documents").json()["documents"]
    assert any(d["id"] == data["document_id"] and d["doc_type"] == "rpp" for d in docs)


def test_regenerate_bagian_rpp_memperbarui_data_dan_pdf(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)
    monkeypatch.setattr(
        generation, "generate_rpp_from_module", lambda module_text, cfg: (rpp_model(), "Mock (model-uji)")
    )
    gen = client.post("/api/rpp/generate", json={"module_id": module_id, "nama_dokumen": "Uji Regen"})
    assert gen.status_code == 200, gen.text
    doc_id = gen.json()["document_id"]

    def regen_mock(module_text, rpp_data, bagian, cfg):
        assert bagian == "ringkasan_materi"
        payload = rpp_data.model_dump()
        payload["lampiran"]["ringkasan_materi"] = "Ringkasan baru hasil AI."
        return type(rpp_data).model_validate(payload), "Mock (model-uji)"

    monkeypatch.setattr(editors_router, "regenerate_rpp_section", regen_mock)
    res = client.post(f"/api/documents/{doc_id}/regenerate-section", json={"bagian": "ringkasan_materi"})
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["data"]["lampiran"]["ringkasan_materi"] == "Ringkasan baru hasil AI."
    assert out["provider_used"] == "Mock (model-uji)"

    detail = client.get(f"/api/documents/{doc_id}")
    assert detail.json()["data"]["lampiran"]["ringkasan_materi"] == "Ringkasan baru hasil AI."
    pdf = client.get(out["download_pdf_url"])
    assert pdf.status_code == 200
    assert pdf.content[:5] == b"%PDF-"

    bad = client.post(f"/api/documents/{doc_id}/regenerate-section", json={"bagian": "tidak_ada"})
    assert bad.status_code == 500 or bad.status_code == 400


def test_paket_gagal_di_tengah_tidak_meninggalkan_dokumen_atau_file(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)

    def gagal_soal(module_text, cfg):
        raise RuntimeError("Provider uji gagal")

    monkeypatch.setattr(
        generation, "generate_rpp_from_module", lambda module_text, cfg: (rpp_model(), "Mock (model-uji)")
    )
    monkeypatch.setattr(generation, "generate_soal_from_module", gagal_soal)

    before = client.get("/api/documents").json()["documents"]
    user_id = client.get("/api/auth/me").json()["user"]["id"]

    res = client.post(
        "/api/paket/generate",
        json={"module_id": module_id, "jumlah_pg": 5, "jumlah_uraian": 2, "nama_paket": "Uji Paket"},
    )
    assert res.status_code == 500
    assert "Provider uji gagal" in res.json()["detail"]

    after = client.get("/api/documents").json()["documents"]
    assert len(after) == len(before)

    user_output_dir = Path("output") / f"user_{user_id}"
    leftover = [p for p in user_output_dir.rglob("*") if p.is_file()] if user_output_dir.exists() else []
    assert leftover == []


def test_paket_sukses_membuat_zip_dan_semua_dokumen(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)

    monkeypatch.setattr(
        generation, "generate_rpp_from_module", lambda module_text, cfg: (rpp_model(), "Mock (model-uji)")
    )
    monkeypatch.setattr(
        generation, "generate_soal_from_module", lambda module_text, cfg: (__import__("factories").soal_model(), "Mock (model-uji)")
    )
    monkeypatch.setattr(
        generation, "generate_ppt_from_module", lambda module_text, cfg: (deck_model(), "Mock (model-uji)")
    )

    res = client.post(
        "/api/paket/generate",
        json={"module_id": module_id, "jumlah_pg": 5, "jumlah_uraian": 2, "nama_paket": "Paket Sukses"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["zip_filename"] == "Paket_Sukses.zip"

    zip_res = client.get(data["download_zip_url"])
    assert zip_res.status_code == 200
    assert zip_res.content[:2] == b"PK"

    docs = client.get("/api/documents").json()["documents"]
    doc_types = sorted(d["doc_type"] for d in docs)
    assert doc_types.count("rpp") >= 1
    assert doc_types.count("soal") >= 1
    assert doc_types.count("ppt") >= 1
    assert "paket" in doc_types
