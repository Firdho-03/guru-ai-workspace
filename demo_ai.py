"""Penyusun konten contoh untuk DEMO_MODE.

Mode ini dipakai untuk menguji seluruh alur aplikasi secara lokal tanpa API key AI.
Isi yang dihasilkan deterministik, diambil dari teks modul referensi, dan tetap
melewati skema Pydantic yang sama dengan hasil AI sungguhan.
"""
import re

from ppt_schemas import DeckPresentasi
from schemas import ModulAjarRPP
from soal_schemas import PaketBankSoal

_STOP_PREFIXES = ("#", "daftar isi", "kata pengantar", "prakata")


def _clean_lines(module_text: str) -> list:
    """Ambil baris teks modul yang bermakna untuk dijadikan bahan konten contoh."""
    lines = []
    for raw in (module_text or "").splitlines():
        line = re.sub(r"\s+", " ", raw).strip(" -•*\t")
        if len(line) < 25:
            continue
        if line.lower().startswith(_STOP_PREFIXES):
            continue
        lines.append(line)
    return lines


def _sentences(module_text: str, limit: int = 12) -> list:
    lines = _clean_lines(module_text)
    if not lines:
        return ["Materi pembelajaran sesuai modul referensi."]
    return lines[:limit]


def _detect_topic(module_text: str, fallback: str = "Materi Pokok") -> str:
    lines = _clean_lines(module_text)
    if not lines:
        return fallback
    first = re.split(r"[.:]", lines[0])[0].strip()
    if 3 <= len(first) <= 70:
        return first
    return lines[0][:70]


def _identitas(user_config: dict, module_text: str, topik_key: str = "topik_materi") -> dict:
    mapel = (user_config.get("mata_pelajaran") or "").strip() or "Mata Pelajaran"
    topik = (user_config.get(topik_key) or "").strip() or _detect_topic(module_text)
    return {
        "nama_penyusun": user_config.get("nama_penyusun") or "-",
        "satuan_pendidikan": user_config.get("satuan_pendidikan") or "-",
        "tahun_pelajaran": user_config.get("tahun_pelajaran") or "2026/2027",
        "mata_pelajaran": mapel,
        "fase_kelas": user_config.get("fase_kelas") or "Fase E / Kelas X",
        "topik_materi": topik,
        "alokasi_waktu": user_config.get("alokasi_waktu") or "2 JP (2 x 45 Menit)",
    }


def _ttd(user_config: dict) -> dict:
    return {
        "kota_tanggal": user_config.get("kota_tanggal") or "Bekasi, Desember 2026",
        "nama_kepala_sekolah": user_config.get("nama_kepala_sekolah") or "........................................",
        "nip_kepala_sekolah": user_config.get("nip_kepala_sekolah") or "-",
        "nip_penyusun": user_config.get("nip_penyusun") or "-",
    }


def _build_rpp_payload(module_text: str, user_config: dict) -> dict:
    identitas = _identitas(user_config, module_text)
    mapel = identitas["mata_pelajaran"]
    topik = identitas["topik_materi"]
    model = user_config.get("model_pembelajaran") or "Problem Based Learning (PBL)"
    sumber = _sentences(module_text, 8)
    s1 = sumber[0]
    s2 = sumber[1 % len(sumber)]
    s3 = sumber[2 % len(sumber)]
    return {
        "identitas": {
            **identitas,
            "model_pembelajaran": model,
            "target_peserta_didik": user_config.get("target_peserta_didik") or "Peserta didik reguler / tipikal",
            "kompetensi_awal": f"Peserta didik mengenal konsep dasar {mapel} yang menjadi prasyarat {topik}.",
            "profil_pelajar_pancasila": [
                "Bernalar kritis: menganalisis informasi pada modul",
                "Kreatif: mengajukan gagasan penyelesaian masalah",
                "Gotong royong: berdiskusi dan bekerja dalam kelompok",
                "Komunikatif: menyampaikan hasil belajar dengan jelas",
            ],
            "sarana_prasarana": ["Papan tulis dan spidol", "LKPD", "Modul referensi", "Proyektor (bila tersedia)"],
        },
        "komponen_inti": {
            "capaian_pembelajaran": f"Peserta didik mampu memahami dan menerapkan konsep {topik} pada mata pelajaran {mapel}.",
            "tujuan_pembelajaran": [
                f"Menjelaskan konsep utama {topik} dengan bahasa sendiri.",
                f"Menganalisis contoh penerapan {topik} dalam kehidupan sehari-hari.",
                f"Menyelesaikan masalah sederhana yang berkaitan dengan {topik}.",
            ],
            "pemahaman_bermakna": f"Pemahaman {topik} membantu peserta didik menjelaskan dan menyelesaikan masalah nyata secara sistematis.",
            "pertanyaan_pemantik": [
                f"Di mana kalian menemukan {topik} dalam kehidupan sehari-hari?",
                f"Mengapa {topik} penting untuk dipelajari?",
                f"Apa yang terjadi jika konsep {topik} tidak dipahami dengan benar?",
            ],
        },
        "kegiatan_pembelajaran": {
            "pendahuluan": {
                "durasi_menit": 15,
                "langkah": [
                    "Guru membuka pelajaran dengan salam dan mengecek kehadiran.",
                    f"Guru mengajukan pertanyaan pemantik tentang {topik}.",
                    "Guru menyampaikan tujuan pembelajaran.",
                ],
            },
            "inti": {
                "durasi_menit": 60,
                "sintaks": [
                    {
                        "tahap": "Orientasi pada masalah",
                        "durasi_menit": 15,
                        "aktivitas_guru": f"Menyajikan masalah kontekstual tentang {topik} ({s1[:80]}).",
                        "aktivitas_siswa": "Mengamati masalah dan mencatat informasi penting.",
                    },
                    {
                        "tahap": "Mengorganisasi peserta didik",
                        "durasi_menit": 15,
                        "aktivitas_guru": "Membagi kelompok dan membagikan LKPD.",
                        "aktivitas_siswa": "Membentuk kelompok dan membaca petunjuk LKPD.",
                    },
                    {
                        "tahap": "Membimbing penyelidikan",
                        "durasi_menit": 15,
                        "aktivitas_guru": f"Membimbing diskusi kelompok berdasarkan modul ({s2[:80]}).",
                        "aktivitas_siswa": "Berdiskusi dan mengerjakan LKPD.",
                    },
                    {
                        "tahap": "Mengembangkan dan menyajikan hasil",
                        "durasi_menit": 10,
                        "aktivitas_guru": "Meminta perwakilan kelompok mempresentasikan hasil.",
                        "aktivitas_siswa": "Mempresentasikan hasil diskusi.",
                    },
                    {
                        "tahap": "Menganalisis dan mengevaluasi",
                        "durasi_menit": 5,
                        "aktivitas_guru": "Memberi umpan balik dan penegasan konsep.",
                        "aktivitas_siswa": "Menyimpulkan hasil belajar.",
                    },
                ],
            },
            "penutup": {
                "durasi_menit": 15,
                "langkah": [
                    "Guru dan peserta didik menyimpulkan pembelajaran.",
                    "Guru memberi refleksi singkat.",
                    "Guru menyampaikan tugas rumah.",
                ],
            },
        },
        "asesmen": {
            "diagnostik": "Guru bertanya jawab untuk mengecek pengetahuan awal peserta didik.",
            "formatif": "Observasi diskusi kelompok dan penilaian LKPD.",
            "sumatif": "Kuis tertulis pada akhir pembelajaran.",
            "rubrik_penilaian": [
                {
                    "aspek": "Pemahaman konsep",
                    "sangat_baik": "Menjelaskan konsep dengan tepat dan lengkap.",
                    "baik": "Menjelaskan konsep dengan tepat.",
                    "cukup": "Menjelaskan konsep sebagian.",
                    "perlu_bimbingan": "Belum dapat menjelaskan konsep.",
                },
                {
                    "aspek": "Penyelesaian masalah",
                    "sangat_baik": "Menyelesaikan masalah dengan langkah lengkap dan benar.",
                    "baik": "Menyelesaikan masalah dengan benar.",
                    "cukup": "Menyelesaikan masalah dengan bantuan.",
                    "perlu_bimbingan": "Belum mampu menyelesaikan masalah.",
                },
                {
                    "aspek": "Komunikasi hasil",
                    "sangat_baik": "Menyampaikan hasil dengan jelas dan runtut.",
                    "baik": "Menyampaikan hasil dengan jelas.",
                    "cukup": "Menyampaikan hasil sebagian.",
                    "perlu_bimbingan": "Belum mampu menyampaikan hasil.",
                },
            ],
        },
        "pengayaan_remedial": {
            "pengayaan": f"Peserta didik mengerjakan soal tantangan tentang {topik}.",
            "remedial": "Peserta didik mendapat bimbingan tambahan dan latihan terbimbing.",
        },
        "refleksi": {
            "refleksi_guru": [
                "Apa yang berjalan baik selama pembelajaran?",
                "Bagian mana yang perlu diperbaiki pada pertemuan berikutnya?",
            ],
            "refleksi_siswa": [
                "Apa yang sudah kalian pelajari hari ini?",
                "Bagian mana yang masih belum dipahami?",
            ],
        },
        "lampiran": {
            "ringkasan_materi": (
                f"{topik} merupakan materi penting dalam {mapel}. {s1} {s2}\n\n"
                f"Pada pembelajaran ini peserta didik mempelajari konsep inti {topik}, "
                f"contoh penerapannya, serta cara menyelesaikan masalah yang berkaitan. {s3}"
            ),
            "tugas_lkpd": [
                f"Tuliskan pengertian {topik} berdasarkan modul.",
                f"Sebutkan tiga contoh penerapan {topik}.",
                "Diskusikan dengan kelompok dan tuliskan hasilnya.",
                "Presentasikan hasil diskusi di depan kelas.",
            ],
            "glosarium": [
                {"istilah": topik.split()[0], "definisi": f"Konsep utama yang dipelajari dalam materi {topik}."},
                {"istilah": mapel, "definisi": f"Mata pelajaran yang memuat materi {topik}."},
                {"istilah": "Modul", "definisi": "Bahan ajar yang menjadi sumber referensi pembelajaran."},
                {"istilah": "LKPD", "definisi": "Lembar kerja yang berisi tugas untuk peserta didik."},
            ],
        },
        "penandatangan": _ttd(user_config),
    }


def build_demo_rpp(module_text: str, user_config: dict) -> ModulAjarRPP:
    return ModulAjarRPP.model_validate(_build_rpp_payload(module_text, user_config))


def build_demo_rpp_section(module_text: str, rpp_data: ModulAjarRPP, bagian: str):
    """Nilai baru untuk satu bagian RPP pada fitur generate ulang bagian."""
    payload = _build_rpp_payload(module_text, rpp_data.model_dump()["identitas"])
    if bagian in ("tujuan_pembelajaran", "pertanyaan_pemantik"):
        return payload["komponen_inti"][bagian]
    if bagian in ("ringkasan_materi", "tugas_lkpd", "glosarium"):
        return payload["lampiran"][bagian]
    return payload[bagian]


def build_demo_soal(module_text: str, user_config: dict) -> PaketBankSoal:
    identitas = _identitas(user_config, module_text)
    topik = identitas["topik_materi"]
    mapel = identitas["mata_pelajaran"]
    sumber = _sentences(module_text, 12)
    jumlah_pg = max(0, min(30, int(user_config.get("jumlah_pg", 10) or 0)))
    jumlah_uraian = max(0, min(15, int(user_config.get("jumlah_uraian", 5) or 0)))
    jumlah_opsi = 5 if int(user_config.get("jumlah_opsi", 4) or 4) >= 5 else 4

    pilihan_ganda = []
    for i in range(jumlah_pg):
        sumber_ke = sumber[i % len(sumber)]
        kunci = "ABCD"[(i % jumlah_opsi)]
        huruf = "ABCDE"[:jumlah_opsi]
        opsi = {
            f"opsi_{h.lower()}": (
                f"Pernyataan yang sesuai dengan materi {topik}."
                if h == kunci
                else f"Pernyataan {h} yang kurang tepat tentang {topik}."
            )
            for h in huruf
        }
        pilihan_ganda.append({
            "nomor": i + 1,
            "indikator": f"Peserta didik dapat menjelaskan konsep {topik}.",
            "level_kognitif": ["C1", "C2", "C3", "C4"][i % 4],
            "tingkat_kesulitan": ["Mudah", "Sedang", "Sukar"][i % 3],
            "pertanyaan": f"Perhatikan pernyataan berikut: \"{sumber_ke[:150]}\". Pernyataan yang paling tepat berkaitan dengan {topik} adalah ...",
            "opsi_a": opsi["opsi_a"],
            "opsi_b": opsi["opsi_b"],
            "opsi_c": opsi["opsi_c"],
            "opsi_d": opsi["opsi_d"],
            "opsi_e": opsi.get("opsi_e", ""),
            "kunci_jawaban": kunci,
            "pembahasan": f"Jawaban yang tepat adalah {kunci} karena sesuai dengan materi {topik} pada modul.",
            "skor": 1,
        })

    uraian = []
    for i in range(jumlah_uraian):
        sumber_ke = sumber[(i + 3) % len(sumber)]
        uraian.append({
            "nomor": i + 1,
            "indikator": f"Peserta didik dapat menganalisis konsep {topik} pada mata pelajaran {mapel}.",
            "level_kognitif": ["C3", "C4", "C5"][i % 3],
            "tingkat_kesulitan": ["Sedang", "Sukar"][i % 2],
            "pertanyaan": f"Jelaskan dengan bahasa sendiri maksud pernyataan berikut dan kaitkan dengan konsep {topik}: \"{sumber_ke[:160]}\".",
            "kunci_jawaban": f"Jawaban memuat penjelasan konsep {topik} sesuai isi modul.",
            "pedoman_penskoran": "Skor 5: lengkap dan tepat; Skor 3: sebagian tepat; Skor 1: kurang tepat.",
            "skor_maksimal": 5,
        })

    return PaketBankSoal.model_validate({
        "identitas": {
            **identitas,
            "jenis_asesmen": user_config.get("jenis_asesmen") or "Asesmen Sumatif Lingkup Materi",
        },
        "petunjuk_umum": [
            "Tulislah nama, kelas, dan nomor absen pada lembar jawaban.",
            "Bacalah setiap soal dengan teliti sebelum menjawab.",
            "Kerjakan soal yang dianggap mudah terlebih dahulu.",
        ],
        "pilihan_ganda": pilihan_ganda,
        "uraian": uraian,
        "penandatangan": _ttd(user_config),
    })


def build_demo_ppt(module_text: str, user_config: dict) -> DeckPresentasi:
    identitas = _identitas(user_config, module_text)
    topik = identitas["topik_materi"]
    mapel = identitas["mata_pelajaran"]
    sumber = _sentences(module_text, 12)
    jumlah_slide = int(user_config.get("jumlah_slide", 8) or 8)
    isi_slides = max(4, min(15, jumlah_slide - 1))

    slides = []
    for i in range(isi_slides):
        if i == 0:
            tipe = "tujuan"
            judul = "Tujuan Pembelajaran & Pemantik"
        elif i == isi_slides - 1:
            tipe = "ringkasan"
            judul = "Ringkasan Materi"
        elif i == isi_slides - 2:
            tipe = "aktivitas"
            judul = "Aktivitas Kelas"
        else:
            tipe = ["materi", "contoh", "pemantik"][i % 3]
            judul = f"{topik}: Bagian {i}"
        dasar = sumber[i % len(sumber)]
        slides.append({
            "nomor": i + 1,
            "tipe": tipe,
            "judul": judul,
            "poin": [
                f"Konsep {topik} sesuai modul referensi.",
                dasar[:90],
                f"Contoh penerapan dalam {mapel}.",
            ],
            "kotak_sorotan": f"Ingat: {topik}.",
            "catatan_guru": f"Jelaskan poin {topik} dengan bahasa sederhana dan beri contoh.",
        })

    return DeckPresentasi.model_validate({
        "judul_presentasi": f"Belajar {topik}",
        "subjudul": f"Materi {mapel} untuk {identitas['fase_kelas']}",
        "mata_pelajaran": mapel,
        "fase_kelas": identitas["fase_kelas"],
        "satuan_pendidikan": identitas["satuan_pendidikan"],
        "nama_penyusun": identitas["nama_penyusun"],
        "tahun_pelajaran": identitas["tahun_pelajaran"],
        "tema_warna": user_config.get("tema_warna") or "navy",
        "slides": slides,
    })
