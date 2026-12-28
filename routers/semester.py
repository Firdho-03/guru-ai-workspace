"""Endpoint semester: kalender pendidikan, ATP/Prota/Promes, siswa, absensi, nilai, rapor, paket."""
import io

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from openpyxl import Workbook, load_workbook

import database as db
import semester as sem_logic
import semester_generation
from api_schemas import (
    AttendanceBulkRequest,
    CalendarRequest,
    GradeBulkRequest,
    RaporRequest,
    SemesterPaketRequest,
    SemesterPlanningRequest,
    StudentImportRequest,
    StudentRequest,
)
from deps import (
    _check_generate_quota,
    _log_activity,
    _parse_user_profile,
    _rate_limit,
    _require_complete_profile,
    get_current_user,
)
router = APIRouter()


# ================= KALENDER PENDIDIKAN =================

@router.get("/api/semester/calendar")
def get_calendar(tahun_pelajaran: str = "", semester: int = 1, user: dict = Depends(get_current_user)):
    if semester not in (1, 2):
        raise HTTPException(status_code=400, detail="Semester harus 1 atau 2.")
    profile = _parse_user_profile(user)
    tahun = tahun_pelajaran.strip() or profile.get("tahun_pelajaran", "2026/2027")
    cal = db.get_calendar(user["id"], tahun, semester)
    if not cal:
        return {"calendar": None, "tahun_pelajaran": tahun, "semester": semester, "weeks": [], "summary": None}
    holidays = sem_logic.parse_holidays(cal["holidays_json"])
    weeks = sem_logic.build_weeks(cal["start_date"], cal["end_date"], holidays)
    return {
        "calendar": {
            "tahun_pelajaran": cal["tahun_pelajaran"],
            "semester": cal["semester"],
            "start_date": cal["start_date"],
            "end_date": cal["end_date"],
            "holidays": holidays,
        },
        "weeks": weeks,
        "summary": {
            "jumlah_minggu": len(weeks),
            "minggu_efektif": sum(1 for w in weeks if w["efektif"]),
            "total_hari_efektif": sum(w["hari_efektif"] for w in weeks),
        },
    }


@router.post("/api/semester/calendar")
def save_calendar(req: CalendarRequest, request: Request, user: dict = Depends(get_current_user)):
    if req.semester not in (1, 2):
        raise HTTPException(status_code=400, detail="Semester harus 1 atau 2.")
    profile = _parse_user_profile(user)
    tahun = req.tahun_pelajaran.strip() or profile.get("tahun_pelajaran", "2026/2027")
    try:
        start = sem_logic.parse_date(req.start_date)
        end = sem_logic.parse_date(req.end_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Format tanggal harus YYYY-MM-DD.")
    if end < start:
        raise HTTPException(status_code=400, detail="Tanggal akhir semester harus setelah tanggal mulai.")
    if (end - start).days > 400:
        raise HTTPException(status_code=400, detail="Rentang semester maksimal 400 hari.")
    holidays = sem_logic.parse_holidays(req.holidays)
    db.save_calendar(user["id"], tahun, req.semester, start.isoformat(), end.isoformat(), holidays)
    weeks = sem_logic.build_weeks(start.isoformat(), end.isoformat(), holidays)
    _log_activity(request, user["id"], "calendar_save", f"{tahun} Semester {req.semester}")
    return {
        "status": "saved",
        "calendar": {
            "tahun_pelajaran": tahun,
            "semester": req.semester,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "holidays": holidays,
        },
        "weeks": weeks,
        "summary": {
            "jumlah_minggu": len(weeks),
            "minggu_efektif": sum(1 for w in weeks if w["efektif"]),
            "total_hari_efektif": sum(w["hari_efektif"] for w in weeks),
        },
    }


# ================= PERENCANAAN SEMESTER =================

@router.post("/api/semester/planning", dependencies=[Depends(_rate_limit("semester-planning", 20))])
def generate_planning(req: SemesterPlanningRequest, request: Request, user: dict = Depends(get_current_user)):
    if req.semester not in (1, 2):
        raise HTTPException(status_code=400, detail="Semester harus 1 atau 2.")
    profile = _parse_user_profile(user)
    try:
        result = semester_generation.run_planning_result(user["id"], profile, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun perencanaan semester: {exc}")
    _log_activity(request, user["id"], "generate_perencanaan", f"{result['mata_pelajaran']} Sem {req.semester}")
    return result


# ================= DATA SISWA =================

MAX_IMPORT_STUDENTS = 2000


def _parse_student_rows(text: str) -> list:
    rows = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        sep = "\t" if "\t" in line else (";" if ";" in line else ",")
        parts = [p.strip() for p in line.split(sep)]
        if not parts or not any(parts):
            continue
        lower = [p.lower() for p in parts]
        if lower[0] in ("nis", "no") and len(lower) > 1 and ("nama" in " ".join(lower) or "name" in " ".join(lower)):
            continue  # baris header
        if len(parts) == 1:
            rows.append({"nis": "", "nama": parts[0], "kelas": "", "jenis_kelamin": ""})
            continue
        nis = parts[0]
        nama = parts[1] if len(parts) > 1 else ""
        # Format "NIS,Nama,Kelas,JK" atau "Nama,Kelas,JK" (jika kolom pertama bukan angka).
        if not any(ch.isdigit() for ch in nis) and len(parts) >= 2:
            rows.append({"nis": "", "nama": parts[0], "kelas": parts[1], "jenis_kelamin": parts[2] if len(parts) > 2 else ""})
        else:
            rows.append({
                "nis": nis,
                "nama": nama,
                "kelas": parts[2] if len(parts) > 2 else "",
                "jenis_kelamin": parts[3] if len(parts) > 3 else "",
            })
    return [r for r in rows if r["nama"]]


@router.get("/api/students")
def get_students(kelas: str = "", user: dict = Depends(get_current_user)):
    return {"students": db.list_students(user["id"], kelas.strip())}


@router.post("/api/students")
def create_student(req: StudentRequest, user: dict = Depends(get_current_user)):
    if not req.nama.strip():
        raise HTTPException(status_code=400, detail="Nama siswa wajib diisi.")
    student = db.add_student(user["id"], req.nis, req.nama, req.kelas, req.jenis_kelamin)
    return {"student": student}


def _import_student_rows(user_id: int, rows: list) -> dict:
    existing = db.list_students(user_id)
    seen_nis = {s["nis"].strip() for s in existing if s["nis"].strip()}
    seen_name = {(s["nama"].strip().lower(), s["kelas"].strip().lower()) for s in existing}
    added, skipped = 0, 0
    for row in rows:
        nis = row["nis"].strip()
        key_name = (row["nama"].strip().lower(), row["kelas"].strip().lower())
        if (nis and nis in seen_nis) or (not nis and key_name in seen_name):
            skipped += 1
            continue
        db.add_student(user_id, nis, row["nama"], row["kelas"], row["jenis_kelamin"])
        if nis:
            seen_nis.add(nis)
        seen_name.add(key_name)
        added += 1
    return {"added": added, "skipped": skipped, "students": db.list_students(user_id)}


@router.post("/api/students/import")
def import_students(req: StudentImportRequest, user: dict = Depends(get_current_user)):
    rows = _parse_student_rows(req.text)[:MAX_IMPORT_STUDENTS]
    if not rows:
        raise HTTPException(status_code=400, detail="Data siswa kosong. Format: NIS,Nama,Kelas,JK per baris.")
    return _import_student_rows(user["id"], rows)


def _student_text_from_xlsx(raw: bytes) -> str:
    try:
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(status_code=400, detail="File Excel tidak dapat dibaca. Pastikan format .xlsx.")
    try:
        ws = wb.active
        lines = []
        for row in ws.iter_rows(values_only=True):
            cells = []
            for value in row:
                if value is None:
                    cells.append("")
                elif isinstance(value, float) and value.is_integer():
                    cells.append(str(int(value)))
                else:
                    cells.append(str(value).strip())
            if any(cells):
                lines.append("\t".join(cells))
        return "\n".join(lines)
    finally:
        wb.close()


@router.post("/api/students/import-file")
async def import_students_file(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    filename = (file.filename or "").lower()
    ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
    if ext not in ("xlsx", "csv", "txt"):
        raise HTTPException(status_code=400, detail="Format file harus .xlsx, .csv, atau .txt.")
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Ukuran file maksimal 2 MB.")
    if not raw:
        raise HTTPException(status_code=400, detail="File kosong.")
    if ext == "xlsx":
        text = _student_text_from_xlsx(raw)
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
    rows = _parse_student_rows(text)[:MAX_IMPORT_STUDENTS]
    if not rows:
        raise HTTPException(
            status_code=400,
            detail="Data siswa tidak ditemukan. Gunakan kolom: NIS, Nama, Kelas, JK.",
        )
    return _import_student_rows(user["id"], rows)


@router.get("/api/students/import-template")
def download_student_import_template(user: dict = Depends(get_current_user)):
    wb = Workbook()
    ws = wb.active
    ws.title = "Template Siswa"
    ws.append(["NIS", "Nama", "Kelas", "JK"])
    ws.append(["1001", "Ani Putri", "X IPA 1", "P"])
    ws.append(["1002", "Budi Santoso", "X IPA 1", "L"])
    for column in ws.columns:
        max_len = max(len(str(c.value or "")) for c in column)
        ws.column_dimensions[column[0].column_letter].width = min(40, max(12, max_len + 2))
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="template_import_siswa.xlsx"'},
    )


@router.delete("/api/students/{student_id}")
def remove_student(student_id: int, user: dict = Depends(get_current_user)):
    if not db.delete_student(user["id"], student_id):
        raise HTTPException(status_code=404, detail="Siswa tidak ditemukan.")
    return {"status": "deleted"}


# ================= ABSENSI =================

@router.get("/api/attendance")
def get_attendance(tanggal: str = "", user: dict = Depends(get_current_user)):
    tanggal = tanggal.strip()
    if tanggal:
        try:
            sem_logic.parse_date(tanggal)
        except ValueError:
            raise HTTPException(status_code=400, detail="Format tanggal harus YYYY-MM-DD.")
    records = db.list_attendance(user["id"], tanggal or None)
    return {"attendance": records}


@router.get("/api/attendance/summary")
def get_attendance_summary(user: dict = Depends(get_current_user)):
    summary = {a["student_id"]: a for a in db.attendance_summary(user["id"])}
    out = []
    for s in db.list_students(user["id"]):
        a = summary.get(s["id"], {})
        out.append(
            {
                "student_id": s["id"],
                "nis": s["nis"],
                "nama": s["nama"],
                "kelas": s["kelas"],
                "hadir": int(a.get("hadir", 0) or 0),
                "sakit": int(a.get("sakit", 0) or 0),
                "izin": int(a.get("izin", 0) or 0),
                "alfa": int(a.get("alfa", 0) or 0),
                "total": int(a.get("total", 0) or 0),
            }
        )
    return {"summary": out}


@router.post("/api/attendance/bulk")
def save_attendance_bulk(req: AttendanceBulkRequest, request: Request, user: dict = Depends(get_current_user)):
    try:
        tanggal = sem_logic.parse_date(req.tanggal).isoformat()
    except ValueError:
        raise HTTPException(status_code=400, detail="Format tanggal harus YYYY-MM-DD.")
    students = {s["id"] for s in db.list_students(user["id"])}
    saved = 0
    for rec in req.records:
        if rec.student_id not in students:
            raise HTTPException(status_code=404, detail=f"Siswa #{rec.student_id} tidak ditemukan.")
        status = rec.status.strip().lower()
        if status not in sem_logic.STATUS_ABSENSI:
            raise HTTPException(status_code=400, detail="Status absensi harus hadir, sakit, izin, atau alfa.")
        db.upsert_attendance(user["id"], rec.student_id, tanggal, status, rec.keterangan)
        saved += 1
    _log_activity(request, user["id"], "attendance_save", f"{tanggal} ({saved} siswa)")
    return {"status": "saved", "tanggal": tanggal, "saved": saved}


# ================= NILAI & ANALISIS =================

@router.get("/api/grades")
def get_grades(mata_pelajaran: str = "", user: dict = Depends(get_current_user)):
    return {"grades": db.list_grades(user["id"], mata_pelajaran.strip())}


@router.post("/api/grades/bulk")
def save_grades_bulk(req: GradeBulkRequest, request: Request, user: dict = Depends(get_current_user)):
    mapel = req.mata_pelajaran.strip()
    if not mapel:
        raise HTTPException(status_code=400, detail="Mata pelajaran wajib diisi.")
    jenis = req.jenis.strip() or "Sumatif"
    kktp = max(0.0, min(100.0, float(req.kktp)))
    students = {s["id"] for s in db.list_students(user["id"])}
    saved = 0
    for rec in req.records:
        if rec.student_id not in students:
            raise HTTPException(status_code=404, detail=f"Siswa #{rec.student_id} tidak ditemukan.")
        if rec.nilai < 0 or rec.nilai > 100:
            raise HTTPException(status_code=400, detail="Nilai harus di antara 0 dan 100.")
        db.upsert_grade(user["id"], rec.student_id, mapel, jenis, rec.nilai, kktp)
        saved += 1
    _log_activity(request, user["id"], "grades_save", f"{mapel} - {jenis} ({saved} siswa)")
    return {"status": "saved", "saved": saved}


@router.delete("/api/grades/{grade_id}")
def remove_grade(grade_id: int, user: dict = Depends(get_current_user)):
    if not db.delete_grade(user["id"], grade_id):
        raise HTTPException(status_code=404, detail="Nilai tidak ditemukan.")
    return {"status": "deleted"}


@router.get("/api/grades/analysis")
def get_grades_analysis(mata_pelajaran: str = "", kktp: float = 75, kelas: str = "", user: dict = Depends(get_current_user)):
    students = db.list_students(user["id"], kelas.strip())
    ids = {s["id"] for s in students}
    grades = [g for g in db.list_grades(user["id"], mata_pelajaran.strip()) if g["student_id"] in ids]
    return sem_logic.analyze_grades(students, grades, kktp)


# ================= RAPOR =================

@router.post("/api/rapor/generate", dependencies=[Depends(_rate_limit("generate-rapor", 10))])
def generate_rapor(req: RaporRequest, request: Request, user: dict = Depends(get_current_user)):
    if req.semester not in (1, 2):
        raise HTTPException(status_code=400, detail="Semester harus 1 atau 2.")
    profile = _parse_user_profile(user)
    try:
        result = semester_generation.run_rapor_result(user["id"], profile, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun rapor: {exc}")
    _log_activity(request, user["id"], "generate_rapor", f"Rapor {req.kelas} Sem {req.semester} ({result['jumlah_siswa']} siswa)")
    return result


# ================= PAKET SATU SEMESTER =================

@router.post("/api/semester/paket", dependencies=[Depends(_rate_limit("generate-paket", 5))])
def generate_semester_paket(req: SemesterPaketRequest, request: Request, user: dict = Depends(get_current_user)):
    profile = _require_complete_profile(user)
    _check_generate_quota(user["id"])
    if req.semester not in (1, 2):
        raise HTTPException(status_code=400, detail="Semester harus 1 atau 2.")
    if not req.module_id:
        raise HTTPException(status_code=400, detail="Pilih modul referensi terlebih dahulu.")
    if req.jumlah_pg <= 0 and req.jumlah_uraian <= 0:
        raise HTTPException(status_code=400, detail="Minimal harus ada 1 soal Pilihan Ganda atau Uraian.")
    module = db.get_module(user["id"], req.module_id)
    if not module:
        raise HTTPException(status_code=404, detail="Modul tidak ditemukan di pustaka Anda.")
    try:
        result = semester_generation.run_semester_paket_result(user["id"], profile, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun Paket Satu Semester: {exc}")
    _log_activity(request, user["id"], "generate_paket_semester", f"{result['mata_pelajaran']} Sem {req.semester}")
    return result
