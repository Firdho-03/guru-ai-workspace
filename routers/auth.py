"""Endpoint autentikasi: register, login, logout, cek sesi."""
import hashlib
import hmac
import json
import os
import re
import urllib.request

from fastapi import APIRouter, Depends, HTTPException, Request, Response

import auth
import config
import database as db
from api_schemas import ForgotPasswordRequest, LoginRequest, RegisterRequest, ResetPasswordRequest
from config import SESSION_COOKIE_NAME
from deps import (
    _default_profile,
    _log_activity,
    _rate_limit,
    _registration_policy,
    _set_session_cookie,
    get_current_user,
)
from profil_manager import load_profile as load_legacy_profile

router = APIRouter()


@router.post("/api/auth/register", dependencies=[Depends(_rate_limit("register", 5))])
def register_user(req: RegisterRequest, response: Response, request: Request):
    db.delete_expired_sessions()
    full_name = req.full_name.strip()
    email = req.email.strip().lower()

    mode, invite_code = _registration_policy()
    if mode == "closed":
        raise HTTPException(status_code=403, detail="Pendaftaran akun baru sedang ditutup.")
    if mode != "open":
        if invite_code:
            if not hmac.compare_digest(req.invite_code.strip(), invite_code):
                raise HTTPException(status_code=403, detail="Kode undangan tidak valid.")
        elif db.count_users() > 0:
            raise HTTPException(
                status_code=403,
                detail="Pendaftaran memerlukan kode undangan. Hubungi pengelola aplikasi.",
            )

    if len(full_name) < 2:
        raise HTTPException(status_code=400, detail="Nama lengkap minimal 2 karakter.")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HTTPException(status_code=400, detail="Format email tidak valid.")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Password minimal 6 karakter.")
    if db.get_user_by_email(email):
        raise HTTPException(status_code=409, detail="Email sudah terdaftar. Silakan masuk.")

    is_first = db.count_users() == 0
    initial_profile = _default_profile(full_name)
    if is_first:
        legacy_prof = load_legacy_profile()
        if isinstance(legacy_prof, dict) and legacy_prof.get("satuan_pendidikan"):
            initial_profile.update({k: v for k, v in legacy_prof.items() if k != "kop_surat"})
            if isinstance(legacy_prof.get("kop_surat"), dict):
                initial_profile["kop_surat"].update(legacy_prof["kop_surat"])

    user = db.create_user(email, full_name, auth.hash_password(req.password), initial_profile)
    if is_first:
        db.claim_legacy_data_for_user(user["id"])

    token = auth.generate_session_token()
    db.create_session(user["id"], token)
    _set_session_cookie(response, token)
    _log_activity(request, user["id"], "register", f"Akun baru: {email}")

    return {
        "user": {"id": user["id"], "email": user["email"], "full_name": user["full_name"]},
        "migrated_legacy": is_first,
    }


@router.post("/api/auth/login", dependencies=[Depends(_rate_limit("login", 10))])
def login_user(req: LoginRequest, response: Response, request: Request):
    db.delete_expired_sessions()
    user = db.get_user_by_email(req.email.strip().lower())
    if not user or not auth.verify_password(req.password, user["password_hash"]):
        if user:
            _log_activity(request, user["id"], "login_failed", "Password salah")
        raise HTTPException(status_code=401, detail="Email atau password salah.")

    token = auth.generate_session_token()
    db.create_session(user["id"], token)
    _set_session_cookie(response, token)
    _log_activity(request, user["id"], "login", "Login berhasil")
    return {"user": {"id": user["id"], "email": user["email"], "full_name": user["full_name"]}}


@router.post("/api/auth/logout")
def logout_user(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE_NAME, "")
    current = db.get_user_by_session(token)
    db.delete_session(token)
    if current:
        _log_activity(request, current["id"], "logout", "Keluar dari perangkat ini")
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@router.post("/api/auth/logout-all")
def logout_all_devices(request: Request, response: Response, user: dict = Depends(get_current_user)):
    """Hapus semua sesi login milik akun ini di semua perangkat."""
    db.delete_user_sessions(user["id"])
    _log_activity(request, user["id"], "logout_all", "Keluar dari semua perangkat")
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out_all"}


@router.get("/api/auth/me")
def get_me(user: dict = Depends(get_current_user)):
    return {"user": {"id": user["id"], "email": user["email"], "full_name": user["full_name"]}}


def _hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _send_reset_email(email: str, link: str):
    """Kirim tautan reset lewat Resend bila RESEND_API_KEY diisi; jika tidak, tulis ke log server."""
    api_key = os.getenv("RESEND_API_KEY", "").strip()
    if not api_key:
        print(f"[reset-password] Tautan reset untuk {email}: {link}")
        return
    sender = os.getenv("MAIL_FROM", "Guru AI Workspace <onboarding@resend.dev>").strip()
    payload = json.dumps({
        "from": sender,
        "to": [email],
        "subject": "Reset Password — Guru AI Workspace",
        "text": (
            "Anda meminta reset password. Buka tautan berikut dalam "
            f"{config.reset_password_hours()} jam: {link}"
        ),
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10):
            pass
    except Exception as exc:
        print(f"[reset-password] Gagal kirim email ke {email}: {exc}. Tautan: {link}")


@router.post("/api/auth/forgot-password", dependencies=[Depends(_rate_limit("forgot-password", 5))])
def forgot_password(req: ForgotPasswordRequest, request: Request):
    email = req.email.strip().lower()
    user = db.get_user_by_email(email)
    response_body = {
        "status": "ok",
        "message": "Jika email terdaftar, tautan reset password akan dikirim.",
    }
    if not user:
        return response_body

    token = auth.generate_session_token()
    db.create_password_reset(user["id"], _hash_reset_token(token), config.reset_password_hours())
    link = f"{config.app_base_url()}/?reset_token={token}"
    _send_reset_email(user["email"], link)
    _log_activity(request, user["id"], "password_forgot", "Permintaan reset password")
    if config.env_bool("RESET_LINK_DEBUG", False):
        response_body["reset_token"] = token
        response_body["reset_link"] = link
    return response_body


@router.post("/api/auth/reset-password", dependencies=[Depends(_rate_limit("reset-password", 10))])
def reset_password(req: ResetPasswordRequest, request: Request):
    if len(req.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password baru minimal 6 karakter.")
    token = req.token.strip()
    if not token:
        raise HTTPException(status_code=400, detail="Token reset tidak valid.")
    user_id = db.consume_password_reset(_hash_reset_token(token))
    if not user_id:
        raise HTTPException(status_code=400, detail="Token reset tidak valid atau sudah kedaluwarsa.")
    db.update_user_password(user_id, auth.hash_password(req.new_password))
    db.delete_user_sessions(user_id)
    _log_activity(request, user_id, "password_reset", "Password berhasil direset")
    return {"status": "ok", "message": "Password berhasil diubah. Silakan masuk dengan password baru."}
