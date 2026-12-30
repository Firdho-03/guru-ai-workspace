"""Cek cepat mode uji lokal: daftar, unggah modul, generate RPP/Soal/PPT/Paket, unduh.

Jalankan setelah `python lokal.py` aktif di terminal lain:
    python cek_lokal.py
Tes memakai akun baru (email acak) sehingga data uji lain tidak terganggu.
"""
import argparse
import sys
import time
from random import randint

try:
    import httpx
except ImportError:
    print("Modul httpx belum ada. Jalankan dulu: pip install httpx")
    raise SystemExit(1)

BASE = "http://127.0.0.1:8000"
MODUL = "sample_modul.pdf"


def main() -> int:
    global MODUL, BASE
    parser = argparse.ArgumentParser(description="Cek cepat mode uji lokal Guru AI Workspace.")
    parser.add_argument("module", nargs="?", default=MODUL, help="Path file modul (default sample_modul.pdf).")
    parser.add_argument("--base", default=BASE, help="Alamat server lokal (default http://127.0.0.1:8000).")
    args = parser.parse_args()
    MODUL = args.module
    BASE = args.base.rstrip("/")
    c = httpx.Client(base_url=BASE, timeout=120)

    def ok(r, name):
        if r.status_code >= 400:
            print(f"GAGAL {name}: {r.status_code} {r.text[:400]}")
            raise SystemExit(1)
        print(f"OK   {name} ({r.status_code})")
        return r

    try:
        ok(c.get("/"), "halaman utama")
        ok(c.get("/static/styles.css"), "styles.css")
        ok(c.get("/static/app.js"), "app.js")
        ok(c.get("/sw.js"), "service worker")
    except httpx.ConnectError:
        print(f"Server belum aktif di {BASE}. Jalankan dulu: python lokal.py")
        return 1

    email = f"uji{int(time.time())}{randint(10, 99)}@contoh.id"
    ok(c.post("/api/auth/register", json={"full_name": "Guru Uji", "email": email, "password": "rahasia123"}), "daftar akun")
    ok(c.get("/api/auth/me"), "sesi login")

    ok(c.post("/api/profile", data={
        "nama_penyusun": "Guru Uji",
        "nip_penyusun": "19800101",
        "satuan_pendidikan": "SMA Uji",
        "tahun_pelajaran": "2026/2027",
        "kota": "Bekasi",
        "nama_kepala_sekolah": "Drs. Kepala",
        "nip_kepala_sekolah": "19700101",
        "instansi": "Dinas Pendidikan",
        "alamat": "Jl. Uji No. 1",
        "kontak": "telp 123",
        "gaya_kop": "formal",
    }), "profil")

    dash = ok(c.get("/api/dashboard/summary"), "dashboard").json()
    print("     provider:", [(p["provider"], p["configured"]) for p in dash["providers"]])
    ok(c.post("/api/system/providers/ping"), "ping provider")

    with open(MODUL, "rb") as f:
        mod = ok(c.post("/api/modules/upload", files={"file": (MODUL, f)}), "unggah modul").json()
    mid = (mod.get("module") or mod)["id"]

    ok(c.post("/api/rpp/generate", json={"module_id": mid, "mata_pelajaran": "", "fase_kelas": "Fase E / Kelas X"}), "generate RPP")
    ok(c.post("/api/soal/generate", json={"module_id": mid, "jumlah_pg": 5, "jumlah_uraian": 2, "jumlah_opsi": 4}), "generate Bank Soal")
    ok(c.post("/api/ppt/generate", json={"module_id": mid, "jumlah_slide": 6, "tema_warna": "emerald"}), "generate PPT")
    ok(c.post("/api/paket/generate", json={"module_id": mid, "jumlah_pg": 4, "jumlah_uraian": 2, "jumlah_slide": 6}), "generate Paket Ajar")

    docs = ok(c.get("/api/documents"), "daftar dokumen").json()
    items = docs.get("documents", docs if isinstance(docs, list) else [])
    if not items:
        print("GAGAL: dokumen kosong")
        return 1
    for d in items:
        for field in ("download_url", "download_xlsx_url", "download_pptx_url", "download_pdf_url", "download_zip_url"):
            url = d.get(field)
            if url:
                rr = c.get(url)
                if rr.status_code != 200:
                    print(f"GAGAL unduh {url}: {rr.status_code}")
                    return 1
    print(f"OK   unduh {len(items)} dokumen beserta seluruh berkasnya")

    rpp_doc = next((d for d in items if d["doc_type"] == "rpp"), None)
    if rpp_doc:
        did = rpp_doc["id"]
        ok(c.get(f"/api/documents/{did}"), "detail dokumen")
        ok(c.post(f"/api/documents/{did}/regenerate-section", json={"bagian": "tujuan_pembelajaran"}), "generate ulang bagian RPP")
        ok(c.post(f"/api/documents/{did}/share"), "buat tautan berbagi")
        ok(c.get(f"/api/documents/{did}/versions"), "riwayat versi")

    ok(c.post("/api/semester/calendar", json={
        "tahun_pelajaran": "2026/2027", "semester": 1,
        "start_date": "2026-07-13", "end_date": "2026-12-18", "holidays": [],
    }), "kalender semester")
    plan = ok(c.post("/api/semester/planning", json={
        "module_id": mid, "semester": 1, "mata_pelajaran": "", "topik": "",
        "fase_kelas": "Fase E / Kelas X", "tahun_pelajaran": "2026/2027",
        "jp_per_topik": 4, "max_topik": 4,
    }), "rencana semester (ATP/Prota/Promes)").json()
    print("     dokumen rencana:", len(plan.get("documents", [])) or list(plan.keys()))

    print("\nSEMUA CEK LOKAL LULUS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
