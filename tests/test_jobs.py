import time

import generation
from factories import deck_model, rpp_model, soal_model
from helpers import register_user, set_profile, upload_sample_module


def _wait_job(client, job_id, timeout=20.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        res = client.get(f"/api/jobs/{job_id}")
        assert res.status_code == 200, res.text
        last = res.json()
        if last["status"] in ("done", "error"):
            return last
        time.sleep(0.05)
    raise AssertionError(f"Job tidak selesai dalam {timeout} detik: {last}")


def test_job_rpp_antrian_selesai_dan_hasil_bisa_diunduh(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)
    monkeypatch.setattr(
        generation, "generate_rpp_from_module", lambda module_text, cfg: (rpp_model(), "Mock (model-uji)")
    )

    res = client.post("/api/jobs/rpp", json={"module_id": module_id, "nama_dokumen": "Job RPP"})
    assert res.status_code == 202, res.text
    body = res.json()
    assert body["status"] in ("queued", "running", "done")
    assert body["job_id"]

    job = _wait_job(client, body["job_id"])
    assert job["status"] == "done", job
    result = job["result"]
    assert result["docx_filename"] == "Job_RPP.docx"
    assert result["pdf_filename"] == "Job_RPP.pdf"
    assert client.get(result["download_url"]).status_code == 200
    assert client.get(result["download_pdf_url"]).status_code == 200


def test_job_gagal_mengembalikan_pesan_error(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)

    def gagal(module_text, cfg):
        raise RuntimeError("Provider uji gagal")

    monkeypatch.setattr(generation, "generate_rpp_from_module", gagal)
    res = client.post("/api/jobs/rpp", json={"module_id": module_id})
    assert res.status_code == 202
    job = _wait_job(client, res.json()["job_id"])
    assert job["status"] == "error"
    assert "Provider uji gagal" in job["error"]


def test_job_only_bisa_dilihat_pemiliknya(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)
    monkeypatch.setattr(
        generation, "generate_ppt_from_module", lambda module_text, cfg: (deck_model(), "Mock (model-uji)")
    )

    res = client.post("/api/jobs/ppt", json={"module_id": module_id})
    assert res.status_code == 202
    job_id = res.json()["job_id"]
    assert _wait_job(client, job_id)["status"] == "done"

    client.post("/api/auth/logout")
    register_user(client)
    other = client.get(f"/api/jobs/{job_id}")
    assert other.status_code == 404


def test_job_paket_dan_soal_berjalan_di_antrian(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)
    monkeypatch.setattr(
        generation, "generate_rpp_from_module", lambda module_text, cfg: (rpp_model(), "Mock (model-uji)")
    )
    monkeypatch.setattr(
        generation, "generate_soal_from_module", lambda module_text, cfg: (soal_model(), "Mock (model-uji)")
    )
    monkeypatch.setattr(
        generation, "generate_ppt_from_module", lambda module_text, cfg: (deck_model(), "Mock (model-uji)")
    )

    res = client.post(
        "/api/jobs/paket",
        json={"module_id": module_id, "jumlah_pg": 5, "jumlah_uraian": 2, "nama_paket": "Job Paket"},
    )
    assert res.status_code == 202, res.text
    job = _wait_job(client, res.json()["job_id"], timeout=30)
    assert job["status"] == "done", job
    assert job["result"]["zip_filename"] == "Job_Paket.zip"
    assert client.get(job["result"]["download_zip_url"]).status_code == 200

    soal_res = client.post("/api/jobs/soal", json={"module_id": module_id, "jumlah_pg": 5, "jumlah_uraian": 2})
    assert soal_res.status_code == 202
    soal_job = _wait_job(client, soal_res.json()["job_id"])
    assert soal_job["status"] == "done", soal_job
    assert soal_job["result"]["download_xlsx_url"]


def test_upload_modul_mode_async_lewat_antrian_ocr(client):
    register_user(client)
    text = "Modul uji antrian OCR berisi materi persamaan linear untuk kelas sepuluh. " * 3
    res = client.post(
        "/api/modules/upload",
        files={"file": ("modul_async.txt", text.strip().encode("utf-8"), "text/plain")},
        data={"start_page": "1", "async_mode": "true"},
    )
    assert res.status_code == 202, res.text
    job = _wait_job(client, res.json()["job_id"])
    assert job["status"] == "done", job
    assert job["result"]["module"]["filename"] == "modul_async.txt"
    assert job["result"]["cached"] is False

    modules = client.get("/api/modules").json()["modules"]
    assert any(m["filename"] == "modul_async.txt" for m in modules)
