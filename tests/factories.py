from ppt_schemas import DeckPresentasi
from schemas import ModulAjarRPP
from soal_schemas import PaketBankSoal


def rpp_payload() -> dict:
    return {
        "identitas": {
            "nama_penyusun": "Siti Rahma, S.Pd.",
            "satuan_pendidikan": "SMA Negeri 1 Uji",
            "tahun_pelajaran": "2026/2027",
            "mata_pelajaran": "Matematika",
            "fase_kelas": "Fase E / Kelas X",
            "topik_materi": "Persamaan Linear",
            "alokasi_waktu": "2 JP (2 x 45 Menit)",
            "model_pembelajaran": "Problem Based Learning (PBL)",
            "target_peserta_didik": "Peserta didik reguler / tipikal",
            "kompetensi_awal": "Menguasai operasi aljabar dasar.",
            "profil_pelajar_pancasila": ["Bernalar kritis", "Kreatif"],
            "sarana_prasarana": ["Papan tulis", "LKPD"],
        },
        "komponen_inti": {
            "capaian_pembelajaran": "Peserta didik dapat menyelesaikan persamaan linear.",
            "tujuan_pembelajaran": ["Menentukan solusi persamaan linear."],
            "pemahaman_bermakna": "Konsep keseimbangan.",
            "pertanyaan_pemantik": ["Apa itu variabel?"],
        },
        "kegiatan_pembelajaran": {
            "pendahuluan": {"durasi_menit": 15, "langkah": ["Apersepsi", "Motivasi"]},
            "inti": {
                "durasi_menit": 60,
                "sintaks": [
                    {
                        "tahap": "Orientasi",
                        "durasi_menit": 15,
                        "aktivitas_guru": "Menyajikan masalah.",
                        "aktivitas_siswa": "Mengamati masalah.",
                    },
                    {
                        "tahap": "Diskusi",
                        "durasi_menit": 20,
                        "aktivitas_guru": "Membimbing diskusi.",
                        "aktivitas_siswa": "Berdiskusi kelompok.",
                    },
                    {
                        "tahap": "Presentasi",
                        "durasi_menit": 15,
                        "aktivitas_guru": "Memandu presentasi.",
                        "aktivitas_siswa": "Mempresentasikan hasil.",
                    },
                    {
                        "tahap": "Evaluasi",
                        "durasi_menit": 10,
                        "aktivitas_guru": "Memberi umpan balik.",
                        "aktivitas_siswa": "Menyimpulkan.",
                    },
                ],
            },
            "penutup": {"durasi_menit": 15, "langkah": ["Refleksi", "Penugasan"]},
        },
        "asesmen": {
            "diagnostik": "Tes awal.",
            "formatif": "Observasi diskusi.",
            "sumatif": "Kuis tertulis.",
            "rubrik_penilaian": [
                {
                    "aspek": "Pemahaman konsep",
                    "sangat_baik": "4",
                    "baik": "3",
                    "cukup": "2",
                    "perlu_bimbingan": "1",
                }
            ],
        },
        "pengayaan_remedial": {"pengayaan": "Soal tantangan.", "remedial": "Bimbingan tambahan."},
        "refleksi": {
            "refleksi_guru": ["Apa yang berjalan baik?"],
            "refleksi_siswa": ["Apa yang dipelajari?"],
        },
        "lampiran": {
            "ringkasan_materi": "Persamaan linear adalah kalimat terbuka dengan satu variabel.",
            "tugas_lkpd": ["Kerjakan latihan 1."],
            "glosarium": [{"istilah": "Variabel", "definisi": "Simbol yang mewakili nilai belum diketahui."}],
        },
        "penandatangan": {
            "kota_tanggal": "Bekasi, 26 Desember 2026",
            "nama_kepala_sekolah": "Drs. Kepala Sekolah",
            "nip_kepala_sekolah": "19700101",
            "nip_penyusun": "19800101",
        },
    }


def rpp_model() -> ModulAjarRPP:
    return ModulAjarRPP.model_validate(rpp_payload())


def soal_payload() -> dict:
    return {
        "identitas": {
            "nama_penyusun": "Siti Rahma, S.Pd.",
            "satuan_pendidikan": "SMA Negeri 1 Uji",
            "tahun_pelajaran": "2026/2027",
            "mata_pelajaran": "Matematika",
            "fase_kelas": "Fase E / Kelas X",
            "topik_materi": "Persamaan Linear",
            "jenis_asesmen": "Asesmen Sumatif Lingkup Materi",
            "alokasi_waktu": "60 Menit",
        },
        "petunjuk_umum": ["Tulis nama dan kelas.", "Bacalah soal dengan teliti."],
        "pilihan_ganda": [
            {
                "nomor": 1,
                "indikator": "Peserta didik dapat menyelesaikan persamaan linear.",
                "level_kognitif": "C2",
                "tingkat_kesulitan": "Sedang",
                "pertanyaan": "Nilai x dari 2x + 4 = 10 adalah ...",
                "opsi_a": "2",
                "opsi_b": "3",
                "opsi_c": "4",
                "opsi_d": "5",
                "opsi_e": "",
                "kunci_jawaban": "B",
                "pembahasan": "2x = 6 sehingga x = 3.",
                "skor": 1,
            }
        ],
        "uraian": [
            {
                "nomor": 1,
                "indikator": "Peserta didik dapat menjelaskan langkah penyelesaian.",
                "level_kognitif": "C4",
                "tingkat_kesulitan": "Sukar",
                "pertanyaan": "Jelaskan langkah menyelesaikan 3x - 6 = 9.",
                "kunci_jawaban": "Tambahkan 6 lalu bagi 3, x = 5.",
                "pedoman_penskoran": "Skor 5: lengkap; Skor 3: sebagian.",
                "skor_maksimal": 5,
            }
        ],
        "penandatangan": {
            "kota_tanggal": "Bekasi, 26 Desember 2026",
            "nama_kepala_sekolah": "Drs. Kepala Sekolah",
            "nip_kepala_sekolah": "19700101",
            "nip_penyusun": "19800101",
        },
    }


def soal_model() -> PaketBankSoal:
    return PaketBankSoal.model_validate(soal_payload())


def deck_payload() -> dict:
    return {
        "judul_presentasi": "Persamaan Linear di Sekitar Kita",
        "subjudul": "Belajar menyelesaikan persamaan linear",
        "mata_pelajaran": "Matematika",
        "fase_kelas": "Fase E / Kelas X",
        "satuan_pendidikan": "SMA Negeri 1 Uji",
        "nama_penyusun": "Siti Rahma, S.Pd.",
        "tahun_pelajaran": "2026/2027",
        "tema_warna": "navy",
        "slides": [
            {
                "nomor": 1,
                "tipe": "tujuan",
                "judul": "Tujuan Pembelajaran",
                "poin": ["Menentukan solusi persamaan linear.", "Menjelaskan langkah penyelesaian."],
                "kotak_sorotan": "Apa itu variabel?",
                "catatan_guru": "Mulai dengan pertanyaan pemantik.",
            },
            {
                "nomor": 2,
                "tipe": "ringkasan",
                "judul": "Ringkasan",
                "poin": ["Persamaan linear memiliki satu variabel berpangkat satu."],
                "kotak_sorotan": "2x + 4 = 10, maka x = 3.",
                "catatan_guru": "Tutup dengan refleksi singkat.",
            },
        ],
    }


def deck_model() -> DeckPresentasi:
    return DeckPresentasi.model_validate(deck_payload())
