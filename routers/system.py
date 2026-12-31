"""Endpoint sistem: ringkasan dashboard dan uji koneksi provider."""
import os
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends

import config
import database as db
from deps import (
    _decorate_doc,
    _get_provider_summary,
    _ping_one_provider,
    _rate_limit,
    get_current_user,
)

router = APIRouter()


@router.get("/api/dashboard/summary")
def get_dashboard_summary(user: dict = Depends(get_current_user)):
    stats = db.get_user_stats(user["id"])
    recent = [_decorate_doc(d) for d in db.list_documents(user["id"], limit=5)]
    providers = _get_provider_summary()
    usage = db.get_usage_summary(user["id"])
    return {
        "stats": stats,
        "recent_documents": recent,
        "providers": providers,
        "active_providers_count": sum(1 for p in providers if p["configured"]),
        "usage": {**usage, "daily_limit": config.max_generate_per_day()},
    }


@router.get("/api/usage")
def get_usage(user: dict = Depends(get_current_user)):
    return {**db.get_usage_summary(user["id"]), "daily_limit": config.max_generate_per_day()}


@router.get("/api/audit-logs")
def get_audit_logs(limit: int = 50, user: dict = Depends(get_current_user)):
    return {"logs": db.list_audit_logs(user["id"], limit=limit)}


@router.post("/api/system/providers/ping", dependencies=[Depends(_rate_limit("ping", 10))])
def ping_providers_endpoint(user: dict = Depends(get_current_user)):
    if config.demo_mode():
        return {"results": [_ping_one_provider("Demo Lokal", "demo")]}
    targets = [
        ("Groq", os.getenv("GROQ_API_KEY", "").strip()),
        ("OpenRouter", os.getenv("OPENROUTER_API_KEY", "").strip()),
        ("DeepSeek", os.getenv("DEEPSEEK_API_KEY", "").strip()),
        ("Gemini", os.getenv("GEMINI_API_KEY", "").strip()),
    ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda item: _ping_one_provider(item[0], item[1]), targets))
    return {"results": results}
