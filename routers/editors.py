"""Endpoint editor: simpan suntingan lalu render ulang, dan generate ulang bagian RPP."""
import json
import os

from fastapi import APIRouter, Depends, HTTPException, Request

import database as db
from ai_generator import regenerate_rpp_section
from api_schemas import RegenerateSectionRequest
from config import TEMPLATE_PATH, max_versions_per_document
from deps import _log_activity, _parse_user_profile, _rate_limit, get_current_user
from exporter import export_rpp_to_docx, export_rpp_to_pdf
from ppt_exporter import export_ppt_to_pdf, export_ppt_to_pptx
from ppt_schemas import DeckPresentasi
from schemas import ModulAjarRPP
from soal_exporter import export_soal_to_docx, export_soal_to_xlsx
from soal_schemas import PaketBankSoal

router = APIRouter()


def _snapshot_version(user_id: int, doc: dict):
    """Simpan isi dokumen saat ini sebagai versi sebelum ditimpa."""
    try:
        db.add_document_version(user_id, doc, max_versions_per_document())
    except Exception:
        pass


@router.put("/api/documents/{doc_id}")
def update_document_and_rerender(
    doc_id: int, payload: ModulAjarRPP, request: Request, user: dict = Depends(get_current_user)
):
    doc = db.get_document(user["id"], doc_id)
    if not doc or doc.get("doc_type") != "rpp":
        raise HTTPException(status_code=404, detail="Dokumen RPP tidak ditemukan.")

    _snapshot_version(user["id"], doc)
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
    pdf_path = doc.get("pdf_path") or (os.path.splitext(doc["docx_path"])[0] + ".pdf")
    export_rpp_to_pdf(rpp_data=payload, output_path=pdf_path, kop_config=profile.get("kop_surat"))
    db.update_document_json(
        user["id"], doc_id, payload.identitas.topik_materi,
        payload.identitas.mata_pelajaran, payload.identitas.fase_kelas, json_str,
        pdf_path=pdf_path,
    )
    _log_activity(request, user["id"], "document_edit", f"RPP: {payload.identitas.topik_materi}")
    return {
        "status": "updated",
        "download_url": f"/api/documents/{doc_id}/download",
        "download_pdf_url": f"/api/documents/{doc_id}/download-pdf",
    }


@router.post(
    "/api/documents/{doc_id}/regenerate-section",
    dependencies=[Depends(_rate_limit("generate-rpp", 10))],
)
def regenerate_rpp_section_endpoint(
    doc_id: int,
    req: RegenerateSectionRequest,
    request: Request,
    user: dict = Depends(get_current_user),
):
    """Susun ulang satu bagian RPP memakai AI, lalu render ulang .docx & .pdf."""
    doc = db.get_document(user["id"], doc_id)
    if not doc or doc.get("doc_type") != "rpp":
        raise HTTPException(status_code=404, detail="Dokumen RPP tidak ditemukan.")
    if not doc.get("module_id"):
        raise HTTPException(status_code=400, detail="Dokumen tidak terhubung dengan modul referensi.")
    module = db.get_module(user["id"], doc["module_id"])
    if not module:
        raise HTTPException(status_code=404, detail="Modul referensi untuk dokumen ini tidak ditemukan.")

    _snapshot_version(user["id"], doc)
    profile = _parse_user_profile(user)
    bagian = req.bagian.strip().lower()
    try:
        current = ModulAjarRPP.model_validate(json.loads(doc["json_content"]))
        updated, provider = regenerate_rpp_section(module["extracted_text"], current, bagian, profile)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun ulang bagian: {exc}")

    json_str = updated.model_dump_json(indent=2)
    with open(doc["json_path"], "w", encoding="utf-8") as f:
        f.write(json_str)
    export_rpp_to_docx(
        rpp_data=updated,
        template_path=TEMPLATE_PATH,
        output_path=doc["docx_path"],
        kop_config=profile.get("kop_surat"),
    )
    pdf_path = doc.get("pdf_path") or (os.path.splitext(doc["docx_path"])[0] + ".pdf")
    export_rpp_to_pdf(rpp_data=updated, output_path=pdf_path, kop_config=profile.get("kop_surat"))
    db.update_document_json(
        user["id"], doc_id, updated.identitas.topik_materi,
        updated.identitas.mata_pelajaran, updated.identitas.fase_kelas, json_str,
        pdf_path=pdf_path,
    )
    _log_activity(request, user["id"], "rpp_regenerate_section", f"{bagian} ({doc_id})")
    return {
        "status": "updated",
        "bagian": bagian,
        "provider_used": provider,
        "data": updated.model_dump(),
        "download_url": f"/api/documents/{doc_id}/download",
        "download_pdf_url": f"/api/documents/{doc_id}/download-pdf",
    }


@router.put("/api/soal/{doc_id}")
def update_soal_and_rerender(
    doc_id: int, payload: PaketBankSoal, request: Request, user: dict = Depends(get_current_user)
):
    doc = db.get_document(user["id"], doc_id)
    if not doc or doc.get("doc_type") != "soal":
        raise HTTPException(status_code=404, detail="Dokumen Bank Soal tidak ditemukan.")

    _snapshot_version(user["id"], doc)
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
    _log_activity(request, user["id"], "document_edit", f"Soal: {payload.identitas.topik_materi}")
    return {
        "status": "updated",
        "download_url": f"/api/documents/{doc_id}/download",
        "download_xlsx_url": f"/api/documents/{doc_id}/download-xlsx",
    }


@router.put("/api/ppt/{doc_id}")
def update_ppt_and_rerender(
    doc_id: int, payload: DeckPresentasi, request: Request, user: dict = Depends(get_current_user)
):
    doc = db.get_document(user["id"], doc_id)
    if not doc or doc.get("doc_type") != "ppt":
        raise HTTPException(status_code=404, detail="Dokumen Presentasi PPT tidak ditemukan.")

    _snapshot_version(user["id"], doc)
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
        pdf_path=pdf_path,
    )
    _log_activity(request, user["id"], "document_edit", f"PPT: {payload.judul_presentasi}")
    return {
        "status": "updated",
        "download_pptx_url": f"/api/documents/{doc_id}/download-pptx",
        "download_pdf_url": f"/api/documents/{doc_id}/download-pdf",
    }


@router.post("/api/documents/{doc_id}/versions/{version_id}/restore")
def restore_document_version(
    doc_id: int,
    version_id: int,
    request: Request,
    user: dict = Depends(get_current_user),
):
    """Kembalikan isi dokumen ke versi lama, lalu render ulang semua filenya."""
    doc = db.get_document(user["id"], doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan.")
    version = db.get_document_version(user["id"], doc_id, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Versi dokumen tidak ditemukan.")

    _snapshot_version(user["id"], doc)
    profile = _parse_user_profile(user)
    kop = profile.get("kop_surat")
    doc_type = doc["doc_type"]
    json_str = version["json_content"]

    try:
        if doc_type == "rpp":
            payload = ModulAjarRPP.model_validate_json(json_str)
            with open(doc["json_path"], "w", encoding="utf-8") as f:
                f.write(json_str)
            export_rpp_to_docx(rpp_data=payload, template_path=TEMPLATE_PATH, output_path=doc["docx_path"], kop_config=kop)
            pdf_path = doc.get("pdf_path") or (os.path.splitext(doc["docx_path"])[0] + ".pdf")
            export_rpp_to_pdf(rpp_data=payload, output_path=pdf_path, kop_config=kop)
            title, mapel, fase = payload.identitas.topik_materi, payload.identitas.mata_pelajaran, payload.identitas.fase_kelas
            pdf_out = pdf_path
        elif doc_type == "soal":
            payload = PaketBankSoal.model_validate_json(json_str)
            with open(doc["json_path"], "w", encoding="utf-8") as f:
                f.write(json_str)
            export_soal_to_docx(soal_data=payload, output_path=doc["docx_path"], kop_config=kop)
            if doc.get("xlsx_path"):
                export_soal_to_xlsx(soal_data=payload, output_path=doc["xlsx_path"])
            title, mapel, fase = payload.identitas.topik_materi, payload.identitas.mata_pelajaran, payload.identitas.fase_kelas
            pdf_out = None
        elif doc_type == "ppt":
            payload = DeckPresentasi.model_validate_json(json_str)
            with open(doc["json_path"], "w", encoding="utf-8") as f:
                f.write(json_str)
            export_ppt_to_pptx(deck=payload, output_path=doc["pptx_path"], kop_config=kop)
            pdf_path = doc.get("pdf_path") or (os.path.splitext(doc["pptx_path"])[0] + ".pdf")
            export_ppt_to_pdf(deck=payload, output_path=pdf_path, kop_config=kop)
            title, mapel, fase = payload.judul_presentasi, payload.mata_pelajaran, payload.fase_kelas
            pdf_out = pdf_path
        else:
            raise HTTPException(status_code=400, detail="Paket ZIP tidak mendukung riwayat versi.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal memulihkan versi: {exc}")

    db.update_document_json(user["id"], doc_id, title, mapel, fase, json_str, pdf_path=pdf_out)
    _log_activity(request, user["id"], "document_restore", f"Versi #{version_id} ({doc_type}: {title})")
    return {
        "status": "restored",
        "version_id": version_id,
        "download_url": f"/api/documents/{doc_id}/download",
        "download_pdf_url": f"/api/documents/{doc_id}/download-pdf",
    }
