"""Helper bersama: profil, autentikasi sesi, keamanan berkas, dan batas laju."""
import datetime
import json
import os
import time
import urllib.error
import urllib.request
from typing import Optional

from fastapi import HTTPException, Request, Response, UploadFile

import config
import database as db
import rate_limit
from config import BULAN_ID, LOGO_BASE_DIR, OUTPUT_BASE_DIR, SESSION_COOKIE_NAME
from exporter import sanitize_filename
from ppt_schemas import DeckPresentasi
from schemas import ModulAjarRPP
from soal_schemas import PaketBankSoal

COOKIE_SECURE = config.env_bool("COOKIE_SECURE", True)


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
            "gaya_kop": "formal",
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
    path = os.path.join(OUTPUT_BASE_DIR, f"user_{user_id}")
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


def _client_ip(request: Request) -> str:
    if request is None:
        return ""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def _log_activity(request: Optional[Request], user_id: int, action: str, detail: str = ""):
    """Catat aktivitas akun ke audit log. Kegagalan pencatatan tidak menghentikan aksi utama."""
    try:
        db.add_audit_log(user_id, action, detail, _client_ip(request))
    except Exception:
        pass


def _check_generate_quota(user_id: int):
    """Tolak generate baru bila batas harian akun sudah tercapai."""
    limit = config.max_generate_per_day()
    if limit <= 0:
        return
    used = db.get_usage_summary(user_id)["today_total"]
    if used >= limit:
        raise HTTPException(
            status_code=429,
            detail=f"Batas generate harian ({limit} per hari) sudah tercapai. Coba lagi besok.",
        )


def _rate_limit(scope: str, limit: int, window_seconds: int = 60):
    """Dependensi FastAPI untuk membatasi laju permintaan per IP klien."""
    def _dependency(request: Request):
        rate_limit.enforce(request, scope, limit, window_seconds)
    return _dependency


def _registration_policy():
    """Mode pendaftaran: 'open', 'invite' (default), atau 'closed'."""
    mode = os.getenv("REGISTRATION_MODE", "invite").strip().lower()
    invite_code = os.getenv("REGISTRATION_INVITE_CODE", "").strip()
    return mode, invite_code


def _remove_file_quiet(path: str):
    if path and os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass


def _remove_document_files(doc: dict):
    for key in ("docx_path", "json_path", "xlsx_path", "pptx_path", "pdf_path", "zip_path"):
        _remove_file_quiet(doc.get(key, ""))


def _max_documents_per_user() -> int:
    return config.max_documents_per_user()


def _prune_user_documents(user_id: int):
    """Hapus dokumen terlama beserta filenya agar jumlah dokumen akun tetap dalam batas."""
    limit = _max_documents_per_user()
    if limit <= 0:
        return
    for doc in db.prune_old_documents(user_id, keep=max(limit - 1, 0)):
        _remove_document_files(doc)


async def _read_upload_limited(upload: UploadFile, max_bytes: int, detail: str) -> bytes:
    """Baca file unggahan bertahap dan hentikan jika melewati batas ukuran."""
    chunks = []
    total = 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail=detail)
        chunks.append(chunk)
    return b"".join(chunks)


def _detect_logo_ext(content: bytes) -> str:
    """Kenali format logo dari magic bytes, bukan hanya dari ekstensi nama file."""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return ""


def _remove_logo_side_files(logo_dir: str, side: str, keep: str = ""):
    """Hapus file logo lama untuk satu sisi, kecuali file yang sedang dipakai."""
    if not os.path.isdir(logo_dir):
        return
    keep_real = os.path.realpath(keep) if keep else ""
    for name in os.listdir(logo_dir):
        if not name.startswith(f"logo_{side}."):
            continue
        path = os.path.join(logo_dir, name)
        if os.path.realpath(path) == keep_real:
            continue
        _remove_file_quiet(path)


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
    if config.demo_mode():
        return [{
            "provider": "Demo Lokal",
            "role": "Mode uji lokal · tanpa API key",
            "configured": True,
            "key_preview": "demo",
            "models": ["demo-ai"],
        }]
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
    if name == "Demo Lokal":
        return {"provider": name, "status": "ok", "latency_ms": 0, "message": "Mode demo lokal aktif"}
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
