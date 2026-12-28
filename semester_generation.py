"""Runner pembuatan dokumen semester: perencanaan (ATP/Prota/Promes), rapor, dan paket semester."""
import json
import os
import shutil
import time
import zipfile

import database as db
import semester
from api_schemas import (
    GeneratePaketRequest,
    RaporRequest,
    SemesterPaketRequest,
    SemesterPlanningRequest,
)
from deps import _prune_user_documents, _remove_document_files, _remove_file_quiet, _user_output_dir
from semester_exporter import (
    export_atp_docx,
    export_plan_xlsx,
    export_promes_docx,
    export_prota_docx,
    export_rapor_docx,
    export_rapor_pdf,
    export_rapor_xlsx,
    resolve_plan_paths,
    resolve_rapor_paths,
)

PLAN_KINDS = (
    ("atp", "ATP", export_atp_docx),
    ("prota", "Prota", export_prota_docx),
    ("promes", "Promes", export_promes_docx),
)


def _resolve_tahun(req, profile: dict) -> str:
    return (req.tahun_pelajaran or "").strip() or profile.get("tahun_pelajaran", "2026/2027")


def _planning_context(user_id: int, req: SemesterPlanningRequest, profile: dict) -> dict:
    tahun = _resolve_tahun(req, profile)
    mapel = req.mata_pelajaran.strip()
    module = None
    if req.module_id:
        module = db.get_module(user_id, req.module_id)
        if not module:
            raise ValueError("Modul tidak ditemukan di pustaka Anda.")
    topics = []
    if req.topik.strip():
        topics = [line.strip(" -•*") for line in req.topik.splitlines() if line.strip()]
        topics = [t for t in topics if t]
    elif module:
        topics = semester.extract_topics(module["extracted_text"], max_topics=max(1, min(20, req.max_topik)), fallback=mapel or "Materi Pokok")
    if not topics:
        topics = [mapel or "Materi Pokok"]
    if not mapel and module:
        mapel = os.path.splitext(module["filename"])[0][:60]
    cp = req.cp.strip() or (
        f"Peserta didik mampu memahami dan menerapkan konsep {mapel or 'mata pelajaran'} "
        "secara kontekstual sesuai fase."
    )
    cal = db.get_calendar(user_id, tahun, int(req.semester))
    weeks = []
    if cal:
        weeks = semester.build_weeks(cal["start_date"], cal["end_date"], semester.parse_holidays(cal["holidays_json"]))
    data = semester.build_planning(
        mata_pelajaran=mapel,
        fase_kelas=req.fase_kelas.strip() or "Fase E / Kelas X",
        cp=cp,
        topics=topics,
        semester=int(req.semester),
        tahun_pelajaran=tahun,
        weeks=weeks,
        jp_per_topik=req.jp_per_topik,
    )
    return {
        "module": module,
        "mapel": mapel or "Mata Pelajaran",
        "tahun": tahun,
        "data": data,
        "topics": topics,
        "cp": cp,
    }


def _rollback_docs(user_id: int, docs: list, files: list):
    for doc in docs:
        removed = db.delete_document(user_id, doc["id"])
        if removed:
            _remove_document_files(removed)
    for path in files:
        _remove_file_quiet(path)


def _create_planning_docs(user_id: int, profile: dict, req: SemesterPlanningRequest) -> dict:
    ctx = _planning_context(user_id, req, profile)
    data = ctx["data"]
    created = []
    files = []
    try:
        for kind, label, export_docx in PLAN_KINDS:
            json_path, docx_path, xlsx_path = resolve_plan_paths(
                _user_output_dir(user_id),
                kind,
                ctx["mapel"],
                req.fase_kelas,
                int(req.semester),
                req.nama_dokumen,
            )
            files.extend([json_path, docx_path, xlsx_path])
            payload = {
                **data,
                "nama_penyusun": profile.get("nama_penyusun", ""),
                "satuan_pendidikan": profile.get("satuan_pendidikan", ""),
                "kepala_sekolah": profile.get("nama_kepala_sekolah", ""),
                "kota_tanggal": "",
            }
            json_str = json.dumps(payload, ensure_ascii=False, indent=2)
            with open(json_path, "w", encoding="utf-8") as f:
                f.write(json_str)
            export_docx(payload, profile, docx_path)
            export_plan_xlsx(payload, kind, xlsx_path)
            title = f"{label} {ctx['mapel']} - {req.fase_kelas} Sem {req.semester}"
            saved = db.save_document(
                user_id=user_id,
                module_id=req.module_id,
                doc_type=kind,
                title=title,
                mata_pelajaran=ctx["mapel"],
                fase_kelas=req.fase_kelas,
                provider_used="Aturan Kurikulum",
                json_content=json_str,
                json_path=json_path,
                docx_path=docx_path,
                xlsx_path=xlsx_path,
            )
            created.append(saved)
        _prune_user_documents(user_id)
        # _prune_user_documents bisa menghapus dokumen lama; file kita tetap aman karena masih ada di DB.
    except Exception:
        _rollback_docs(user_id, created, files)
        raise
    return {"ctx": ctx, "docs": created}


def run_planning_result(user_id: int, profile: dict, req: SemesterPlanningRequest) -> dict:
    t0 = time.time()
    result = _create_planning_docs(user_id, profile, req)
    ctx = result["ctx"]
    docs = result["docs"]
    by_kind = {d["doc_type"]: d for d in docs}
    db.add_audit_log(user_id, "generate_perencanaan", f"ATP/Prota/Promes: {ctx['mapel']} Sem {req.semester}")
    db.log_usage(user_id, "perencanaan")
    return {
        "elapsed": round(time.time() - t0, 2),
        "provider_used": "Aturan Kurikulum",
        "mata_pelajaran": ctx["mapel"],
        "semester": int(req.semester),
        "topik": ctx["topics"],
        "documents": {
            kind: {
                "document_id": by_kind[kind]["id"],
                "download_url": f"/api/documents/{by_kind[kind]['id']}/download",
                "download_xlsx_url": f"/api/documents/{by_kind[kind]['id']}/download-xlsx",
                "filename": os.path.basename(by_kind[kind]["docx_path"]),
            }
            for kind in ("atp", "prota", "promes")
        },
        "data": ctx["data"],
    }


def run_rapor_result(user_id: int, profile: dict, req: RaporRequest) -> dict:
    t0 = time.time()
    kelas = req.kelas.strip()
    students = db.list_students(user_id, kelas=kelas)
    if not students:
        raise ValueError("Belum ada data siswa. Tambahkan siswa terlebih dahulu di tab Semester.")
    student_ids = {s["id"] for s in students}
    grades = [g for g in db.list_grades(user_id, req.mata_pelajaran.strip()) if g["student_id"] in student_ids]
    attendance = db.attendance_summary(user_id)
    tahun = _resolve_tahun(req, profile)
    data = semester.build_rapor(
        profile=profile,
        students=students,
        grades=grades,
        attendance_rows=attendance,
        semester=int(req.semester),
        tahun_pelajaran=tahun,
        kelas=kelas,
        kktp=req.kktp,
        catatan=req.catatan,
        wali_kelas=req.wali_kelas,
    )
    json_path, zip_path, xlsx_path = resolve_rapor_paths(_user_output_dir(user_id), kelas, int(req.semester), req.nama_dokumen)
    tmp_dir = os.path.join(_user_output_dir(user_id), f"_tmp_rapor_{os.getpid()}_{int(time.time() * 1000)}")
    try:
        os.makedirs(tmp_dir, exist_ok=True)
        files_to_zip = []
        for idx, siswa in enumerate(data["siswa"], start=1):
            safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in siswa["nama"])[:40] or f"Siswa_{idx}"
            base_name = f"Rapor_{idx:02d}_{safe}"
            docx_path = os.path.join(tmp_dir, f"{base_name}.docx")
            pdf_path = os.path.join(tmp_dir, f"{base_name}.pdf")
            export_rapor_docx(siswa, docx_path)
            export_rapor_pdf(siswa, pdf_path)
            files_to_zip.append((docx_path, os.path.basename(docx_path)))
            files_to_zip.append((pdf_path, os.path.basename(pdf_path)))
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for src, arc in files_to_zip:
                zf.write(src, arcname=arc)
        export_rapor_xlsx(data, xlsx_path)
        json_str = json.dumps(
            {
                **data,
                "nama_penyusun": profile.get("nama_penyusun", ""),
                "kota_tanggal": "",
            },
            ensure_ascii=False,
            indent=2,
        )
        with open(json_path, "w", encoding="utf-8") as f:
            f.write(json_str)
    except Exception:
        for path in (json_path, zip_path, xlsx_path):
            _remove_file_quiet(path)
        raise
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    _prune_user_documents(user_id)
    title = f"Rapor {kelas or 'Semua Kelas'} Semester {req.semester}"
    saved = db.save_document(
        user_id=user_id,
        module_id=None,
        doc_type="rapor",
        title=title,
        mata_pelajaran=req.mata_pelajaran.strip() or "Semua Mapel",
        fase_kelas=kelas or "-",
        provider_used="Aturan Kurikulum",
        json_content=json_str,
        json_path=json_path,
        xlsx_path=xlsx_path,
        zip_path=zip_path,
    )
    db.add_audit_log(user_id, "generate_rapor", f"Rapor #{saved['id']}: {title}")
    db.log_usage(user_id, "rapor")
    return {
        "document_id": saved["id"],
        "elapsed": round(time.time() - t0, 2),
        "jumlah_siswa": len(data["siswa"]),
        "kelas_rata_rata": data["siswa"][0]["rata_rata"] if data["siswa"] else 0,
        "wali_kelas": data.get("wali_kelas", ""),
        "zip_filename": os.path.basename(zip_path),
        "xlsx_filename": os.path.basename(xlsx_path),
        "download_zip_url": f"/api/documents/{saved['id']}/download-zip",
        "download_xlsx_url": f"/api/documents/{saved['id']}/download-xlsx",
        "data": data,
    }


def run_semester_paket_result(user_id: int, profile: dict, req: SemesterPaketRequest) -> dict:
    """Paket Satu Semester: ATP/Prota/Promes + RPP + Bank Soal + PPT dalam satu ZIP."""
    t0 = time.time()
    created_docs: list = []
    extra_files: list = []
    try:
        planning_req = SemesterPlanningRequest(
            module_id=req.module_id,
            mata_pelajaran=req.mata_pelajaran,
            fase_kelas=req.fase_kelas,
            cp=req.cp,
            topik=req.topik,
            semester=req.semester,
            tahun_pelajaran=req.tahun_pelajaran,
            jp_per_topik=req.jp_per_topik,
            max_topik=req.max_topik,
            nama_dokumen=req.nama_dokumen,
        )
        planned = _create_planning_docs(user_id, profile, planning_req)
        created_docs.extend(planned["docs"])
        ctx = planned["ctx"]

        import generation  # impor lokal untuk menghindari ketergantungan melingkar

        paket_req = GeneratePaketRequest(
            module_id=req.module_id,
            mata_pelajaran=ctx["mapel"] if req.mata_pelajaran.strip() else req.mata_pelajaran,
            topik_materi=", ".join(ctx["topics"][:2]) if not req.topik.strip() else req.topik,
            fase_kelas=req.fase_kelas,
            nama_paket=req.nama_paket,
            alokasi_waktu_rpp=req.alokasi_waktu_rpp,
            model_pembelajaran=req.model_pembelajaran,
            jumlah_pg=req.jumlah_pg,
            jumlah_opsi=req.jumlah_opsi,
            jumlah_uraian=req.jumlah_uraian,
            jumlah_slide=req.jumlah_slide,
            tema_warna=req.tema_warna,
        )
        paket = generation.run_paket_result(user_id, profile, ctx["module"], paket_req)
        for doc_id in [paket["document_id"]] + [it["id"] for it in paket.get("items", {}).values()]:
            doc_obj = db.get_document(user_id, doc_id)
            if doc_obj:
                created_docs.append(doc_obj)

        base = "Paket_Semester_" + (ctx["mapel"] or "Mapel").replace(" ", "_")
        zip_path = os.path.join(_user_output_dir(user_id), f"{base}_{int(time.time())}.zip")
        manifest_path = os.path.splitext(zip_path)[0] + ".json"
        extra_files.extend([zip_path, manifest_path])
        bundle = []
        for d in planned["docs"]:
            if d.get("docx_path") and os.path.isfile(d["docx_path"]):
                bundle.append((d["docx_path"], f"00_{d['doc_type'].upper()}_{os.path.basename(d['docx_path'])}"))
            if d.get("xlsx_path") and os.path.isfile(d["xlsx_path"]):
                bundle.append((d["xlsx_path"], f"00_{d['doc_type'].upper()}_{os.path.basename(d['xlsx_path'])}"))
        for item_kind, item in paket.get("items", {}).items():
            item_doc = db.get_document(user_id, item["id"])
            if not item_doc:
                continue
            for key, label in (
                ("docx_path", "docx"),
                ("xlsx_path", "xlsx"),
                ("pptx_path", "pptx"),
                ("pdf_path", "pdf"),
            ):
                path = item_doc.get(key)
                if path and os.path.isfile(path):
                    bundle.append((path, f"01_{item_kind.upper()}_{os.path.basename(path)}"))
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for src, arc in bundle:
                zf.write(src, arcname=arc)
        manifest = {
            "mata_pelajaran": ctx["mapel"],
            "fase_kelas": req.fase_kelas,
            "semester": int(req.semester),
            "tahun_pelajaran": ctx["tahun"],
            "perencanaan_doc_ids": [d["id"] for d in planned["docs"]],
            "paket_doc_id": paket["document_id"],
            "items": paket.get("items", {}),
        }
        manifest_str = json.dumps(manifest, ensure_ascii=False, indent=2)
        with open(manifest_path, "w", encoding="utf-8") as f:
            f.write(manifest_str)

        _prune_user_documents(user_id)
        saved = db.save_document(
            user_id=user_id,
            module_id=req.module_id,
            doc_type="semester",
            title=f"Paket Satu Semester: {ctx['mapel']} Sem {req.semester}",
            mata_pelajaran=ctx["mapel"],
            fase_kelas=req.fase_kelas,
            provider_used="Aturan Kurikulum + AI",
            json_content=manifest_str,
            json_path=manifest_path,
            zip_path=zip_path,
        )
    except Exception:
        _rollback_docs(user_id, created_docs, extra_files)
        raise

    db.add_audit_log(user_id, "generate_paket_semester", f"Paket Semester #{saved['id']}: {ctx['mapel']}")
    db.log_usage(user_id, "paket_semester")
    return {
        "document_id": saved["id"],
        "elapsed": round(time.time() - t0, 2),
        "mata_pelajaran": ctx["mapel"],
        "semester": int(req.semester),
        "zip_filename": os.path.basename(zip_path),
        "download_zip_url": f"/api/documents/{saved['id']}/download-zip",
        "perencanaan": {
            kind: f"/api/documents/{d['id']}/download"
            for kind, d in ((d["doc_type"], d) for d in planned["docs"])
        },
        "paket": paket,
    }
