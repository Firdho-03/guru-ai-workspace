"""Skema permintaan (request) untuk endpoint API."""
from typing import List, Optional

from pydantic import BaseModel


class RegisterRequest(BaseModel):
    full_name: str
    email: str
    password: str
    invite_code: str = ""


class LoginRequest(BaseModel):
    email: str
    password: str


class GenerateRPPRequest(BaseModel):
    module_id: int
    mata_pelajaran: str = ""
    topik_materi: str = ""
    fase_kelas: str = "Fase E / Kelas X"
    alokasi_waktu: str = "2 JP (2 x 45 Menit)"
    model_pembelajaran: str = "Problem Based Learning (PBL)"
    target_peserta_didik: str = "Peserta didik reguler / tipikal"
    kota_tanggal: str = ""
    nama_dokumen: str = ""


class GenerateSoalRequest(BaseModel):
    module_id: int
    jenis_asesmen: str = "Asesmen Sumatif Lingkup Materi"
    mata_pelajaran: str = ""
    topik_materi: str = ""
    fase_kelas: str = "Fase E / Kelas X"
    alokasi_waktu: str = "60 Menit"
    jumlah_pg: int = 10
    jumlah_opsi: int = 4
    jumlah_uraian: int = 5
    tingkat_kesulitan: str = "Proporsional (Mudah 30%, Sedang 50%, HOTS/Sukar 20%)"
    referensi_soal_lama: str = ""
    kota_tanggal: str = ""
    nama_dokumen: str = ""


class GeneratePPTRequest(BaseModel):
    module_id: int
    mata_pelajaran: str = ""
    topik_materi: str = ""
    fase_kelas: str = "Fase E / Kelas X"
    jumlah_slide: int = 8
    tema_warna: str = "navy"
    gaya_penyampaian: str = "Interaktif & Komunikatif (cocok untuk diskusi kelas)"
    nama_dokumen: str = ""


class GeneratePaketRequest(BaseModel):
    module_id: int
    mata_pelajaran: str = ""
    topik_materi: str = ""
    fase_kelas: str = "Fase E / Kelas X"
    nama_paket: str = ""
    alokasi_waktu_rpp: str = "2 JP (2 x 45 Menit)"
    model_pembelajaran: str = "Problem Based Learning (PBL)"
    jumlah_pg: int = 10
    jumlah_opsi: int = 4
    jumlah_uraian: int = 5
    jumlah_slide: int = 8
    tema_warna: str = "navy"


class RegenerateSectionRequest(BaseModel):
    bagian: str


class ImportUrlRequest(BaseModel):
    url: str
    start_page: int = 1
    end_page: str = ""


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


class ImportQuestionsRequest(BaseModel):
    text: str = ""


class CalendarRequest(BaseModel):
    tahun_pelajaran: str = ""
    semester: int = 1
    start_date: str
    end_date: str
    holidays: List[dict] = []


class SemesterPlanningRequest(BaseModel):
    module_id: Optional[int] = None
    mata_pelajaran: str = ""
    fase_kelas: str = "Fase E / Kelas X"
    cp: str = ""
    topik: str = ""
    semester: int = 1
    tahun_pelajaran: str = ""
    jp_per_topik: int = 4
    max_topik: int = 8
    nama_dokumen: str = ""


class RaporRequest(BaseModel):
    kelas: str = ""
    mata_pelajaran: str = ""
    semester: int = 1
    tahun_pelajaran: str = ""
    kktp: float = 75
    catatan: str = ""
    wali_kelas: str = ""
    nama_dokumen: str = ""


class SemesterPaketRequest(SemesterPlanningRequest):
    alokasi_waktu_rpp: str = "2 JP (2 x 45 Menit)"
    model_pembelajaran: str = "Problem Based Learning (PBL)"
    jumlah_pg: int = 10
    jumlah_opsi: int = 4
    jumlah_uraian: int = 5
    jumlah_slide: int = 8
    tema_warna: str = "navy"
    nama_paket: str = ""


class StudentRequest(BaseModel):
    nis: str = ""
    nama: str
    kelas: str = ""
    jenis_kelamin: str = ""


class StudentImportRequest(BaseModel):
    text: str = ""


class AttendanceRecord(BaseModel):
    student_id: int
    status: str = "hadir"
    keterangan: str = ""


class AttendanceBulkRequest(BaseModel):
    tanggal: str
    records: List[AttendanceRecord]


class GradeRecord(BaseModel):
    student_id: int
    nilai: float


class GradeBulkRequest(BaseModel):
    mata_pelajaran: str
    jenis: str = "Sumatif"
    kktp: float = 75
    records: List[GradeRecord]
