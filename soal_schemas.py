from typing import List
from pydantic import BaseModel, Field
from schemas import Penandatangan


class IdentitasSoal(BaseModel):
    nama_penyusun: str
    satuan_pendidikan: str
    tahun_pelajaran: str
    mata_pelajaran: str
    fase_kelas: str
    topik_materi: str = Field(description="Judul topik spesifik dari modul")
    jenis_asesmen: str = Field(description="Mis. Asesmen Sumatif Lingkup Materi / Formatif / PTS")
    alokasi_waktu: str


class SoalPilihanGanda(BaseModel):
    nomor: int
    indikator: str = Field(description="Indikator pencapaian yang diuji oleh soal ini")
    level_kognitif: str = Field(description="C1, C2, C3, C4, C5, atau C6")
    tingkat_kesulitan: str = Field(description="Mudah, Sedang, atau Sukar")
    pertanyaan: str
    opsi_a: str
    opsi_b: str
    opsi_c: str
    opsi_d: str
    opsi_e: str = ""
    kunci_jawaban: str = Field(description="Huruf tunggal: A, B, C, D, atau E")
    pembahasan: str
    skor: int = 1


class SoalUraian(BaseModel):
    nomor: int
    indikator: str
    level_kognitif: str = Field(description="C2, C3, C4, C5, atau C6")
    tingkat_kesulitan: str = Field(description="Mudah, Sedang, atau Sukar")
    pertanyaan: str
    kunci_jawaban: str
    pedoman_penskoran: str = Field(description="Rincian pembagian poin untuk jawaban lengkap/sebagian")
    skor_maksimal: int = 5


class PaketBankSoal(BaseModel):
    identitas: IdentitasSoal
    petunjuk_umum: List[str]
    pilihan_ganda: List[SoalPilihanGanda] = []
    uraian: List[SoalUraian] = []
    penandatangan: Penandatangan
