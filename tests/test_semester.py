import io
import zipfile

import generation
import semester
import semester_generation
from factories import deck_model, rpp_model, soal_model
from helpers import register_user, set_profile, upload_sample_module


def _setup(client):
    register_user(client)
    set_profile(client)
    return client


def test_kalender_membagi_minggu_dan_menghitung_hari_efektif():
    holidays = semester.parse_holidays("2026-07-20, Libur sekolah\n2026-07-22, Cuti bersama\nbaris salah")
    assert len(holidays) == 2
    weeks = semester.build_weeks("2026-07-13", "2026-07-26", holidays)
    assert len(weeks) == 2
    assert weeks[0]["minggu_ke"] == 1
    assert weeks[0]["efektif"] is True
    assert weeks[0]["hari_efektif"] == 6
    # Minggu 2: Senin libur, Rabu libur -> 4 hari efektif.
    assert weeks[1]["hari_efektif"] == 4
    assert len(weeks[1]["libur"]) == 2


def test_kalender_minggu_penuh_libur_tidak_efektif():
    holidays = [{"tanggal": f"2026-07-{d:02d}", "keterangan": "Libur"} for d in range(20, 26)]
    weeks = semester.build_weeks("2026-07-20", "2026-07-26", holidays)
    assert len(weeks) == 1
    assert weeks[0]["efektif"] is False
    assert weeks[0]["hari_efektif"] == 0


def test_ekstrak_topik_dan_build_planning():
    text = "Modul Matematika\n1. Persamaan Linear\n2. Sistem Persamaan\n3. Pertidaksamaan\n"
    topics = semester.extract_topics(text)
    assert topics[:3] == ["Persamaan Linear", "Sistem Persamaan", "Pertidaksamaan"]

    weeks = semester.build_weeks("2026-07-13", "2026-09-20", [])
    data = semester.build_planning(
        mata_pelajaran="Matematika",
        fase_kelas="Fase E / Kelas X",
        cp="Peserta didik dapat menyelesaikan persamaan linear. Peserta didik dapat memodelkan masalah.",
        topics=topics,
        semester=1,
        tahun_pelajaran="2026/2027",
        weeks=weeks,
        jp_per_topik=4,
    )
    assert data["identitas"]["mata_pelajaran"] == "Matematika"
    assert len(data["atp"]) == 3
    assert data["atp"][0]["alokasi_jp"] == 4
    assert data["identitas"]["total_jp"] == 12
    promes_materi = [p["materi"] for p in data["promes"]]
    assert any("Sumatif Tengah Semester" in m for m in promes_materi)
    assert any("Sumatif Akhir Semester" in m for m in promes_materi)
    assert all(p["tanggal_mulai"] for p in data["promes"])
    # Promes berurutan menurut minggu.
    minggu = [p["minggu_ke"] for p in data["promes"]]
    assert minggu == sorted(minggu)
    assert len(data["prota"]) == 3


def test_analisis_nilai_dan_predikat():
    students = [{"id": 1, "nis": "1", "nama": "Ani", "kelas": "X"}, {"id": 2, "nis": "2", "nama": "Budi", "kelas": "X"}]
    grades = [
        {"student_id": 1, "mata_pelajaran": "Matematika", "jenis": "Formatif", "nilai": 90, "kktp": 75},
        {"student_id": 1, "mata_pelajaran": "Matematika", "jenis": "Sumatif", "nilai": 80, "kktp": 75},
        {"student_id": 2, "mata_pelajaran": "Matematika", "jenis": "Sumatif", "nilai": 60, "kktp": 75},
    ]
    result = semester.analyze_grades(students, grades, kktp=75)
    assert result["students"][0]["rata_rata"] == 85
    assert result["students"][0]["predikat"] == "B"
    assert result["students"][1]["mapel"][0]["tuntas"] is False
    assert result["tuntas_count"] == 1
    assert result["remedial_count"] == 1
    assert result["mapel"][0]["nilai_tertinggi"] == 85


def test_api_kalender_dan_perencanaan_semester(client):
    _setup(client)
    res = client.post(
        "/api/semester/calendar",
        json={
            "tahun_pelajaran": "2026/2027",
            "semester": 1,
            "start_date": "2026-07-13",
            "end_date": "2026-09-20",
            "holidays": [{"tanggal": "2026-08-17", "keterangan": "HUT RI"}],
        },
    )
    assert res.status_code == 200, res.text
    cal = res.json()
    assert cal["summary"]["minggu_efektif"] >= 9
    assert any(h["tanggal"] == "2026-08-17" for h in cal["calendar"]["holidays"])

    got = client.get("/api/semester/calendar", params={"semester": 1})
    assert got.status_code == 200
    assert got.json()["calendar"]["start_date"] == "2026-07-13"

    bad = client.post(
        "/api/semester/calendar",
        json={"semester": 1, "start_date": "2026-09-20", "end_date": "2026-07-13", "holidays": []},
    )
    assert bad.status_code == 400

    module_id, _ = upload_sample_module(client)
    res = client.post(
        "/api/semester/planning",
        json={
            "module_id": module_id,
            "mata_pelajaran": "Matematika",
            "fase_kelas": "Fase E / Kelas X",
            "semester": 1,
            "tahun_pelajaran": "2026/2027",
            "topik": "Persamaan Linear\nSistem Persamaan\nPertidaksamaan",
            "cp": "Peserta didik dapat menyelesaikan persamaan linear.",
        },
    )
    assert res.status_code == 200, res.text
    out = res.json()
    assert set(out["documents"].keys()) == {"atp", "prota", "promes"}
    for kind in ("atp", "prota", "promes"):
        info = out["documents"][kind]
        docx = client.get(info["download_url"])
        assert docx.status_code == 200
        assert docx.content[:2] == b"PK"
        xlsx = client.get(info["download_xlsx_url"])
        assert xlsx.status_code == 200
        assert xlsx.content[:2] == b"PK"

    docs = client.get("/api/documents").json()["documents"]
    types = {d["doc_type"] for d in docs}
    assert {"atp", "prota", "promes"} <= types


def test_api_siswa_absensi_nilai_dan_rapor(client):
    _setup(client)
    imp = client.post("/api/students/import", json={"text": "NIS,Nama,Kelas,JK\n1001,Ani Putri,X IPA 1,P\n1002,Budi Santoso,X IPA 1,L\n1001,Ani Putri,X IPA 1,P\n"})
    assert imp.status_code == 200, imp.text
    assert imp.json()["added"] == 2
    assert imp.json()["skipped"] == 1
    students = client.get("/api/students").json()["students"]
    assert len(students) == 2
    ids = [s["id"] for s in students]

    add = client.post("/api/students", json={"nis": "1003", "nama": "Citra", "kelas": "X IPA 1"})
    assert add.status_code == 200
    extra_id = add.json()["student"]["id"]
    assert client.delete(f"/api/students/{extra_id}").status_code == 200

    res = client.post(
        "/api/attendance/bulk",
        json={"tanggal": "2026-07-14", "records": [
            {"student_id": ids[0], "status": "hadir"},
            {"student_id": ids[1], "status": "sakit", "keterangan": "Demam"},
        ]},
    )
    assert res.status_code == 200, res.text
    res = client.post(
        "/api/attendance/bulk",
        json={"tanggal": "2026-07-15", "records": [
            {"student_id": ids[0], "status": "hadir"},
            {"student_id": ids[1], "status": "hadir"},
        ]},
    )
    assert res.status_code == 200
    bad = client.post("/api/attendance/bulk", json={"tanggal": "2026-07-15", "records": [{"student_id": ids[0], "status": "bolos"}]})
    assert bad.status_code == 400
    summary = client.get("/api/attendance/summary").json()["summary"]
    by_id = {row["student_id"]: row for row in summary}
    assert by_id[ids[0]]["hadir"] == 2
    assert by_id[ids[1]]["sakit"] == 1
    assert client.get("/api/attendance", params={"tanggal": "2026-07-14"}).json()["attendance"]

    res = client.post(
        "/api/grades/bulk",
        json={"mata_pelajaran": "Matematika", "jenis": "Sumatif", "kktp": 75, "records": [
            {"student_id": ids[0], "nilai": 88},
            {"student_id": ids[1], "nilai": 65},
        ]},
    )
    assert res.status_code == 200, res.text
    res = client.post(
        "/api/grades/bulk",
        json={"mata_pelajaran": "Matematika", "jenis": "Formatif", "kktp": 75, "records": [
            {"student_id": ids[0], "nilai": 92},
        ]},
    )
    assert res.status_code == 200
    too_high = client.post(
        "/api/grades/bulk",
        json={"mata_pelajaran": "Matematika", "records": [{"student_id": ids[0], "nilai": 200}]},
    )
    assert too_high.status_code == 400

    analysis = client.get("/api/grades/analysis", params={"mata_pelajaran": "Matematika", "kktp": 75}).json()
    assert analysis["students"][0]["rata_rata"] == 90
    assert analysis["students"][0]["predikat"] == "A"
    assert analysis["students"][1]["rata_rata"] == 65
    assert analysis["remedial_count"] == 1

    rapor = client.post("/api/rapor/generate", json={"kelas": "X IPA 1", "semester": 1, "kktp": 75})
    assert rapor.status_code == 200, rapor.text
    out = rapor.json()
    assert out["jumlah_siswa"] == 2
    zip_res = client.get(out["download_zip_url"])
    assert zip_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
        names = zf.namelist()
        assert len(names) == 4
        assert sum(1 for n in names if n.endswith(".docx")) == 2
        assert sum(1 for n in names if n.endswith(".pdf")) == 2
        for n in names:
            if n.endswith(".pdf"):
                assert zf.read(n)[:4] == b"%PDF"
    xlsx_res = client.get(out["download_xlsx_url"])
    assert xlsx_res.status_code == 200
    assert xlsx_res.content[:2] == b"PK"


def test_impor_siswa_dari_file_xlsx_csv_dan_template(client):
    _setup(client)
    template = client.get("/api/students/import-template")
    assert template.status_code == 200
    assert template.content[:2] == b"PK"

    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["NIS", "Nama", "Kelas", "JK"])
    ws.append([2001, "Dewi Lestari", "XI IPA 2", "P"])
    ws.append([2002, "Eko Prasetyo", "XI IPA 2", "L"])
    buf = io.BytesIO()
    wb.save(buf)
    res = client.post(
        "/api/students/import-file",
        files={"file": ("siswa.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert res.status_code == 200, res.text
    assert res.json()["added"] == 2

    csv_data = "NIS,Nama,Kelas,JK\n2002,Eko Prasetyo,XI IPA 2,L\n2003,Fajar Nugroho,XI IPA 2,L\n".encode("utf-8")
    res = client.post("/api/students/import-file", files={"file": ("siswa.csv", csv_data, "text/csv")})
    assert res.status_code == 200, res.text
    assert res.json()["added"] == 1
    assert res.json()["skipped"] == 1

    bad = client.post("/api/students/import-file", files={"file": ("siswa.pdf", b"abc", "application/pdf")})
    assert bad.status_code == 400
    empty = client.post("/api/students/import-file", files={"file": ("siswa.csv", b"", "text/csv")})
    assert empty.status_code == 400


def test_rapor_wali_kelas_dan_multi_mapel(client):
    _setup(client)
    client.post("/api/students/import", json={"text": "NIS,Nama,Kelas,JK\n3001,Gita,XI IPS 1,P\n"})
    sid = client.get("/api/students").json()["students"][0]["id"]
    for mapel, nilai in (("Matematika", 82), ("Bahasa Indonesia", 90)):
        res = client.post(
            "/api/grades/bulk",
            json={"mata_pelajaran": mapel, "jenis": "Sumatif", "kktp": 75, "records": [{"student_id": sid, "nilai": nilai}]},
        )
        assert res.status_code == 200
    res = client.post(
        "/api/rapor/generate",
        json={"kelas": "XI IPS 1", "semester": 1, "wali_kelas": "Ibu Sari, S.Pd."},
    )
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["wali_kelas"] == "Ibu Sari, S.Pd."
    siswa = out["data"]["siswa"][0]
    assert {m["mata_pelajaran"] for m in siswa["nilai"]} == {"Matematika", "Bahasa Indonesia"}
    assert siswa["wali_kelas"] == "Ibu Sari, S.Pd."
    assert abs(siswa["rata_rata"] - 86) < 0.01


def test_rapor_tolak_tanpa_siswa(client):
    _setup(client)
    res = client.post("/api/rapor/generate", json={"kelas": "X", "semester": 1})
    assert res.status_code == 400


def test_paket_satu_semester_dengan_ai_mock(client, monkeypatch):
    _setup(client)
    module_id, _ = upload_sample_module(client)
    client.post(
        "/api/semester/calendar",
        json={"semester": 1, "start_date": "2026-07-13", "end_date": "2026-09-20", "holidays": []},
    )
    monkeypatch.setattr(generation, "generate_rpp_from_module", lambda text, cfg: (rpp_model(), "Mock (uji)"))
    monkeypatch.setattr(generation, "generate_soal_from_module", lambda text, cfg: (soal_model(), "Mock (uji)"))
    monkeypatch.setattr(generation, "generate_ppt_from_module", lambda text, cfg: (deck_model(), "Mock (uji)"))

    res = client.post(
        "/api/semester/paket",
        json={
            "module_id": module_id,
            "mata_pelajaran": "Matematika",
            "fase_kelas": "Fase E / Kelas X",
            "semester": 1,
            "topik": "Persamaan Linear\nSistem Persamaan",
            "jumlah_pg": 5,
            "jumlah_uraian": 2,
            "nama_paket": "Paket Semester Uji",
        },
    )
    assert res.status_code == 200, res.text
    out = res.json()
    zip_res = client.get(out["download_zip_url"])
    assert zip_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
        names = zf.namelist()
    assert any("ATP" in n for n in names)
    assert any("PROTA" in n for n in names)
    assert any("PROMES" in n for n in names)
    assert any("RPP" in n or "rpp" in n for n in names)
    assert any(n.endswith(".pptx") for n in names)

    docs = client.get("/api/documents").json()["documents"]
    assert any(d["doc_type"] == "semester" for d in docs)


def test_paket_semester_rollback_saat_ai_gagal(client, monkeypatch):
    _setup(client)
    module_id, _ = upload_sample_module(client)

    def gagal(text, cfg):
        raise RuntimeError("AI uji gagal")

    monkeypatch.setattr(generation, "generate_rpp_from_module", gagal)
    before = client.get("/api/documents").json()["documents"]
    res = client.post(
        "/api/semester/paket",
        json={"module_id": module_id, "mata_pelajaran": "Matematika", "semester": 1, "topik": "A\nB"},
    )
    assert res.status_code == 500
    after = client.get("/api/documents").json()["documents"]
    assert len(after) == len(before)


def test_data_siswa_terpisah_antar_akun(client):
    _setup(client)
    client.post("/api/students", json={"nama": "Siswa Akun Satu", "kelas": "X"})
    client.post("/api/auth/logout")
    register_user(client)
    assert client.get("/api/students").json()["students"] == []
    assert client.get("/api/semester/calendar").json()["calendar"] is None
    assert semester_generation.PLAN_KINDS  # modul siap dipakai
