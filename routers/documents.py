"""Endpoint riwayat dokumen: daftar, detail, unduh, dan hapus."""
import html
import json
import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse

import config
import database as db
from deps import _decorate_doc, _log_activity, _remove_document_files, get_current_user
from exporter import sanitize_filename

router = APIRouter()


@router.get("/api/documents")
def get_documents(user: dict = Depends(get_current_user)):
    return {"documents": [_decorate_doc(d) for d in db.list_documents(user["id"])]}


@router.get("/api/documents/{doc_id}")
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


@router.get("/api/documents/{doc_id}/download")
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


@router.get("/api/documents/{doc_id}/download-xlsx")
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


@router.get("/api/documents/{doc_id}/download-pptx")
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


@router.get("/api/documents/{doc_id}/download-pdf")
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


@router.get("/api/documents/{doc_id}/download-zip")
def download_document_zip(doc_id: int, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc or not doc.get("zip_path") or not os.path.isfile(doc["zip_path"]):
        raise HTTPException(status_code=404, detail="Arsip ZIP tidak ditemukan.")
    filename = sanitize_filename(os.path.splitext(os.path.basename(doc["zip_path"]))[0]) + ".zip"
    return FileResponse(doc["zip_path"], media_type="application/zip", filename=filename)


@router.delete("/api/documents/{doc_id}")
def remove_document(doc_id: int, request: Request, user: dict = Depends(get_current_user)):
    doc = db.delete_document(user["id"], doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan.")
    _remove_document_files(doc)
    _log_activity(request, user["id"], "document_delete", f"{doc['doc_type']}: {doc['title']}")
    return {"status": "deleted"}


# ================= RIWAYAT VERSI DOKUMEN =================

@router.get("/api/documents/{doc_id}/versions")
def get_document_versions(doc_id: int, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan.")
    return {"versions": db.list_document_versions(user["id"], doc_id)}


# ================= BERBAGI DOKUMEN (TAUTAN PUBLIK) =================

@router.post("/api/documents/{doc_id}/share")
def create_document_share(doc_id: int, request: Request, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan.")
    token = secrets.token_urlsafe(24)
    share = db.create_document_share(user["id"], doc_id, token, config.share_expire_days())
    _log_activity(request, user["id"], "document_share", f"{doc['doc_type']}: {doc['title']}")
    base = config.app_base_url()
    return {
        "token": token,
        "share_url": f"{base}/share/{token}",
        "expires_at": share["expires_at"],
    }


@router.delete("/api/documents/{doc_id}/share")
def revoke_document_share(doc_id: int, request: Request, user: dict = Depends(get_current_user)):
    doc = db.get_document(user["id"], doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan.")
    removed = db.delete_document_shares(user["id"], doc_id)
    _log_activity(request, user["id"], "document_unshare", f"{doc['doc_type']}: {doc['title']}")
    return {"status": "revoked", "removed": removed}


def _share_download_paths(doc: dict) -> dict:
    return {
        "docx": doc.get("docx_path") or "",
        "xlsx": doc.get("xlsx_path") or "",
        "pptx": doc.get("pptx_path") or "",
        "pdf": doc.get("pdf_path") or (
            os.path.splitext(doc["pptx_path"])[0] + ".pdf" if doc.get("pptx_path") else ""
        ),
        "zip": doc.get("zip_path") or "",
    }


@router.get("/api/share/{token}")
def get_shared_document(token: str):
    doc = db.get_document_share(token)
    if not doc:
        raise HTTPException(status_code=404, detail="Tautan tidak valid atau sudah kedaluwarsa.")
    paths = _share_download_paths(doc)
    return {
        "doc_type": doc["doc_type"],
        "title": doc["title"],
        "mata_pelajaran": doc["mata_pelajaran"],
        "fase_kelas": doc["fase_kelas"],
        "created_at": doc["created_at"],
        "expires_at": doc["expires_at"],
        "downloads": {kind: f"/api/share/{token}/download/{kind}" for kind, p in paths.items() if p},
    }


@router.get("/api/share/{token}/download/{kind}")
def download_shared_document(token: str, kind: str):
    doc = db.get_document_share(token)
    if not doc:
        raise HTTPException(status_code=404, detail="Tautan tidak valid atau sudah kedaluwarsa.")
    path = _share_download_paths(doc).get(kind, "")
    if not path or not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="File tidak ditemukan.")
    ext = os.path.splitext(path)[1].lower()
    filename = sanitize_filename(os.path.splitext(os.path.basename(path))[0]) + ext
    return FileResponse(path, filename=filename)


@router.get("/share/{token}", response_class=HTMLResponse)
def shared_document_page(token: str):
    doc = db.get_document_share(token)
    if not doc:
        return HTMLResponse(
            "<!doctype html><html lang='id'><meta charset='utf-8'><title>Guru AI Workspace</title>"
            "<body style='font-family:sans-serif;padding:2rem;'><h2>Tautan tidak valid</h2>"
            "<p>Tautan berbagi tidak ditemukan atau sudah kedaluwarsa.</p></body></html>",
            status_code=404,
        )
    paths = _share_download_paths(doc)
    labels = {"docx": "Word (.docx)", "xlsx": "Excel (.xlsx)", "pptx": "PowerPoint (.pptx)",
              "pdf": "PDF (.pdf)", "zip": "Arsip ZIP (.zip)"}
    links = "".join(
        f"<li><a href='/api/share/{token}/download/{kind}'>{labels[kind]}</a></li>"
        for kind, p in paths.items() if p
    )
    title = html.escape(doc["title"])
    html_body = (
        "<!doctype html><html lang='id'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{title} — Guru AI Workspace</title></head>"
        "<body style='font-family:system-ui,sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem;'>"
        f"<h2>{title}</h2>"
        f"<p>{html.escape(doc['mata_pelajaran'])} · {html.escape(doc['fase_kelas'])}</p>"
        f"<p>Kedaluwarsa: {html.escape(doc['expires_at'])}</p>"
        f"<ul>{links}</ul>"
        "<p style='color:#666;font-size:0.9rem;'>Dibagikan lewat Guru AI Workspace.</p>"
        "</body></html>"
    )
    return HTMLResponse(html_body)
