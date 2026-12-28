"""Entry point aplikasi FastAPI Guru AI Workspace."""
import os

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import config  # noqa: E402
import database as db  # noqa: E402
from buat_template import create_starter_template  # noqa: E402
from config import APP_VERSION, LOGO_BASE_DIR, MAX_JSON_BYTES, OUTPUT_BASE_DIR, TEMPLATE_PATH  # noqa: E402
from routers import (  # noqa: E402
    auth as auth_router,
    documents as documents_router,
    editors as editors_router,
    generate as generate_router,
    jobs as jobs_router,
    modules as modules_router,
    profile as profile_router,
    semester as semester_router,
    soal_import as soal_import_router,
    system as system_router,
)

COOKIE_SECURE = config.env_bool("COOKIE_SECURE", True)

# Catatan: 'unsafe-inline' pada script-src masih diperlukan karena UI memakai handler onclick inline.
CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)

ENABLE_API_DOCS = config.env_bool("ENABLE_API_DOCS", False)

app = FastAPI(
    title="Guru AI Workspace",
    version=APP_VERSION,
    docs_url="/docs" if ENABLE_API_DOCS else None,
    redoc_url="/redoc" if ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_API_DOCS else None,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Content-Security-Policy", CSP_POLICY)
    if COOKIE_SECURE:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.middleware("http")
async def limit_json_body(request: Request, call_next):
    """Tolak body JSON yang terlalu besar sebelum diproses."""
    if request.method in ("POST", "PUT", "PATCH"):
        content_type = request.headers.get("content-type", "")
        length = request.headers.get("content-length", "")
        if content_type.startswith("application/json") and length.isdigit():
            if int(length) > MAX_JSON_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Ukuran data JSON melebihi batas maksimal 1 MB."},
                )
    return await call_next(request)


os.makedirs("static", exist_ok=True)
os.makedirs(OUTPUT_BASE_DIR, exist_ok=True)
os.makedirs(LOGO_BASE_DIR, exist_ok=True)
db.init_db()
if not os.path.exists(TEMPLATE_PATH):
    create_starter_template(TEMPLATE_PATH)

app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(auth_router.router)
app.include_router(system_router.router)
app.include_router(profile_router.router)
app.include_router(modules_router.router)
app.include_router(generate_router.router)
app.include_router(jobs_router.router)
app.include_router(editors_router.router)
app.include_router(semester_router.router)
app.include_router(soal_import_router.router)
app.include_router(documents_router.router)


# ================= FRONTEND & PWA =================

@app.get("/")
def serve_home():
    return FileResponse("static/index.html")


@app.get("/manifest.json")
def serve_manifest():
    return FileResponse("static/manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def serve_sw():
    return FileResponse("static/sw.js", media_type="application/javascript")
