import pytest

import ai_generator
from ai_generator import (
    _extract_clean_json,
    _get_jenjang_guidance,
    _normalize_rpp_payload,
    _to_int,
    _to_list_str,
    _to_str,
    limit_module_text,
    regenerate_rpp_section,
)
from factories import rpp_model, rpp_payload
from ppt_generator import _normalize_ppt_payload
from ppt_schemas import DeckPresentasi
from schemas import ModulAjarRPP
from soal_generator import _clean_kunci_pg, _normalize_soal_payload
from soal_schemas import PaketBankSoal


def test_extract_clean_json_membuka_fence_dan_teks_ekstra():
    assert _extract_clean_json('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert _extract_clean_json('Berikut hasilnya: {"a": {"b": 2}} selesai.') == '{"a": {"b": 2}}'


def test_helper_konversi_tipe():
    assert _to_int("15 menit") == 15
    assert _to_int(True, default=7) == 7
    assert _to_int("tidak ada angka", default=9) == 9
    assert _to_str(["a", "b"]) == "a\n\nb"
    assert _to_str(None, default="-") == "-"
    assert _to_list_str("- satu\n- dua") == ["satu", "dua"]
    assert _to_list_str("1. Satu\n2) Dua\n2024 adalah tahun ajaran") == ["Satu", "Dua", "2024 adalah tahun ajaran"]
    assert _to_list_str("satu baris") == ["satu baris"]


def test_limit_module_text_memotong_sesuai_batas(monkeypatch):
    text = "a" * 500
    monkeypatch.setenv("MAX_MODULE_TEXT_CHARS", "50")
    out = limit_module_text(text)
    assert len(out) <= 50
    assert "dipotong" in out

    monkeypatch.setenv("MAX_MODULE_TEXT_CHARS", "0")
    assert limit_module_text(text) == text
    assert limit_module_text("pendek") == "pendek"


def test_normalize_rpp_payload_mengisi_default_dan_mengubah_tipe():
    raw = rpp_payload()
    del raw["identitas"]["nama_penyusun"]
    del raw["penandatangan"]["kota_tanggal"]
    raw["kegiatan_pembelajaran"]["pendahuluan"]["durasi_menit"] = "15 menit"
    raw["kegiatan_pembelajaran"]["inti"]["sintaks"][0]["durasi_menit"] = "10"
    raw["komponen_inti"]["tujuan_pembelajaran"] = "- Satu\n- Dua"

    cfg = {
        "nama_penyusun": "Guru Dari Config",
        "satuan_pendidikan": "SMA Config",
        "tahun_pelajaran": "2026/2027",
        "fase_kelas": "Fase E",
        "alokasi_waktu": "2 JP",
        "model_pembelajaran": "PBL",
        "target_peserta_didik": "Reguler",
        "kota_tanggal": "Bekasi, 1 Januari 2027",
    }
    result = ModulAjarRPP.model_validate(_normalize_rpp_payload(raw, cfg))
    assert result.identitas.nama_penyusun == "Guru Dari Config"
    assert result.penandatangan.kota_tanggal == "Bekasi, 1 Januari 2027"
    assert result.kegiatan_pembelajaran.pendahuluan.durasi_menit == 15
    assert result.kegiatan_pembelajaran.inti.sintaks[0].durasi_menit == 10
    assert result.komponen_inti.tujuan_pembelajaran == ["Satu", "Dua"]


def test_clean_kunci_pg():
    assert _clean_kunci_pg("b.", 4) == "B"
    assert _clean_kunci_pg("Jawaban: C", 4) == "C"
    assert _clean_kunci_pg("E", 5) == "E"
    assert _clean_kunci_pg("tidak jelas", 4) == ""
    assert _clean_kunci_pg("Jawaban: E", 4) == ""  # E tidak tersedia untuk 4 opsi


def test_kunci_pg_tidak_jelas_menolak_output():
    raw = {
        "identitas": {"mata_pelajaran": "Matematika", "topik_materi": "Persamaan Linear"},
        "pilihan_ganda": [
            {
                "pertanyaan": "Nilai x dari 2x = 6 adalah ...",
                "opsi_a": "1",
                "opsi_b": "2",
                "opsi_c": "3",
                "opsi_d": "4",
                "kunci_jawaban": "tidak jelas",
            }
        ],
        "uraian": [],
    }
    cfg = {
        "nama_penyusun": "Guru",
        "satuan_pendidikan": "SMA",
        "tahun_pelajaran": "2026/2027",
        "fase_kelas": "Fase E",
        "jenis_asesmen": "Formatif",
        "alokasi_waktu": "60 Menit",
        "jumlah_opsi": 4,
    }
    with pytest.raises(ValueError):
        _normalize_soal_payload(raw, cfg)


def test_normalize_soal_payload_opsi_dict_dan_kunci():
    raw = {
        "identitas": {
            "mata_pelajaran": "Matematika",
            "topik_materi": "Persamaan Linear",
        },
        "pilihan_ganda": [
            {
                "indikator": "Indikator uji.",
                "level_kognitif": "c2",
                "pertanyaan": "1. Nilai x dari 2x = 6 adalah ...",
                "opsi": {"A": "A. 1", "B": "B. 2", "C": "C. 3", "D": "D. 4", "E": "E. 5"},
                "kunci_jawaban": "c",
                "skor": "2 poin",
            }
        ],
        "uraian": [],
    }
    cfg = {
        "nama_penyusun": "Guru",
        "satuan_pendidikan": "SMA",
        "tahun_pelajaran": "2026/2027",
        "fase_kelas": "Fase E",
        "jenis_asesmen": "Formatif",
        "alokasi_waktu": "60 Menit",
        "jumlah_opsi": 4,
    }
    result = PaketBankSoal.model_validate(_normalize_soal_payload(raw, cfg))
    pg = result.pilihan_ganda[0]
    assert pg.pertanyaan == "Nilai x dari 2x = 6 adalah ..."
    assert pg.opsi_a == "1"
    assert pg.opsi_e == ""  # dipaksa kosong untuk 4 opsi
    assert pg.kunci_jawaban == "C"
    assert pg.level_kognitif == "C2"
    assert pg.skor == 2
    assert result.petunjuk_umum  # default petunjuk terisi


def test_panduan_jenjang_mengenali_sd_smp_sma():
    assert "SD/MI" in _get_jenjang_guidance("Fase B / Kelas IV")
    assert "SMP/MTs" in _get_jenjang_guidance("Fase D / Kelas VIII")
    assert "SMA/SMK/MA" in _get_jenjang_guidance("Fase E / Kelas X")
    assert "SMA/SMK/MA" in _get_jenjang_guidance("Fase F / Kelas XI")
    assert "Sesuaikan" in _get_jenjang_guidance("")


def test_regenerate_rpp_section_menggabungkan_hasil_ai(monkeypatch):
    monkeypatch.setattr(
        ai_generator,
        "_get_active_routes",
        lambda: [{
            "provider": "Uji",
            "type": "openai",
            "base_url": "http://contoh",
            "api_key": "kunci",
            "model": "model-uji",
            "use_json_mode": True,
        }],
    )
    monkeypatch.setattr(
        ai_generator,
        "_call_openai_json",
        lambda **kwargs: '{"nilai": ["Tujuan baru 1", "Tujuan baru 2"]}',
    )
    updated, label = regenerate_rpp_section(
        "Teks modul referensi.", rpp_model(), "tujuan_pembelajaran", {"fase_kelas": "Fase E"}
    )
    assert label == "Uji (model-uji)"
    assert updated.komponen_inti.tujuan_pembelajaran == ["Tujuan baru 1", "Tujuan baru 2"]
    # Bagian lain tidak berubah
    assert updated.lampiran.ringkasan_materi == rpp_model().lampiran.ringkasan_materi

    with pytest.raises(ValueError):
        regenerate_rpp_section("Teks", rpp_model(), "bagian_tidak_ada", {})


def test_normalize_ppt_payload_tipe_dan_poin():
    raw = {
        "judul_presentasi": "Judul Uji",
        "slides": [
            {"tipe": "tipe-aneh", "judul": "Slide 1", "isi": "Satu poin dari field isi."},
            {"tipe": "materi", "judul": "Slide 2", "poin": ["a", "b", "c", "d", "e", "f", "g"]},
        ],
    }
    cfg = {
        "mata_pelajaran": "Matematika",
        "fase_kelas": "Fase E",
        "satuan_pendidikan": "SMA",
        "nama_penyusun": "Guru",
        "tahun_pelajaran": "2026/2027",
        "tema_warna": "navy",
    }
    result = DeckPresentasi.model_validate(_normalize_ppt_payload(raw, cfg))
    assert result.mata_pelajaran == "Matematika"
    assert result.slides[0].tipe == "materi"
    assert result.slides[0].poin == ["Satu poin dari field isi."]
    assert len(result.slides[1].poin) == 6
