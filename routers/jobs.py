"""Endpoint antrian job: kirim pekerjaan panjang, lalu polling status/ hasil."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

import database as db
import generation
from api_schemas import (
    GeneratePaketRequest,
    GeneratePPTRequest,
    GenerateRPPRequest,
    GenerateSoalRequest,
    SemesterPaketRequest,
)
from deps import _check_generate_quota, _rate_limit, _require_complete_profile, get_current_user
from jobs import job_queue
import semester_generation

router = APIRouter()


def _submit(kind: str, user: dict, func, message: str):
    job = job_queue.submit(kind, user["id"], func, message)
    return JSONResponse(status_code=202, content=job)


@router.post("/api/jobs/rpp", dependencies=[Depends(_rate_limit("generate-rpp", 10))])
def submit_rpp_job(req: GenerateRPPRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    _check_generate_quota(user["id"])
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")
    user_id = user["id"]
    return _submit(
        "rpp",
        user,
        lambda: generation.run_rpp_result(user_id, profile, module, req),
        "Menyusun RPP via Multi-Provider AI Router...",
    )


@router.post("/api/jobs/soal", dependencies=[Depends(_rate_limit("generate-soal", 10))])
def submit_soal_job(req: GenerateSoalRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    _check_generate_quota(user["id"])
    if req.jumlah_pg <= 0 and req.jumlah_uraian <= 0:
        raise HTTPException(status_code=400, detail="Minimal harus ada 1 soal Pilihan Ganda atau Uraian.")
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")
    user_id = user["id"]
    return _submit(
        "soal",
        user,
        lambda: generation.run_soal_result(user_id, profile, module, req),
        "Menyusun soal, kisi-kisi, kunci & pembahasan...",
    )


@router.post("/api/jobs/ppt", dependencies=[Depends(_rate_limit("generate-ppt", 10))])
def submit_ppt_job(req: GeneratePPTRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    _check_generate_quota(user["id"])
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")
    user_id = user["id"]
    return _submit(
        "ppt",
        user,
        lambda: generation.run_ppt_result(user_id, profile, module, req),
        "Merancang slide presentasi (.pptx & .pdf) beserta speaker notes...",
    )


@router.post("/api/jobs/paket", dependencies=[Depends(_rate_limit("generate-paket", 5))])
def submit_paket_job(req: GeneratePaketRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    _check_generate_quota(user["id"])
    if req.jumlah_pg <= 0 and req.jumlah_uraian <= 0:
        raise HTTPException(status_code=400, detail="Minimal harus ada 1 soal Pilihan Ganda atau Uraian.")
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")
    user_id = user["id"]
    return _submit(
        "paket",
        user,
        lambda: generation.run_paket_result(user_id, profile, module, req),
        "Menyusun RPP, Bank Soal, dan PPT berurutan (mohon tunggu)...",
    )


@router.post("/api/jobs/semester-paket", dependencies=[Depends(_rate_limit("generate-paket", 5))])
def submit_semester_paket_job(req: SemesterPaketRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    _check_generate_quota(user["id"])
    if not req.module_id:
        raise HTTPException(status_code=400, detail="Pilih modul referensi terlebih dahulu.")
    if req.jumlah_pg <= 0 and req.jumlah_uraian <= 0:
        raise HTTPException(status_code=400, detail="Minimal harus ada 1 soal Pilihan Ganda atau Uraian.")
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")
    user_id = user["id"]
    return _submit(
        "semester_paket",
        user,
        lambda: semester_generation.run_semester_paket_result(user_id, profile, req),
        "Menyusun ATP, Prota, Promes, RPP, Bank Soal, dan PPT dalam satu paket...",
    )


@router.get("/api/jobs/{job_id}")
def get_job_status(job_id: str, user: dict = Depends(get_current_user)):
    job = job_queue.get(job_id, user["id"])
    if not job:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    return job
