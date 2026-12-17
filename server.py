import datetime
import hashlib
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import auth
import database as db
from ai_generator import generate_rpp_from_module
from buat_template import create_starter_template
from exporter import export_rpp_to_docx, resolve_unique_output_paths, sanitize_filename
from pdf_extractor import SUPPORTED_EXTENSIONS, extract_document_text
from ppt_exporter import export_ppt_to_pdf, export_ppt_to_pptx, resolve_unique_ppt_paths
from ppt_generator import generate_ppt_from_module
from ppt_schemas import DeckPresentasi
from profil_manager import load_profile as load_legacy_profile
from schemas import ModulAjarRPP
from soal_exporter import (
    export_soal_to_docx,
    export_soal_to_xlsx,
    resolve_unique_soal_paths,
)
from soal_generator import generate_soal_from_module
from soal_schemas import PaketBankSoal

load_dotenv()

TEMPLATE_PATH = "templates/template_rpp.docx"
LOGO_BASE_DIR = os.path.join("config", "logos")
SESSION_COOKIE_NAME = "guru_ai_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

MAX_MODULE_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_LOGO_BYTES = 3 * 1024 * 1024     # 3 MB

BULAN_ID = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

app = FastAPI(title="Guru AI Workspace", version="0.6.0")

os.makedirs("static", exist_ok=True)
os.makedirs("output", exist_ok=True)
os.makedirs(LOGO_BASE_DIR, exist_ok=True)
db.init_db()
if not os.path.exists(TEMPLATE_PATH):
    create_starter_template(TEMPLATE_PATH)

app.mount("/static", StaticFiles(directory="static"), name="static")


# ================= HELPERS =================

def _today_indonesian() -> str:
    now = datetime.datetime.now()
    return f"{now.day} {BULAN_ID[now.month]} {now.year}"


def _default_profile(nama_penyusun: str = "") -> dict:
    return {
        "nama_penyusun": nama_penyusun,
        "nip_penyusun": "-",
        "satuan_pendidikan": "",
        "tahun_pelajaran": "2026/2027",
        "kota": "Bekasi",
        "nama_kepala_sekolah": "........................................",
        "nip_kepala_sekolah": "-",
        "kop_surat": {
            "instansi": "",
            "nama_sekolah": "",
            "alamat": "",
            "kontak": "",
            "logo_kiri": "",
            "logo_kanan": "",
        },
    }


def _parse_user_profile(user: dict) -> dict:
    base = _default_profile(user.get("full_name", ""))
    try:
        saved = json.loads(user.get("profile_json") or "{}")
        if isinstance(saved, dict) and saved:
            base.update({k: v for k, v in saved.items() if k != "kop_surat"})
            if isinstance(saved.get("kop_surat"), dict):
                base["kop_surat"].update(saved["kop_surat"])
    except Exception:
        pass
    return base


def _require_complete_profile(user: dict) -> dict:
    profile = _parse_user_profile(user)
    if not profile.get("nama_penyusun") or not profile.get("satuan_pendidikan"):
        raise HTTPException(
            status_code=400,
            detail="Lengkapi dulu Profil Guru & Satuan Pendidikan pada pengaturan Kop & Identitas.",
        )
    return profile


def _user_output_dir(user_id: int) -> str:
    path = os.path.join("output", f"user_{user_id}")
    os.makedirs(path, exist_ok=True)
    return path


def _user_logo_dir(user_id: int) -> str:
    path = os.path.join(LOGO_BASE_DIR, f"user_{user_id}")
    os.makedirs(path, exist_ok=True)
    return path


def _set_session_cookie(response: Response, token: str):
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=60 * 60 * 24 * 14,
        path="/",
    )


def get_current_user(request: Request) -> dict:
    token = request.cookies.get(SESSION_COOKIE_NAME, "")
    user = db.get_user_by_session(token)
    if not user:
        raise HTTPException(status_code=401, detail="Sesi belum login atau sudah kedaluwarsa.")
    return user


def _decorate_doc(d: dict) -> dict:
    primary_path = d.get("zip_path") or d.get("docx_path") or d.get("pptx_path") or ""
    d["display_filename"] = os.path.basename(primary_path) if primary_path else "-"
    d["download_url"] = f"/api/documents/{d['id']}/download" if d.get("docx_path") else ""
    d["download_xlsx_url"] = f"/api/documents/{d['id']}/download-xlsx" if d.get("xlsx_path") else ""
    d["download_pptx_url"] = f"/api/documents/{d['id']}/download-pptx" if d.get("pptx_path") else ""
    d["download_pdf_url"] = f"/api/documents/{d['id']}/download-pdf" if d.get("pdf_path") else ""
    d["download_zip_url"] = f"/api/documents/{d['id']}/download-zip" if d.get("zip_path") else ""
    return d


def _enforce_user_identity(rpp_result: ModulAjarRPP, cfg: dict):
    rpp_result.identitas.nama_penyusun = cfg["nama_penyusun"]
    rpp_result.identitas.satuan_pendidikan = cfg["satuan_pendidikan"]
    rpp_result.identitas.tahun_pelajaran = cfg["tahun_pelajaran"]
    rpp_result.identitas.fase_kelas = cfg["fase_kelas"]
    rpp_result.identitas.alokasi_waktu = cfg["alokasi_waktu"]
    rpp_result.identitas.model_pembelajaran = cfg["model_pembelajaran"]
    rpp_result.identitas.target_peserta_didik = cfg["target_peserta_didik"]
    if cfg.get("mata_pelajaran"):
        rpp_result.identitas.mata_pelajaran = cfg["mata_pelajaran"]
    if cfg.get("topik_materi"):
        rpp_result.identitas.topik_materi = cfg["topik_materi"]
    rpp_result.penandatangan.kota_tanggal = cfg["kota_tanggal"]
    rpp_result.penandatangan.nama_kepala_sekolah = cfg["nama_kepala_sekolah"]
    rpp_result.penandatangan.nip_kepala_sekolah = cfg["nip_kepala_sekolah"]
    rpp_result.penandatangan.nip_penyusun = cfg["nip_penyusun"]


def _enforce_soal_identity(soal_result: PaketBankSoal, cfg: dict):
    soal_result.identitas.nama_penyusun = cfg["nama_penyusun"]
    soal_result.identitas.satuan_pendidikan = cfg["satuan_pendidikan"]
    soal_result.identitas.tahun_pelajaran = cfg["tahun_pelajaran"]
    soal_result.identitas.fase_kelas = cfg["fase_kelas"]
    soal_result.identitas.jenis_asesmen = cfg["jenis_asesmen"]
    soal_result.identitas.alokasi_waktu = cfg["alokasi_waktu"]
    if cfg.get("mata_pelajaran"):
        soal_result.identitas.mata_pelajaran = cfg["mata_pelajaran"]
    if cfg.get("topik_materi"):
        soal_result.identitas.topik_materi = cfg["topik_materi"]
    soal_result.penandatangan.kota_tanggal = cfg["kota_tanggal"]
    soal_result.penandatangan.nama_kepala_sekolah = cfg["nama_kepala_sekolah"]
    soal_result.penandatangan.nip_kepala_sekolah = cfg["nip_kepala_sekolah"]
    soal_result.penandatangan.nip_penyusun = cfg["nip_penyusun"]


def _enforce_ppt_identity(deck_result: DeckPresentasi, cfg: dict):
    deck_result.nama_penyusun = cfg["nama_penyusun"]
    deck_result.satuan_pendidikan = cfg["satuan_pendidikan"]
    deck_result.tahun_pelajaran = cfg["tahun_pelajaran"]
    deck_result.fase_kelas = cfg["fase_kelas"]
    deck_result.tema_warna = cfg["tema_warna"]
    if cfg.get("mata_pelajaran"):
        deck_result.mata_pelajaran = cfg["mata_pelajaran"]


def _resolve_unique_paket_paths(output_dir: str, custom_name: str, mapel: str, topik: str):
    os.makedirs(output_dir, exist_ok=True)
    base = sanitize_filename(custom_name) if custom_name.strip() else sanitize_filename(f"PaketAjar_{mapel}_{topik}")
    candidate = base
    counter = 2
    while any(os.path.exists(os.path.join(output_dir, f"{candidate}{ext}")) for ext in (".zip", ".json")):
        candidate = f"{base}_{counter}"
        counter += 1
    return (
        os.path.join(output_dir, f"{candidate}.json"),
        os.path.join(output_dir, f"{candidate}.zip"),
    )


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 10:
        return "***"
    return f"{key[:4]}...{key[-4:]}"


def _get_provider_summary() -> list:
    specs = [
        (
            "Groq",
            "Prioritas 1 · Inferensi Cepat",
            os.getenv("GROQ_API_KEY", "").strip(),
            os.getenv("GROQ_MODELS", "openai/gpt-oss-120b,qwen/qwen3.8-27b,openai/gpt-oss-20b"),
        ),
        (
            "OpenRouter",
            "Prioritas 2 · Cadangan Gratis",
            os.getenv("OPENROUTER_API_KEY", "").strip(),
            os.getenv("OPENROUTER_MODELS", "google/gemma-4-31b-it:free,nvidia/nemotron-3-ultra-550b-a55b:free"),
        ),
        (
            "DeepSeek",
            "Prioritas 3 · Cadangan Stabil",
            os.getenv("DEEPSEEK_API_KEY", "").strip(),
            os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        ),
        (
            "Gemini",
            "Prioritas 4 · Skema Native",
            os.getenv("GEMINI_API_KEY", "").strip(),
            os.getenv("GEMINI_MODELS", "gemini-3.8-flash,gemini-3.7-flash,gemini-3.5-flash"),
        ),
    ]
    out = []
    for name, role, key, models_raw in specs:
        models = [m.strip() for m in models_raw.split(",") if m.strip()]
        out.append({
            "provider": name,
            "role": role,
            "configured": bool(key),
            "key_preview": _mask_key(key),
            "models": models,
        })
    return out


def _ping_one_provider(name: str, key: str) -> dict:
    if not key:
        return {"provider": name, "status": "unconfigured", "latency_ms": 0, "message": "Belum dikonfigurasi"}

    headers = {"User-Agent": "GuruAI-Workspace/0.6"}
    if name == "Groq":
        url = "https://api.groq.com/openai/v1/models"
        headers["Authorization"] = f"Bearer {key}"
    elif name == "OpenRouter":
        url = "https://openrouter.ai/api/v1/models"
        headers["Authorization"] = f"Bearer {key}"
    elif name == "DeepSeek":
        url = "https://api.deepseek.com/models"
        headers["Authorization"] = f"Bearer {key}"
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={key}"

    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=8) as resp:
            ms = int((time.time() - t0) * 1000)
            return {"provider": name, "status": "ok", "latency_ms": ms, "message": f"HTTP {resp.status} · Terhubung"}
    except urllib.error.HTTPError as he:
        ms = int((time.time() - t0) * 1000)
        return {"provider": name, "status": "error", "latency_ms": ms, "message": f"HTTP {he.code} · {he.reason}"}
    except Exception as exc:
        ms = int((time.time() - t0) * 1000)
        return {"provider": name, "status": "error", "latency_ms": ms, "message": str(exc)[:75]}


# ================= REQUEST SCHEMAS =================

class RegisterRequest(BaseModel):
    full_name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class GenerateRPPRequest(BaseModel):
    module_id: int
    mata_pelajaran: str = ""
    topik_materi: str = ""
    fase_kelas: str = "Fase E / Kelas X"
    alokasi_waktu: str = "2 JP (2 x 45 Menit)"
    model_pembelajaran: str = "Problem Based Learning (PBL)"
    target_peserta_didik: str = "Peserta didik reguler / tipikal"
    kota_tanggal: str = ""
    nama_dokumen: str = ""


class GenerateSoalRequest(BaseModel):
    module_id: int
    jenis_asesmen: str = "Asesmen Sumatif Lingkup Materi"
    mata_pelajaran: str = ""
    topik_materi: str = ""
    fase_kelas: str = "Fase E / Kelas X"
    alokasi_waktu: str = "60 Menit"
    jumlah_pg: int = 10
    jumlah_opsi: int = 4
    jumlah_uraian: int = 5
    tingkat_kesulitan: str = "Proporsional (Mudah 30%, Sedang 50%, HOTS/Sukar 20%)"
    referensi_soal_lama: str = ""
    kota_tanggal: str = ""
    nama_dokumen: str = ""


class GeneratePPTRequest(BaseModel):
    module_id: int
    mata_pelajaran: str = ""
    topik_materi: str = ""
    fase_kelas: str = "Fase E / Kelas X"
    jumlah_slide: int = 8
    tema_warna: str = "navy"
    gaya_penyampaian: str = "Interaktif & Komunikatif (cocok untuk diskusi kelas)"
    nama_dokumen: str = ""


class GeneratePaketRequest(BaseModel):
    module_id: int
    mata_pelajaran: str = ""
    topik_materi: str = ""
    fase_kelas: str = "Fase E / Kelas X"
    nama_paket: str = ""
    alokasi_waktu_rpp: str = "2 JP (2 x 45 Menit)"
    model_pembelajaran: str = "Problem Based Learning (PBL)"
    jumlah_pg: int = 10
    jumlah_opsi: int = 4
    jumlah_uraian: int = 5
    jumlah_slide: int = 8
    tema_warna: str = "navy"


# ================= INTERNAL GENERATION RUNNERS =================

def _run_rpp_job(user_id: int, profile: dict, module: dict, req: GenerateRPPRequest):
    kota_tgl = req.kota_tanggal.strip() or f"{profile.get('kota', 'Bekasi')}, {_today_indonesian()}"
    cfg = {
        "nama_penyusun": profile["nama_penyusun"],
        "nip_penyusun": profile.get("nip_penyusun", "-"),
        "satuan_pendidikan": profile["satuan_pendidikan"],
        "tahun_pelajaran": profile.get("tahun_pelajaran", "2026/2027"),
        "mata_pelajaran": req.mata_pelajaran.strip(),
        "fase_kelas": req.fase_kelas.strip() or "Fase E / Kelas X",
        "topik_materi": req.topik_materi.strip(),
        "alokasi_waktu": req.alokasi_waktu.strip() or "2 JP (2 x 45 Menit)",
        "model_pembelajaran": req.model_pembelajaran.strip() or "Problem Based Learning (PBL)",
        "target_peserta_didik": req.target_peserta_didik.strip() or "Peserta didik reguler / tipikal",
        "kota_tanggal": kota_tgl,
        "nama_kepala_sekolah": profile.get("nama_kepala_sekolah", "........................................"),
        "nip_kepala_sekolah": profile.get("nip_kepala_sekolah", "-"),
    }
    rpp_result, used_provider = generate_rpp_from_module(module["extracted_text"], cfg)
    _enforce_user_identity(rpp_result, cfg)

    json_path, docx_path = resolve_unique_output_paths(
        output_dir=_user_output_dir(user_id),
        custom_name=req.nama_dokumen,
        rpp_data=rpp_result,
    )
    json_str = rpp_result.model_dump_json(indent=2)
    with open(json_path, "w", encoding="utf-8") as f:
        f.write(json_str)

    export_rpp_to_docx(
        rpp_data=rpp_result,
        template_path=TEMPLATE_PATH,
        output_path=docx_path,
        kop_config=profile.get("kop_surat"),
    )
    saved = db.save_document(
        user_id=user_id,
        module_id=module["id"],
        doc_type="rpp",
        title=rpp_result.identitas.topik_materi,
        mata_pelajaran=rpp_result.identitas.mata_pelajaran,
        fase_kelas=rpp_result.identitas.fase_kelas,
        provider_used=used_provider,
        json_content=json_str,
        json_path=json_path,
        docx_path=docx_path,
    )
    return saved, rpp_result, used_provider, docx_path


def _run_soal_job(user_id: int, profile: dict, module: dict, req: GenerateSoalRequest):
    kota_tgl = req.kota_tanggal.strip() or f"{profile.get('kota', 'Bekasi')}, {_today_indonesian()}"
    cfg = {
        "nama_penyusun": profile["nama_penyusun"],
        "nip_penyusun": profile.get("nip_penyusun", "-"),
        "satuan_pendidikan": profile["satuan_pendidikan"],
        "tahun_pelajaran": profile.get("tahun_pelajaran", "2026/2027"),
        "jenis_asesmen": req.jenis_asesmen.strip() or "Asesmen Sumatif Lingkup Materi",
        "mata_pelajaran": req.mata_pelajaran.strip(),
        "topik_materi": req.topik_materi.strip(),
        "fase_kelas": req.fase_kelas.strip() or "Fase E / Kelas X",
        "alokasi_waktu": req.alokasi_waktu.strip() or "60 Menit",
        "jumlah_pg": max(0, min(30, req.jumlah_pg)),
        "jumlah_opsi": 5 if req.jumlah_opsi >= 5 else 4,
        "jumlah_uraian": max(0, min(15, req.jumlah_uraian)),
        "tingkat_kesulitan": req.tingkat_kesulitan.strip(),
        "referensi_soal_lama": req.referensi_soal_lama.strip(),
        "kota_tanggal": kota_tgl,
        "nama_kepala_sekolah": profile.get("nama_kepala_sekolah", "........................................"),
        "nip_kepala_sekolah": profile.get("nip_kepala_sekolah", "-"),
    }
    soal_result, used_provider = generate_soal_from_module(module["extracted_text"], cfg)
    _enforce_soal_identity(soal_result, cfg)

    json_path, docx_path, xlsx_path = resolve_unique_soal_paths(
        output_dir=_user_output_dir(user_id),
        custom_name=req.nama_dokumen,
        soal_data=soal_result,
    )
    json_str = soal_result.model_dump_json(indent=2)
    with open(json_path, "w", encoding="utf-8") as f:
        f.write(json_str)

    export_soal_to_docx(soal_data=soal_result, output_path=docx_path, kop_config=profile.get("kop_surat"))
    export_soal_to_xlsx(soal_data=soal_result, output_path=xlsx_path)

    saved = db.save_document(
        user_id=user_id,
        module_id=module["id"],
        doc_type="soal",
        title=soal_result.identitas.topik_materi,
        mata_pelajaran=soal_result.identitas.mata_pelajaran,
        fase_kelas=soal_result.identitas.fase_kelas,
        provider_used=used_provider,
        json_content=json_str,
        json_path=json_path,
        docx_path=docx_path,
        xlsx_path=xlsx_path,
    )
    return saved, soal_result, used_provider, docx_path, xlsx_path


def _run_ppt_job(user_id: int, profile: dict, module: dict, req: GeneratePPTRequest):
    tema = req.tema_warna if req.tema_warna in ("navy", "emerald", "dark") else "navy"
    cfg = {
        "nama_penyusun": profile["nama_penyusun"],
        "satuan_pendidikan": profile["satuan_pendidikan"],
        "tahun_pelajaran": profile.get("tahun_pelajaran", "2026/2027"),
        "mata_pelajaran": req.mata_pelajaran.strip(),
        "topik_materi": req.topik_materi.strip(),
        "fase_kelas": req.fase_kelas.strip() or "Fase E / Kelas X",
        "jumlah_slide": max(5, min(16, req.jumlah_slide)),
        "tema_warna": tema,
        "gaya_penyampaian": req.gaya_penyampaian.strip() or "Interaktif & Komunikatif",
    }
    deck_result, used_provider = generate_ppt_from_module(module["extracted_text"], cfg)
    _enforce_ppt_identity(deck_result, cfg)

    json_path, pptx_path, pdf_path = resolve_unique_ppt_paths(
        output_dir=_user_output_dir(user_id),
        custom_name=req.nama_dokumen,
        deck_data=deck_result,
    )
    json_str = deck_result.model_dump_json(indent=2)
    with open(json_path, "w", encoding="utf-8") as f:
        f.write(json_str)

    export_ppt_to_pptx(deck=deck_result, output_path=pptx_path, kop_config=profile.get("kop_surat"))
    export_ppt_to_pdf(deck=deck_result, output_path=pdf_path, kop_config=profile.get("kop_surat"))

    saved = db.save_document(
        user_id=user_id,
        module_id=module["id"],
        doc_type="ppt",
        title=deck_result.judul_presentasi,
        mata_pelajaran=deck_result.mata_pelajaran,
        fase_kelas=deck_result.fase_kelas,
        provider_used=used_provider,
        json_content=json_str,
        json_path=json_path,
        pptx_path=pptx_path,
        pdf_path=pdf_path,
    )
    return saved, deck_result, used_provider, pptx_path, pdf_path


# ================= FRONTEND & PWA =================

@app.get("/")
def serve_home():
    return FileResponse("static/index.html")


@app.get("/manifest.json")
def serve_manifest():
    return FileResponse("static/manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def serve_sw():
    return FileResponse("static/sw.js", media_type="application/javascript")


# ================= AUTENTIKASI =================

@app.post("/api/auth/register")
def register_user(req: RegisterRequest, response: Response):
    full_name = req.full_name.strip()
    email = req.email.strip().lower()

    if len(full_name) < 2:
        raise HTTPException(status_code=400, detail="Nama lengkap minimal 2 karakter.")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HTTPException(status_code=400, detail="Format email tidak valid.")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Password minimal 6 karakter.")
    if db.get_user_by_email(email):
        raise HTTPException(status_code=409, detail="Email sudah terdaftar. Silakan masuk.")

    is_first = db.count_users() == 0
    initial_profile = _default_profile(full_name)
    if is_first:
        legacy_prof = load_legacy_profile()
        if isinstance(legacy_prof, dict) and legacy_prof.get("satuan_pendidikan"):
            initial_profile.update({k: v for k, v in legacy_prof.items() if k != "kop_surat"})
            if isinstance(legacy_prof.get("kop_surat"), dict):
                initial_profile["kop_surat"].update(legacy_prof["kop_surat"])

    user = db.create_user(email, full_name, auth.hash_password(req.password), initial_profile)
    if is_first:
        db.claim_legacy_data_for_user(user["id"])

    token = auth.generate_session_token()
    db.create_session(user["id"], token)
    _set_session_cookie(response, token)

    return {
        "user": {"id": user["id"], "email": user["email"], "full_name": user["full_name"]},
        "migrated_legacy": is_first,
    }


@app.post("/api/auth/login")
def login_user(req: LoginRequest, response: Response):
    user = db.get_user_by_email(req.email.strip().lower())
    if not user or not auth.verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Email atau password salah.")

    token = auth.generate_session_token()
    db.create_session(user["id"], token)
    _set_session_cookie(response, token)
    return {"user": {"id": user["id"], "email": user["email"], "full_name": user["full_name"]}}


@app.post("/api/auth/logout")
def logout_user(request: Request, response: Response):
    db.delete_session(request.cookies.get(SESSION_COOKIE_NAME, ""))
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@app.get("/api/auth/me")
def get_me(user: dict = Depends(get_current_user)):
    return {"user": {"id": user["id"], "email": user["email"], "full_name": user["full_name"]}}


# ================= DASHBOARD & STATUS PROVIDER =================

@app.get("/api/dashboard/summary")
def get_dashboard_summary(user: dict = Depends(get_current_user)):
    stats = db.get_user_stats(user["id"])
    recent = [_decorate_doc(d) for d in db.list_documents(user["id"], limit=5)]
    providers = _get_provider_summary()
    return {
        "stats": stats,
        "recent_documents": recent,
        "providers": providers,
        "active_providers_count": sum(1 for p in providers if p["configured"]),
    }


@app.post("/api/system/providers/ping")
def ping_providers_endpoint(user: dict = Depends(get_current_user)):
    targets = [
        ("Groq", os.getenv("GROQ_API_KEY", "").strip()),
        ("OpenRouter", os.getenv("OPENROUTER_API_KEY", "").strip()),
        ("DeepSeek", os.getenv("DEEPSEEK_API_KEY", "").strip()),
        ("Gemini", os.getenv("GEMINI_API_KEY", "").strip()),
    ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda item: _ping_one_provider(item[0], item[1]), targets))
    return {"results": results}


# ================= PROFIL & KOP SURAT =================

@app.get("/api/profile")
def get_profile(user: dict = Depends(get_current_user)):
    return _parse_user_profile(user)


@app.post("/api/profile")
async def update_profile(
    instansi: str = Form(""),
    satuan_pendidikan: str = Form(...),
    alamat: str = Form(""),
    kontak: str = Form(""),
    nama_penyusun: str = Form(...),
    nip_penyusun: str = Form("-"),
    nama_kepala_sekolah: str = Form("........................................"),
    nip_kepala_sekolah: str = Form("-"),
    kota: str = Form("Bekasi"),
    tahun_pelajaran: str = Form("2026/2027"),
    hapus_logo_kiri: bool = Form(False),
    hapus_logo_kanan: bool = Form(False),
    logo_kiri: Optional[UploadFile] = File(None),
    logo_kanan: Optional[UploadFile] = File(None),
    user: dict = Depends(get_current_user),
):
    existing = _parse_user_profile(user)
    old_kop = existing.get("kop_surat", {})
    logo_dir = _user_logo_dir(user["id"])

    path_kiri = "" if hapus_logo_kiri else old_kop.get("logo_kiri", "")
    path_kanan = "" if hapus_logo_kanan else old_kop.get("logo_kanan", "")

    for side, upload in (("kiri", logo_kiri), ("kanan", logo_kanan)):
        if upload and upload.filename:
            ext = os.path.splitext(upload.filename)[1].lower()
            if ext not in (".png", ".jpg", ".jpeg"):
                raise HTTPException(status_code=400, detail="Logo harus berformat PNG atau JPG.")
            content = await upload.read()
            if len(content) > MAX_LOGO_BYTES:
                raise HTTPException(status_code=413, detail="Ukuran logo melebihi batas maksimal 3 MB.")
            target_path = os.path.join(logo_dir, f"logo_{side}{ext}")
            with open(target_path, "wb") as f:
                f.write(content)
            if side == "kiri":
                path_kiri = target_path
            else:
                path_kanan = target_path

    profile = {
        "nama_penyusun": nama_penyusun.strip(),
        "nip_penyusun": nip_penyusun.strip() or "-",
        "satuan_pendidikan": satuan_pendidikan.strip(),
        "tahun_pelajaran": tahun_pelajaran.strip() or "2026/2027",
        "kota": kota.strip() or "Bekasi",
        "nama_kepala_sekolah": nama_kepala_sekolah.strip() or "........................................",
        "nip_kepala_sekolah": nip_kepala_sekolah.strip() or "-",
        "kop_surat": {
            "instansi": instansi.strip().upper(),
            "nama_sekolah": satuan_pendidikan.strip().upper(),
            "alamat": alamat.strip(),
            "kontak": kontak.strip(),
            "logo_kiri": path_kiri,
            "logo_kanan": path_kanan,
        },
    }
    db.save_user_profile(user["id"], profile)
    return {"status": "ok", "profile": profile}


# ================= PUSTAKA MODUL =================

@app.get("/api/modules")
def get_modules(user: dict = Depends(get_current_user)):
    return {"modules": db.list_modules(user["id"])}


@app.post("/api/modules/upload")
async def upload_module(
    file: UploadFile = File(...),
    start_page: int = Form(1),
    end_page: Optional[str] = Form(None),
    user: dict = Depends(get_current_user),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Nama file kosong.")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Format '{ext}' tidak didukung. Gunakan: {', '.join(SUPPORTED_EXTENSIONS)}",
        )

    file_bytes = await file.read()
    if len(file_bytes) > MAX_MODULE_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran modul melebihi batas maksimal 25 MB.")

    parsed_start = max(1, start_page)
    parsed_end: Optional[int] = None
    if end_page and end_page.strip().isdigit():
        val = int(end_page.strip())
        if val >= parsed_start:
            parsed_end = val

    page_range = f"{parsed_start}-{parsed_end if parsed_end else 'all'}" if ext == ".pdf" else "all"
    file_hash = hashlib.sha256(file_bytes).hexdigest()

    cached = db.find_cached_module(user["id"], file_hash, page_range)
    if cached:
        return {
            "cached": True,
            "elapsed": 0.0,
            "module": {
                "id": cached["id"],
                "filename": cached["filename"],
                "page_range": cached["page_range"],
                "char_count": cached["char_count"],
                "created_at": cached["created_at"],
                "preview": cached["extracted_text"][:220],
            },
        }

    t0 = time.time()
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name
        extracted_text = await run_in_threadpool(extract_document_text, tmp_path, parsed_start, parsed_end)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Gagal membaca dokumen: {exc}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)

    saved = db.save_module(user["id"], file.filename, file_hash, page_range, extracted_text)
    return {
        "cached": False,
        "elapsed": round(time.time() - t0, 2),
        "module": {
            "id": saved["id"],
            "filename": saved["filename"],
            "page_range": saved["page_range"],
            "char_count": saved["char_count"],
            "created_at": saved["created_at"],
            "preview": saved["extracted_text"][:220],
        },
    }


@app.delete("/api/modules/{module_id}")
def remove_module(module_id: int, user: dict = Depends(get_current_user)):
    if not db.delete_module(user["id"], module_id):
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan.")
    return {"status": "deleted"}


# ================= GENERATORS (RPP, SOAL, PPT, PAKET 1-KLIK) =================

@app.post("/api/rpp/generate")
def generate_rpp_endpoint(req: GenerateRPPRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")

    t0 = time.time()
    try:
        saved, rpp_res, provider, docx_path = _run_rpp_job(user["id"], profile, module, req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun RPP: {exc}")

    return {
        "document_id": saved["id"],
        "elapsed": round(time.time() - t0, 2),
        "provider_used": provider,
        "docx_filename": os.path.basename(docx_path),
        "download_url": f"/api/documents/{saved['id']}/download",
        "data": rpp_res.model_dump(),
    }


@app.post("/api/soal/generate")
def generate_soal_endpoint(req: GenerateSoalRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    if req.jumlah_pg <= 0 and req.jumlah_uraian <= 0:
        raise HTTPException(status_code=400, detail="Minimal harus ada 1 soal Pilihan Ganda atau Uraian.")

    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")

    t0 = time.time()
    try:
        saved, soal_res, provider, docx_path, xlsx_path = _run_soal_job(user["id"], profile, module, req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun Bank Soal: {exc}")

    return {
        "document_id": saved["id"],
        "elapsed": round(time.time() - t0, 2),
        "provider_used": provider,
        "docx_filename": os.path.basename(docx_path),
        "xlsx_filename": os.path.basename(xlsx_path),
        "download_url": f"/api/documents/{saved['id']}/download",
        "download_xlsx_url": f"/api/documents/{saved['id']}/download-xlsx",
        "data": soal_res.model_dump(),
    }


@app.post("/api/ppt/generate")
def generate_ppt_endpoint(req: GeneratePPTRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")

    t0 = time.time()
    try:
        saved, deck_res, provider, pptx_path, pdf_path = _run_ppt_job(user["id"], profile, module, req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun Presentasi PPT: {exc}")

    return {
        "document_id": saved["id"],
        "elapsed": round(time.time() - t0, 2),
        "provider_used": provider,
        "pptx_filename": os.path.basename(pptx_path),
        "pdf_filename": os.path.basename(pdf_path),
        "total_slides": len(deck_res.slides) + 1,
        "download_pptx_url": f"/api/documents/{saved['id']}/download-pptx",
        "download_pdf_url": f"/api/documents/{saved['id']}/download-pdf",
        "data": deck_res.model_dump(),
    }


@app.post("/api/paket/generate")
def generate_paket_endpoint(req: GeneratePaketRequest, user: dict = Depends(get_current_user)):
    """Menyusun RPP + Bank Soal + PPT sekaligus dari 1 modul dan mengemasnya ke arsip .zip."""
    profile = _require_complete_profile(user)
    if req.jumlah_pg <= 0 and req.jumlah_uraian <= 0:
        raise HTTPException(status_code=400, detail="Minimal harus ada 1 soal Pilihan Ganda atau Uraian.")

    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")

    t0 = time.time()
    try:
        # 1. RPP (sekaligus mengunci deteksi Mapel & Topik jika dikosongkan)
        rpp_req = GenerateRPPRequest(
            module_id=req.module_id,
            mata_pelajaran=req.mata_pelajaran,
            topik_materi=req.topik_materi,
            fase_kelas=req.fase_kelas,
            alokasi_waktu=req.alokasi_waktu_rpp,
            model_pembelajaran=req.model_pembelajaran,
        )
        saved_rpp, rpp_res, prov_rpp, rpp_docx = _run_rpp_job(user["id"], profile, module, rpp_req)

        detected_mapel = req.mata_pelajaran.strip() or rpp_res.identitas.mata_pelajaran
        detected_topik = req.topik_materi.strip() or rpp_res.identitas.topik_materi

        # 2. Bank Soal & Kisi-Kisi
        soal_req = GenerateSoalRequest(
            module_id=req.module_id,
            mata_pelajaran=detected_mapel,
            topik_materi=detected_topik,
            fase_kelas=req.fase_kelas,
            jumlah_pg=req.jumlah_pg,
            jumlah_opsi=req.jumlah_opsi,
            jumlah_uraian=req.jumlah_uraian,
        )
        saved_soal, _, prov_soal, soal_docx, soal_xlsx = _run_soal_job(user["id"], profile, module, soal_req)

        # 3. Presentasi PPT (.pptx & .pdf)
        ppt_req = GeneratePPTRequest(
            module_id=req.module_id,
            mata_pelajaran=detected_mapel,
            topik_materi=detected_topik,
            fase_kelas=req.fase_kelas,
            jumlah_slide=req.jumlah_slide,
            tema_warna=req.tema_warna,
        )
        saved_ppt, _, prov_ppt, ppt_pptx, ppt_pdf = _run_ppt_job(user["id"], profile, module, ppt_req)

        # 4. Kemas seluruh hasil ke 1 file ZIP
        manifest_path, zip_path = _resolve_unique_paket_paths(
            output_dir=_user_output_dir(user["id"]),
            custom_name=req.nama_paket,
            mapel=detected_mapel,
            topik=detected_topik,
        )
        bundle_files = [
            (rpp_docx, f"01_RPP_{os.path.basename(rpp_docx)}"),
            (soal_docx, f"02_BankSoal_{os.path.basename(soal_docx)}"),
            (soal_xlsx, f"03_BankSoal_{os.path.basename(soal_xlsx)}"),
            (ppt_pptx, f"04_Presentasi_{os.path.basename(ppt_pptx)}"),
            (ppt_pdf, f"05_Presentasi_{os.path.basename(ppt_pdf)}"),
        ]
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for src_path, arcname in bundle_files:
                if src_path and os.path.isfile(src_path):
                    zf.write(src_path, arcname=arcname)

        manifest = {
            "mata_pelajaran": detected_mapel,
            "topik_materi": detected_topik,
            "fase_kelas": req.fase_kelas,
            "rpp_doc_id": saved_rpp["id"],
            "soal_doc_id": saved_soal["id"],
            "ppt_doc_id": saved_ppt["id"],
            "providers": {"rpp": prov_rpp, "soal": prov_soal, "ppt": prov_ppt},
        }
        manifest_str = json.dumps(manifest, ensure_ascii=False, indent=2)
        with open(manifest_path, "w", encoding="utf-8") as f:
            f.write(manifest_str)

        saved_paket = db.save_document(
            user_id=user["id"],
            module_id=module["id"],
            doc_type="paket",
            title=f"Paket Lengkap: {detected_topik}",
            mata_pelajaran=detected_mapel,
            fase_kelas=req.fase_kelas,
            provider_used=prov_rpp,
            json_content=manifest_str,
            json_path=manifest_path,
            zip_path=zip_path,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun Paket Ajar: {exc}")

    return {
        "document_id": saved_paket["id"],
        "elapsed": round(time.time() - t0, 2),
        "mata_pelajaran": detected_mapel,
        "topik_materi": detected_topik,
        "zip_filename": os.path.basename(zip_path),
        "download_zip_url": f"/api/documents/{saved_paket['id']}/download-zip",
        "items": {
            "rpp": {"id": saved_rpp["id"], "download_docx": f"/api/documents/{saved_rpp['id']}/download"},
            "soal": {
                "id": saved_soal["id"],
                "download_docx": f"/api/documents/{saved_soal['id']}/download",
                "download_xlsx": f"/api/documents/{saved_soal['id']}/download-xlsx",
            },
            "ppt": {
                "id": saved_ppt["id"],
                "download_pptx": f"/api/documents/{saved_ppt['id']}/download-pptx",
                "download_pdf": f"/api/documents/{saved_ppt['id']}/download-pdf",
            },
        },
    }


# ================= EDITORS (RE-RENDER) =================

@app.put("/api/documents/{doc_id}")
def update_document_and_rerender(doc_id: int, payload: ModulAjarRPP, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc or doc.get("doc_type") != "rpp":
        raise HTTPException(status_code=404, detail="Dokumen RPP tidak ditemukan.")

    profile = _parse_user_profile(user)
    json_str = payload.model_dump_json(indent=2)
    with open(doc["json_path"], "w", encoding="utf-8") as f:
        f.write(json_str)

    export_rpp_to_docx(
        rpp_data=payload,
        template_path=TEMPLATE_PATH,
        output_path=doc["docx_path"],
        kop_config=profile.get("kop_surat"),
    )
    db.update_document_json(
        user["id"], doc_id, payload.identitas.topik_materi,
        payload.identitas.mata_pelajaran, payload.identitas.fase_kelas, json_str,
    )
    return {"status": "updated", "download_url": f"/api/documents/{doc_id}/download"}


@app.put("/api/soal/{doc_id}")
def update_soal_and_rerender(doc_id: int, payload: PaketBankSoal, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc or doc.get("doc_type") != "soal":
        raise HTTPException(status_code=404, detail="Dokumen Bank Soal tidak ditemukan.")

    profile = _parse_user_profile(user)
    json_str = payload.model_dump_json(indent=2)
    with open(doc["json_path"], "w", encoding="utf-8") as f:
        f.write(json_str)

    export_soal_to_docx(soal_data=payload, output_path=doc["docx_path"], kop_config=profile.get("kop_surat"))
    if doc.get("xlsx_path"):
        export_soal_to_xlsx(soal_data=payload, output_path=doc["xlsx_path"])

    db.update_document_json(
        user["id"], doc_id, payload.identitas.topik_materi,
        payload.identitas.mata_pelajaran, payload.identitas.fase_kelas, json_str,
    )
    return {
        "status": "updated",
        "download_url": f"/api/documents/{doc_id}/download",
        "download_xlsx_url": f"/api/documents/{doc_id}/download-xlsx",
    }


@app.put("/api/ppt/{doc_id}")
def update_ppt_and_rerender(doc_id: int, payload: DeckPresentasi, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc or doc.get("doc_type") != "ppt":
        raise HTTPException(status_code=404, detail="Dokumen Presentasi PPT tidak ditemukan.")

    profile = _parse_user_profile(user)
    json_str = payload.model_dump_json(indent=2)
    with open(doc["json_path"], "w", encoding="utf-8") as f:
        f.write(json_str)

    export_ppt_to_pptx(deck=payload, output_path=doc["pptx_path"], kop_config=profile.get("kop_surat"))
    pdf_path = doc.get("pdf_path") or (os.path.splitext(doc["pptx_path"])[0] + ".pdf")
    export_ppt_to_pdf(deck=payload, output_path=pdf_path, kop_config=profile.get("kop_surat"))

    db.update_document_json(
        user["id"], doc_id, payload.judul_presentasi,
        payload.mata_pelajaran, payload.fase_kelas, json_str,
    )
    return {
        "status": "updated",
        "download_pptx_url": f"/api/documents/{doc_id}/download-pptx",
        "download_pdf_url": f"/api/documents/{doc_id}/download-pdf",
    }


# ================= RIWAYAT & UNDUH DOKUMEN =================

@app.get("/api/documents")
def get_documents(user: dict = Depends(get_current_user)):
    return {"documents": [_decorate_doc(d) for d in db.list_documents(user["id"])]}


@app.get("/api/documents/{doc_id}")
def get_document_detail(doc_id: int, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan.")
    d = _decorate_doc(doc)
    return {
        "id": d["id"],
        "doc_type": d["doc_type"],
        "title": d["title"],
        "provider_used": d["provider_used"],
        "display_filename": d["display_filename"],
        "download_url": d["download_url"],
        "download_xlsx_url": d["download_xlsx_url"],
        "download_pptx_url": d["download_pptx_url"],
        "download_pdf_url": d["download_pdf_url"],
        "download_zip_url": d["download_zip_url"],
        "created_at": d["created_at"],
        "data": json.loads(d["json_content"]),
    }


@app.get("/api/documents/{doc_id}/download")
def download_document(doc_id: int, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc or not doc.get("docx_path") or not os.path.isfile(doc["docx_path"]):
        raise HTTPException(status_code=404, detail="File Word tidak ditemukan.")
    filename = sanitize_filename(os.path.splitext(os.path.basename(doc["docx_path"]))[0]) + ".docx"
    return FileResponse(
        doc["docx_path"],
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=filename,
    )


@app.get("/api/documents/{doc_id}/download-xlsx")
def download_document_xlsx(doc_id: int, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc or not doc.get("xlsx_path") or not os.path.isfile(doc["xlsx_path"]):
        raise HTTPException(status_code=404, detail="File Excel tidak ditemukan.")
    filename = sanitize_filename(os.path.splitext(os.path.basename(doc["xlsx_path"]))[0]) + ".xlsx"
    return FileResponse(
        doc["xlsx_path"],
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=filename,
    )


@app.get("/api/documents/{doc_id}/download-pptx")
def download_document_pptx(doc_id: int, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc or not doc.get("pptx_path") or not os.path.isfile(doc["pptx_path"]):
        raise HTTPException(status_code=404, detail="File PowerPoint tidak ditemukan.")
    filename = sanitize_filename(os.path.splitext(os.path.basename(doc["pptx_path"]))[0]) + ".pptx"
    return FileResponse(
        doc["pptx_path"],
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=filename,
    )


@app.get("/api/documents/{doc_id}/download-pdf")
def download_document_pdf(doc_id: int, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan.")
    pdf_path = doc.get("pdf_path") or (
        os.path.splitext(doc["pptx_path"])[0] + ".pdf" if doc.get("pptx_path") else ""
    )
    if not pdf_path or not os.path.isfile(pdf_path):
        raise HTTPException(status_code=404, detail="File PDF tidak ditemukan.")
    filename = sanitize_filename(os.path.splitext(os.path.basename(pdf_path))[0]) + ".pdf"
    return FileResponse(pdf_path, media_type="application/pdf", filename=filename)


@app.get("/api/documents/{doc_id}/download-zip")
def download_document_zip(doc_id: int, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc or not doc.get("zip_path") or not os.path.isfile(doc["zip_path"]):
        raise HTTPException(status_code=404, detail="Arsip ZIP tidak ditemukan.")
    filename = sanitize_filename(os.path.splitext(os.path.basename(doc["zip_path"]))[0]) + ".zip"
    return FileResponse(doc["zip_path"], media_type="application/zip", filename=filename)


@app.delete("/api/documents/{doc_id}")
def remove_document(doc_id: int, user: dict = Depends(get_current_user)):
    doc = db.delete_document(user["id"], doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan.")
    for path in (
        doc.get("docx_path"),
        doc.get("json_path"),
        doc.get("xlsx_path"),
        doc.get("pptx_path"),
        doc.get("pdf_path"),
        doc.get("zip_path"),
    ):
        if path and os.path.isfile(path):
            os.remove(path)
    return {"status": "deleted"}