"""Endpoint generator sinkron: RPP, Bank Soal, Presentasi PPT, dan Paket 1-Klik.

Endpoint ini tetap tersedia untuk kompatibilitas. Frontend memakai versi antrian job
di `routers/jobs.py` agar request panjang tidak memblokir.
"""
from fastapi import APIRouter, Depends, HTTPException

import database as db
import generation
from api_schemas import (
    GeneratePaketRequest,
    GeneratePPTRequest,
    GenerateRPPRequest,
    GenerateSoalRequest,
)
from deps import _check_generate_quota, _rate_limit, _require_complete_profile, get_current_user

router = APIRouter()


@router.post("/api/rpp/generate", dependencies=[Depends(_rate_limit("generate-rpp", 10))])
def generate_rpp_endpoint(req: GenerateRPPRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    _check_generate_quota(user["id"])
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")
    try:
        return generation.run_rpp_result(user["id"], profile, module, req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun RPP: {exc}")


@router.post("/api/soal/generate", dependencies=[Depends(_rate_limit("generate-soal", 10))])
def generate_soal_endpoint(req: GenerateSoalRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    _check_generate_quota(user["id"])
    if req.jumlah_pg <= 0 and req.jumlah_uraian <= 0:
        raise HTTPException(status_code=400, detail="Minimal harus ada 1 soal Pilihan Ganda atau Uraian.")
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")
    try:
        return generation.run_soal_result(user["id"], profile, module, req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun Bank Soal: {exc}")


@router.post("/api/ppt/generate", dependencies=[Depends(_rate_limit("generate-ppt", 10))])
def generate_ppt_endpoint(req: GeneratePPTRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    _check_generate_quota(user["id"])
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")
    try:
        return generation.run_ppt_result(user["id"], profile, module, req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun Presentasi PPT: {exc}")


@router.post("/api/paket/generate", dependencies=[Depends(_rate_limit("generate-paket", 5))])
def generate_paket_endpoint(req: GeneratePaketRequest, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    _check_generate_quota(user["id"])
    if req.jumlah_pg <= 0 and req.jumlah_uraian <= 0:
        raise HTTPException(status_code=400, detail="Minimal harus ada 1 soal Pilihan Ganda atau Uraian.")
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")
    try:
        return generation.run_paket_result(user["id"], profile, module, req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun Paket Ajar: {exc}")
