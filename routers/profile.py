"""Endpoint profil guru dan kop surat (termasuk unggah/hapus logo)."""
import os
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

import database as db
from config import MAX_LOGO_BYTES
from deps import (
    _detect_logo_ext,
    _log_activity,
    _parse_user_profile,
    _rate_limit,
    _read_upload_limited,
    _remove_logo_side_files,
    _user_logo_dir,
    get_current_user,
)

router = APIRouter()


@router.get("/api/profile")
def get_profile(user: dict = Depends(get_current_user)):
    return _parse_user_profile(user)


@router.post("/api/profile", dependencies=[Depends(_rate_limit("profile", 20))])
async def update_profile(
    request: Request,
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
    gaya_kop: str = Form("formal"),
    hapus_logo_kiri: bool = Form(False),
    hapus_logo_kanan: bool = Form(False),
    logo_kiri: Optional[UploadFile] = File(None),
    logo_kanan: Optional[UploadFile] = File(None),
    user: dict = Depends(get_current_user),
):
    existing = _parse_user_profile(user)
    old_kop = existing.get("kop_surat", {})
    logo_dir = _user_logo_dir(user["id"])

    new_paths = {
        "kiri": "" if hapus_logo_kiri else old_kop.get("logo_kiri", ""),
        "kanan": "" if hapus_logo_kanan else old_kop.get("logo_kanan", ""),
    }
    uploads = {"kiri": logo_kiri, "kanan": logo_kanan}
    hapus_flags = {"kiri": hapus_logo_kiri, "kanan": hapus_logo_kanan}

    for side in ("kiri", "kanan"):
        upload = uploads[side]
        if upload and upload.filename:
            ext = os.path.splitext(upload.filename)[1].lower()
            if ext not in (".png", ".jpg", ".jpeg"):
                raise HTTPException(status_code=400, detail="Logo harus berformat PNG atau JPG.")
            content = await _read_upload_limited(
                upload, MAX_LOGO_BYTES, "Ukuran logo melebihi batas maksimal 3 MB."
            )
            detected_ext = _detect_logo_ext(content)
            if not detected_ext:
                raise HTTPException(
                    status_code=400,
                    detail="Isi file logo bukan gambar PNG atau JPG yang valid.",
                )
            target_path = os.path.join(logo_dir, f"logo_{side}{detected_ext}")
            with open(target_path, "wb") as f:
                f.write(content)
            _remove_logo_side_files(logo_dir, side, keep=target_path)
            new_paths[side] = target_path
        elif hapus_flags[side]:
            new_paths[side] = ""
            _remove_logo_side_files(logo_dir, side)

    path_kiri = new_paths["kiri"]
    path_kanan = new_paths["kanan"]
    gaya = gaya_kop.strip().lower()
    if gaya not in ("formal", "ringkas"):
        gaya = "formal"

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
            "gaya_kop": gaya,
        },
    }
    db.save_user_profile(user["id"], profile)
    _log_activity(request, user["id"], "profile_update", "Profil & kop surat disimpan")
    return {"status": "ok", "profile": profile}
