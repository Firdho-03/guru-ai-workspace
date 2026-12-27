import generation
from factories import rpp_model
from helpers import register_user, set_profile, upload_sample_module


def test_audit_log_mencatat_aktivitas_akun(client, monkeypatch):
    monkeypatch.setattr(
        generation, "generate_rpp_from_module", lambda module_text, cfg: (rpp_model(), "Mock (audit-uji)")
    )
    email = register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)
    client.post("/api/rpp/generate", json={"module_id": module_id})

    res = client.get("/api/audit-logs?limit=30")
    assert res.status_code == 200
    logs = res.json()["logs"]
    actions = [item["action"] for item in logs]
    assert "register" in actions
    assert "profile_update" in actions
    assert "module_upload" in actions
    assert "generate_rpp" in actions
    assert "login_failed" not in actions

    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": email, "password": "salah"})
    client.post("/api/auth/login", json={"email": email, "password": "rahasia123"})
    actions = [item["action"] for item in client.get("/api/audit-logs").json()["logs"]]
    assert "logout" in actions
    assert "login" in actions
    assert "login_failed" in actions

    # Akun lain tidak melihat aktivitas akun pertama.
    client.post("/api/auth/logout")
    register_user(client)
    other_logs = client.get("/api/audit-logs").json()["logs"]
    assert all(item["action"] != "logout_all" for item in other_logs)
    assert len(other_logs) <= 3


def test_cache_ai_menghindari_panggilan_ulang_dan_aktif_lewat_env(client, monkeypatch):
    register_user(client)
    set_profile(client)
    module_id, _ = upload_sample_module(client)

    calls = {"n": 0}

    def fake_rpp(module_text, cfg):
        calls["n"] += 1
        return rpp_model(), "Mock (cache-uji)"

    monkeypatch.setattr(generation, "generate_rpp_from_module", fake_rpp)
    monkeypatch.setenv("AI_CACHE_ENABLED", "true")

    first = client.post("/api/rpp/generate", json={"module_id": module_id, "nama_dokumen": "Cache Satu"})
    assert first.status_code == 200, first.text
    second = client.post("/api/rpp/generate", json={"module_id": module_id, "nama_dokumen": "Cache Dua"})
    assert second.status_code == 200, second.text
    assert calls["n"] == 1
    assert second.json()["data"]["identitas"]["topik_materi"] == first.json()["data"]["identitas"]["topik_materi"]

    # Parameter berbeda memakai panggilan AI baru.
    third = client.post(
        "/api/rpp/generate",
        json={"module_id": module_id, "nama_dokumen": "Cache Tiga", "fase_kelas": "Fase F / Kelas XI"},
    )
    assert third.status_code == 200, third.text
    assert calls["n"] == 2

    monkeypatch.setenv("AI_CACHE_ENABLED", "false")
    fourth = client.post("/api/rpp/generate", json={"module_id": module_id, "nama_dokumen": "Cache Empat"})
    assert fourth.status_code == 200, fourth.text
    assert calls["n"] == 3
