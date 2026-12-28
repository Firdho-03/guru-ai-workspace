"""Endpoint impor bank soal dari teks/DOCX/TXT/PDF soal lama."""
import os
import tempfile
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from config import MAX_MODULE_BYTES
from deps import _rate_limit, _read_upload_limited, get_current_user
from pdf_extractor import SUPPORTED_EXTENSIONS, extract_document_text
from soal_import import parse_questions_from_text

router = APIRouter()


@router.post("/api/soal/import", dependencies=[Depends(_rate_limit("soal-import", 20))])
async def import_soal(
    file: Optional[UploadFile] = File(None),
    text: str = Form(""),
    user: dict = Depends(get_current_user),
):
    raw_text = text.strip()
    if file and file.filename:
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Format '{ext}' tidak didukung. Gunakan: {', '.join(SUPPORTED_EXTENSIONS)}",
            )
        content = await _read_upload_limited(file, MAX_MODULE_BYTES, "Ukuran file soal melebihi 25 MB.")
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                tmp.write(content)
                tmp_path = tmp.name
            raw_text = await run_in_threadpool(extract_document_text, tmp_path, 1, None)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Gagal membaca file soal: {exc}")
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    if not raw_text:
        raise HTTPException(status_code=400, detail="Unggah file soal atau tempel teks soal terlebih dahulu.")

    items = parse_questions_from_text(raw_text)
    if not items:
        raise HTTPException(
            status_code=400,
            detail="Soal tidak terbaca. Pastikan format: nomor pertanyaan, lalu opsi A–E (mis. '1. ...' dan 'A. ...').",
        )
    return {"count": len(items), "items": items}
