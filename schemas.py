from typing import List
from pydantic import BaseModel, Field


class IdentitasModul(BaseModel):
    nama_penyusun: str
    satuan_pendidikan: str
    tahun_pelajaran: str
    mata_pelajaran: str
    fase_kelas: str
    topik_materi: str = Field(description="Judul topik spesifik sesuai isi modul, bukan teks placeholder")
    alokasi_waktu: str
    model_pembelajaran: str
    target_peserta_didik: str
    kompetensi_awal: str = Field(description="Pengetahuan/keterampilan prasyarat sebelum mempelajari materi")
    profil_pelajar_pancasila: List[str] = Field(description="3-4 dimensi Profil Pelajar Pancasila beserta konteks singkatnya")
    sarana_prasarana: List[str] = Field(description="Alat, bahan, media, dan sumber belajar")


class KomponenInti(BaseModel):
    capaian_pembelajaran: str
    tujuan_pembelajaran: List[str] = Field(description="3-4 tujuan pembelajaran terukur menggunakan kata kerja operasional")
    pemahaman_bermakna: str
    pertanyaan_pemantik: List[str] = Field(description="3 pertanyaan pemantik kontekstual yang memicu diskusi")


class SintaksInti(BaseModel):
    tahap: str = Field(description="Nama tahapan sesuai sintaks model pembelajaran")
    durasi_menit: int
    aktivitas_guru: str = Field(description="Langkah konkret guru merujuk isi modul")
    aktivitas_siswa: str = Field(description="Langkah konkret siswa merujuk isi modul")


class TahapSingkat(BaseModel):
    durasi_menit: int
    langkah: List[str]


class TahapInti(BaseModel):
    durasi_menit: int
    sintaks: List[SintaksInti] = Field(description="Minimal 4 tahapan sintaks yang operasional")


class KegiatanPembelajaran(BaseModel):
    pendahuluan: TahapSingkat
    inti: TahapInti
    penutup: TahapSingkat


class RubrikKriteria(BaseModel):
    aspek: str = Field(description="Aspek atau indikator yang dinilai")
    sangat_baik: str = Field(description="Deskripsi skor 4 / Mahir")
    baik: str = Field(description="Deskripsi skor 3 / Cakap")
    cukup: str = Field(description="Deskripsi skor 2 / Layak")
    perlu_bimbingan: str = Field(description="Deskripsi skor 1 / Baru Berkembang")


class Asesmen(BaseModel):
    diagnostik: str
    formatif: str
    sumatif: str
    rubrik_penilaian: List[RubrikKriteria] = Field(description="Minimal 3 aspek rubrik penilaian KKTP")


class PengayaanRemedial(BaseModel):
    pengayaan: str
    remedial: str


class Refleksi(BaseModel):
    refleksi_guru: List[str] = Field(description="2-3 pertanyaan refleksi untuk guru")
    refleksi_siswa: List[str] = Field(description="2-3 pertanyaan refleksi untuk siswa")


class GlosariumItem(BaseModel):
    istilah: str
    definisi: str


class Lampiran(BaseModel):
    ringkasan_materi: str = Field(description="Ringkasan materi mendalam (2-3 paragraf) yang 100% merujuk isi modul")
    tugas_lkpd: List[str] = Field(description="4-5 instruksi kerja atau soal praktik LKPD berdasarkan modul")
    glosarium: List[GlosariumItem] = Field(description="4-6 istilah penting dari modul beserta definisinya")


class Penandatangan(BaseModel):
    kota_tanggal: str
    nama_kepala_sekolah: str
    nip_kepala_sekolah: str
    nip_penyusun: str


class ModulAjarRPP(BaseModel):
    identitas: IdentitasModul
    komponen_inti: KomponenInti
    kegiatan_pembelajaran: KegiatanPembelajaran
    asesmen: Asesmen
    pengayaan_remedial: PengayaanRemedial
    refleksi: Refleksi
    lampiran: Lampiran
    penandatangan: Penandatangan
