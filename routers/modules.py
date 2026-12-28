"""Endpoint pustaka modul referensi: daftar, unggah/ekstrak, hapus."""
import hashlib
import html as html_lib
import ipaddress
import os
import re
import socket
import tempfile
import time
import urllib.parse
import urllib.request
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

import database as db
from api_schemas import ImportUrlRequest
from config import MAX_MODULE_BYTES
from deps import _log_activity, _rate_limit, _read_upload_limited, get_current_user
from jobs import job_queue
from pdf_extractor import SUPPORTED_EXTENSIONS, extract_document_text

router = APIRouter()


@router.get("/api/modules")
def get_modules(user: dict = Depends(get_current_user)):
    return {"modules": db.list_modules(user["id"])}


@router.post("/api/modules/upload", dependencies=[Depends(_rate_limit("upload", 10))])
async def upload_module(
    request: Request,
    file: UploadFile = File(...),
    start_page: int = Form(1),
    end_page: Optional[str] = Form(None),
    async_mode: bool = Form(False),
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

    file_bytes = await _read_upload_limited(
        file, MAX_MODULE_BYTES, "Ukuran modul melebihi batas maksimal 25 MB."
    )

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
        _log_activity(request, user["id"], "module_upload", f"{file.filename} (cache)")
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

    def _build_payload(saved_module: dict, elapsed: float) -> dict:
        return {
            "cached": False,
            "elapsed": elapsed,
            "module": {
                "id": saved_module["id"],
                "filename": saved_module["filename"],
                "page_range": saved_module["page_range"],
                "char_count": saved_module["char_count"],
                "created_at": saved_module["created_at"],
                "preview": saved_module["extracted_text"][:220],
            },
        }

    if async_mode:
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                tmp.write(file_bytes)
                tmp_path = tmp.name
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Gagal menyimpan berkas sementara: {exc}")

        user_id = user["id"]
        filename = file.filename
        _log_activity(request, user_id, "module_upload", f"{filename} (antrian OCR)")

        def _ocr_job():
            try:
                t0 = time.time()
                extracted_text = extract_document_text(tmp_path, parsed_start, parsed_end)
                saved_module = db.save_module(user_id, filename, file_hash, page_range, extracted_text)
                return _build_payload(saved_module, round(time.time() - t0, 2))
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    os.remove(tmp_path)

        job = job_queue.submit("ocr", user_id, _ocr_job, "Mengekstrak teks modul (OCR)...")
        return JSONResponse(status_code=202, content=job)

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
    _log_activity(request, user["id"], "module_upload", file.filename)
    return _build_payload(saved, round(time.time() - t0, 2))


@router.delete("/api/modules/{module_id}")
def remove_module(module_id: int, request: Request, user: dict = Depends(get_current_user)):
    module = db.get_module(user["id"], module_id)
    if not db.delete_module(user["id"], module_id):
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan.")
    _log_activity(request, user["id"], "module_delete", module["filename"] if module else str(module_id))
    return {"status": "deleted"}


# ================= IMPOR MODUL DARI URL =================

def _validate_public_url(url: str):
    parsed = urllib.parse.urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(status_code=400, detail="URL harus diawali http:// atau https://.")
    try:
        infos = socket.getaddrinfo(
            parsed.hostname,
            parsed.port or (443 if parsed.scheme == "https" else 80),
            proto=socket.IPPROTO_TCP,
        )
    except Exception:
        raise HTTPException(status_code=400, detail="Alamat URL tidak dapat ditemukan.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise HTTPException(status_code=400, detail="URL mengarah ke alamat internal dan tidak diizinkan.")
    return parsed


def _html_to_text(raw: str) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    text = re.sub(r"(?is)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return html_lib.unescape(text).strip()


@router.post("/api/modules/import-url", dependencies=[Depends(_rate_limit("import-url", 5))])
async def import_module_from_url(req: ImportUrlRequest, request: Request, user: dict = Depends(get_current_user)):
    _validate_public_url(req.url)
    url = req.url.strip()

    def _fetch():
        http_req = urllib.request.Request(url, headers={"User-Agent": "GuruAI-Workspace/1.0"})
        with urllib.request.urlopen(http_req, timeout=15) as resp:
            data = resp.read(MAX_MODULE_BYTES + 1)
            content_type = resp.headers.get("Content-Type", "").lower()
            final_url = resp.geturl() or url
        return data, content_type, final_url

    try:
        data, content_type, final_url = await run_in_threadpool(_fetch)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Gagal mengambil URL: {exc}")

    if not data:
        raise HTTPException(status_code=400, detail="URL tidak mengembalikan isi.")
    if len(data) > MAX_MODULE_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran berkas dari URL melebihi batas maksimal 25 MB.")

    path_ext = os.path.splitext(urllib.parse.urlparse(final_url).path)[1].lower()
    if path_ext in SUPPORTED_EXTENSIONS:
        ext = path_ext
    elif "pdf" in content_type:
        ext = ".pdf"
    elif "wordprocessingml" in content_type or "msword" in content_type:
        ext = ".docx"
    elif "html" in content_type:
        ext = ".html"
    else:
        ext = ".txt"

    filename = os.path.basename(urllib.parse.urlparse(final_url).path) or f"modul_url{ext if ext != '.html' else '.txt'}"
    file_hash = hashlib.sha256(data).hexdigest()
    parsed_start = max(1, req.start_page)
    parsed_end: Optional[int] = None
    if req.end_page and req.end_page.strip().isdigit():
        val = int(req.end_page.strip())
        if val >= parsed_start:
            parsed_end = val
    page_range = f"{parsed_start}-{parsed_end if parsed_end else 'all'}" if ext == ".pdf" else "all"

    cached = db.find_cached_module(user["id"], file_hash, page_range)
    if cached:
        _log_activity(request, user["id"], "module_import_url", f"{filename} (cache)")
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
    if ext == ".html":
        try:
            raw_text = data.decode("utf-8", errors="replace")
        except Exception:
            raw_text = data.decode("latin-1", errors="replace")
        extracted_text = _html_to_text(raw_text)
        if len(extracted_text) < 30:
            raise HTTPException(status_code=400, detail="Halaman URL tidak berisi teks yang cukup.")
    elif ext == ".txt":
        try:
            extracted_text = data.decode("utf-8").strip()
        except UnicodeDecodeError:
            extracted_text = data.decode("latin-1").strip()
        if len(extracted_text) < 30:
            raise HTTPException(status_code=400, detail="Isi URL terlalu sedikit atau kosong.")
    else:
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                tmp.write(data)
                tmp_path = tmp.name
            extracted_text = await run_in_threadpool(extract_document_text, tmp_path, parsed_start, parsed_end)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Gagal membaca dokumen dari URL: {exc}")
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    saved = db.save_module(user["id"], filename, file_hash, page_range, extracted_text)
    _log_activity(request, user["id"], "module_import_url", filename)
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
