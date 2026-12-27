"""Runner pembuatan dokumen (RPP, Bank Soal, PPT, Paket) beserta rollback paket."""
import hashlib
import json
import os
import time
import zipfile

import config
import database as db
from ai_generator import generate_rpp_from_module
from api_schemas import GeneratePaketRequest, GeneratePPTRequest, GenerateRPPRequest, GenerateSoalRequest
from config import TEMPLATE_PATH
from deps import (
    _enforce_ppt_identity,
    _enforce_soal_identity,
    _enforce_user_identity,
    _prune_user_documents,
    _remove_document_files,
    _remove_file_quiet,
    _resolve_unique_paket_paths,
    _today_indonesian,
    _user_output_dir,
)
from exporter import export_rpp_to_docx, export_rpp_to_pdf, resolve_unique_output_paths
from ppt_exporter import export_ppt_to_pdf, export_ppt_to_pptx, resolve_unique_ppt_paths
from ppt_generator import generate_ppt_from_module
from ppt_schemas import DeckPresentasi
from schemas import ModulAjarRPP
from soal_exporter import export_soal_to_docx, export_soal_to_xlsx, resolve_unique_soal_paths
from soal_generator import generate_soal_from_module
from soal_schemas import PaketBankSoal

# Parameter yang memengaruhi isi hasil AI. Identitas guru/sekolah tidak ikut kunci cache.
AI_CACHE_FIELDS = {
    "rpp": (
        "mata_pelajaran",
        "topik_materi",
        "fase_kelas",
        "alokasi_waktu",
        "model_pembelajaran",
        "target_peserta_didik",
    ),
    "soal": (
        "mata_pelajaran",
        "topik_materi",
        "fase_kelas",
        "jenis_asesmen",
        "alokasi_waktu",
        "jumlah_pg",
        "jumlah_opsi",
        "jumlah_uraian",
        "tingkat_kesulitan",
        "referensi_soal_lama",
    ),
    "ppt": (
        "mata_pelajaran",
        "topik_materi",
        "fase_kelas",
        "jumlah_slide",
        "tema_warna",
        "gaya_penyampaian",
    ),
}


def _ai_cache_key(kind: str, module: dict, cfg: dict) -> str:
    relevant = {key: cfg.get(key) for key in AI_CACHE_FIELDS.get(kind, ())}
    raw = json.dumps(
        {
            "kind": kind,
            "file_hash": module.get("file_hash", ""),
            "page_range": module.get("page_range", ""),
            "text_len": len(module.get("extracted_text", "")),
            "cfg": relevant,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return f"{kind}:{hashlib.sha256(raw.encode('utf-8')).hexdigest()}"


def _generate_cached(kind: str, module: dict, cfg: dict, model_cls, generator):
    """Pakai hasil AI tersimpan bila modul dan parameter sama; jika tidak, panggil AI lalu simpan."""
    if not config.ai_cache_enabled():
        return generator()
    key = _ai_cache_key(kind, module, cfg)
    hit = db.get_ai_cache(key)
    if hit:
        try:
            return model_cls.model_validate_json(hit["payload"]), hit["provider"]
        except Exception:
            pass
    result, provider = generator()
    try:
        db.save_ai_cache(
            key,
            kind,
            provider,
            result.model_dump_json(),
            max_entries=config.ai_cache_max_entries(),
        )
    except Exception:
        pass
    return result, provider


def _rollback_paket_job(user_id: int, created_docs: list, extra_files: list):
    """Batalkan dokumen & file yang sudah dibuat jika Paket Ajar gagal di tengah jalan."""
    for saved in created_docs:
        doc = db.delete_document(user_id, saved["id"])
        if doc:
            _remove_document_files(doc)
    for path in extra_files:
        _remove_file_quiet(path)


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
    rpp_result, used_provider = _generate_cached(
        "rpp", module, cfg, ModulAjarRPP, lambda: generate_rpp_from_module(module["extracted_text"], cfg)
    )
    _enforce_user_identity(rpp_result, cfg)

    json_path, docx_path, pdf_path = resolve_unique_output_paths(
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
    export_rpp_to_pdf(
        rpp_data=rpp_result,
        output_path=pdf_path,
        kop_config=profile.get("kop_surat"),
    )
    _prune_user_documents(user_id)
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
        pdf_path=pdf_path,
    )
    return saved, rpp_result, used_provider, docx_path, pdf_path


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
    soal_result, used_provider = _generate_cached(
        "soal", module, cfg, PaketBankSoal, lambda: generate_soal_from_module(module["extracted_text"], cfg)
    )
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

    _prune_user_documents(user_id)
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
    deck_result, used_provider = _generate_cached(
        "ppt", module, cfg, DeckPresentasi, lambda: generate_ppt_from_module(module["extracted_text"], cfg)
    )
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

    _prune_user_documents(user_id)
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


# ================= PEMBUNGKUS HASIL (dipakai endpoint sinkron & antrian job) ====================

def run_rpp_result(user_id: int, profile: dict, module: dict, req: GenerateRPPRequest) -> dict:
    t0 = time.time()
    saved, rpp_res, provider, docx_path, pdf_path = _run_rpp_job(user_id, profile, module, req)
    db.add_audit_log(user_id, "generate_rpp", f"RPP #{saved['id']}: {saved['title']}")
    db.log_usage(user_id, "rpp")
    return {
        "document_id": saved["id"],
        "elapsed": round(time.time() - t0, 2),
        "provider_used": provider,
        "docx_filename": os.path.basename(docx_path),
        "pdf_filename": os.path.basename(pdf_path),
        "download_url": f"/api/documents/{saved['id']}/download",
        "download_pdf_url": f"/api/documents/{saved['id']}/download-pdf",
        "data": rpp_res.model_dump(),
    }


def run_soal_result(user_id: int, profile: dict, module: dict, req: GenerateSoalRequest) -> dict:
    t0 = time.time()
    saved, soal_res, provider, docx_path, xlsx_path = _run_soal_job(user_id, profile, module, req)
    db.add_audit_log(user_id, "generate_soal", f"Bank Soal #{saved['id']}: {saved['title']}")
    db.log_usage(user_id, "soal")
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


def run_ppt_result(user_id: int, profile: dict, module: dict, req: GeneratePPTRequest) -> dict:
    t0 = time.time()
    saved, deck_res, provider, pptx_path, pdf_path = _run_ppt_job(user_id, profile, module, req)
    db.add_audit_log(user_id, "generate_ppt", f"PPT #{saved['id']}: {saved['title']}")
    db.log_usage(user_id, "ppt")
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


def run_paket_result(user_id: int, profile: dict, module: dict, req: GeneratePaketRequest) -> dict:
    """Susun RPP + Bank Soal + PPT + arsip ZIP. Rollback otomatis bila gagal di tengah."""
    t0 = time.time()
    created_docs: list = []
    extra_files: list = []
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
        saved_rpp, rpp_res, prov_rpp, rpp_docx, rpp_pdf = _run_rpp_job(user_id, profile, module, rpp_req)
        created_docs.append(saved_rpp)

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
        saved_soal, _, prov_soal, soal_docx, soal_xlsx = _run_soal_job(user_id, profile, module, soal_req)
        created_docs.append(saved_soal)

        # 3. Presentasi PPT (.pptx & .pdf)
        ppt_req = GeneratePPTRequest(
            module_id=req.module_id,
            mata_pelajaran=detected_mapel,
            topik_materi=detected_topik,
            fase_kelas=req.fase_kelas,
            jumlah_slide=req.jumlah_slide,
            tema_warna=req.tema_warna,
        )
        saved_ppt, _, prov_ppt, ppt_pptx, ppt_pdf = _run_ppt_job(user_id, profile, module, ppt_req)
        created_docs.append(saved_ppt)

        # 4. Kemas seluruh hasil ke 1 file ZIP
        manifest_path, zip_path = _resolve_unique_paket_paths(
            output_dir=_user_output_dir(user_id),
            custom_name=req.nama_paket,
            mapel=detected_mapel,
            topik=detected_topik,
        )
        extra_files.extend([manifest_path, zip_path])
        bundle_files = [
            (rpp_docx, f"01_RPP_{os.path.basename(rpp_docx)}"),
            (rpp_pdf, f"01b_RPP_{os.path.basename(rpp_pdf)}"),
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

        _prune_user_documents(user_id)
        saved_paket = db.save_document(
            user_id=user_id,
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
    except Exception:
        _rollback_paket_job(user_id, created_docs, extra_files)
        raise

    db.add_audit_log(user_id, "generate_paket", f"Paket #{saved_paket['id']}: {detected_topik}")
    db.log_usage(user_id, "paket")
    return {
        "document_id": saved_paket["id"],
        "elapsed": round(time.time() - t0, 2),
        "mata_pelajaran": detected_mapel,
        "topik_materi": detected_topik,
        "zip_filename": os.path.basename(zip_path),
        "download_zip_url": f"/api/documents/{saved_paket['id']}/download-zip",
        "items": {
            "rpp": {
                "id": saved_rpp["id"],
                "download_docx": f"/api/documents/{saved_rpp['id']}/download",
                "download_pdf": f"/api/documents/{saved_rpp['id']}/download-pdf",
            },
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
