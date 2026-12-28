from typing import List
from pydantic import BaseModel, Field


class SlideItem(BaseModel):
    nomor: int
    tipe: str = Field(
        description="Jenis slide: tujuan, pemantik, materi, contoh, aktivitas, atau ringkasan"
    )
    judul: str = Field(description="Judul slide singkat dan jelas (maks 8-10 kata)")
    poin: List[str] = Field(
        description="3-5 poin ringkas yang mudah dibaca di layar proyektor (bukan paragraf panjang)"
    )
    kotak_sorotan: str = Field(
        default="",
        description="1 kalimat inti, definisi penting, rumus, atau contoh konkret dari modul (opsional)",
    )
    catatan_guru: str = Field(
        default="",
        description="Speaker notes singkat untuk panduan guru menjelaskan slide ini di kelas",
    )


class DeckPresentasi(BaseModel):
    judul_presentasi: str = Field(description="Judul utama presentasi yang menarik dan spesifik sesuai modul")
    subjudul: str = Field(description="Subjudul singkat konteks materi")
    mata_pelajaran: str
    fase_kelas: str
    satuan_pendidikan: str
    nama_penyusun: str
    tahun_pelajaran: str
    tema_warna: str = "navy"
    slides: List[SlideItem]
