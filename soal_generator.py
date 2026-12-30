import json
import re
import time
from typing import Any, Tuple
from openai import OpenAI
from pydantic import ValidationError

from ai_generator import (
    _extract_clean_json,
    _get_active_routes,
    _get_jenjang_guidance,
    _to_int,
    _to_list_str,
    _to_str,
    limit_module_text,
)
from soal_schemas import PaketBankSoal

SOAL_JSON_TEMPLATE = """{
  "identitas": {
    "nama_penyusun": "string",
    "satuan_pendidikan": "string",
    "tahun_pelajaran": "string",
    "mata_pelajaran": "string (deteksi akurat dari modul jika kosong)",
    "fase_kelas": "string",
    "topik_materi": "string (judul topik spesifik sesuai modul)",
    "jenis_asesmen": "string",
    "alokasi_waktu": "string"
  },
  "petunjuk_umum": [
    "Tulislah nama, kelas, dan nomor absen pada lembar jawaban.",
    "Bacalah setiap soal dengan teliti sebelum menjawab."
  ],
  "pilihan_ganda": [
    {
      "nomor": 1,
      "indikator": "Disajikan ilustrasi/kasus..., peserta didik dapat...",
      "level_kognitif": "C2",
      "tingkat_kesulitan": "Sedang",
      "pertanyaan": "Teks pertanyaan jelas tanpa nomor di depan",
      "opsi_a": "Isi pilihan A (tanpa awalan 'A. ')",
      "opsi_b": "Isi pilihan B (tanpa awalan 'B. ')",
      "opsi_c": "Isi pilihan C (tanpa awalan 'C. ')",
      "opsi_d": "Isi pilihan D (tanpa awalan 'D. ')",
      "opsi_e": "Isi pilihan E (kosongkan string '' jika hanya 4 opsi)",
      "kunci_jawaban": "B",
      "pembahasan": "Penjelasan singkat mengapa jawaban tersebut benar berdasarkan modul",
      "skor": 1
    }
  ],
  "uraian": [
    {
      "nomor": 1,
      "indikator": "Peserta didik dapat menganalisis...",
      "level_kognitif": "C4",
      "tingkat_kesulitan": "Sukar",
      "pertanyaan": "Teks pertanyaan uraian tanpa nomor di depan",
      "kunci_jawaban": "Jawaban ideal yang diharapkan sesuai materi modul",
      "pedoman_penskoran": "Skor 5: lengkap & tepat; Skor 3: sebagian tepat; Skor 1: kurang tepat",
      "skor_maksimal": 5
    }
  ],
  "penandatangan": {
    "kota_tanggal": "string",
    "nama_kepala_sekolah": "string",
    "nip_kepala_sekolah": "string",
    "nip_penyusun": "string"
  }
}"""


def _strip_option_prefix(text: str) -> str:
    return re.sub(r"^[A-Ea-e][\.\)\-]\s*", "", _to_str(text)).strip()


def _clean_kunci_pg(raw: Any, jumlah_opsi: int) -> str:
    """Ambil huruf kunci dari variasi output AI. Kembalikan '' jika tidak jelas."""
    valid = "ABCDE" if jumlah_opsi >= 5 else "ABCD"
    text = _to_str(raw).upper().strip()
    if not text:
        return ""
    explicit = re.search(rf"(?:JAWABAN|KUNCI|OPSI)\s*[:\-]?\s*\(?([{valid}])\)?(?![A-Z])", text)
    if explicit:
        return explicit.group(1)
    standalone = re.search(rf"(?<![A-Z])([{valid}])(?![A-Z])", text)
    return standalone.group(1) if standalone else ""


def _normalize_soal_payload(data: Any, user_config: dict) -> dict:
    if not isinstance(data, dict):
        raise ValueError("Output JSON bukan objek dictionary.")

    if "identitas" not in data and len(data) == 1:
        only_val = next(iter(data.values()))
        if isinstance(only_val, dict):
            data = only_val

    jumlah_opsi = int(user_config.get("jumlah_opsi", 4))

    # 1. Identitas
    identitas = data.setdefault("identitas", {})
    if isinstance(identitas, dict):
        defaults = {
            "nama_penyusun": user_config.get("nama_penyusun", "-"),
            "satuan_pendidikan": user_config.get("satuan_pendidikan", "-"),
            "tahun_pelajaran": user_config.get("tahun_pelajaran", "2026/2027"),
            "fase_kelas": user_config.get("fase_kelas", "-"),
            "jenis_asesmen": user_config.get("jenis_asesmen", "Asesmen Sumatif Lingkup Materi"),
            "alokasi_waktu": user_config.get("alokasi_waktu", "60 Menit"),
        }
        for k, v in defaults.items():
            if not identitas.get(k):
                identitas[k] = v

    # 2. Petunjuk umum
    petunjuk = _to_list_str(data.get("petunjuk_umum"))
    if not petunjuk:
        petunjuk = [
            "Berdoalah terlebih dahulu sebelum mengerjakan soal.",
            "Tuliskan nama lengkap, kelas, dan nomor absen pada lembar jawaban.",
            "Kerjakan soal yang dianggap paling mudah terlebih dahulu dengan jujur dan teliti.",
        ]
    data["petunjuk_umum"] = petunjuk

    # 3. Normalisasi Pilihan Ganda
    raw_pg = data.get("pilihan_ganda") or []
    clean_pg = []
    if isinstance(raw_pg, list):
        for idx, item in enumerate(raw_pg, start=1):
            if not isinstance(item, dict):
                continue
            # Tangani jika AI mengirim opsi dalam dict {"A": "...", ...} atau list
            opsi_map = {}
            if isinstance(item.get("opsi"), dict):
                for k, v in item["opsi"].items():
                    opsi_map[k.strip().upper()[:1]] = _strip_option_prefix(v)
            elif isinstance(item.get("opsi"), list):
                for letter, v in zip("ABCDE", item["opsi"]):
                    opsi_map[letter] = _strip_option_prefix(v)

            opsi_a = _strip_option_prefix(item.get("opsi_a") or opsi_map.get("A", ""))
            opsi_b = _strip_option_prefix(item.get("opsi_b") or opsi_map.get("B", ""))
            opsi_c = _strip_option_prefix(item.get("opsi_c") or opsi_map.get("C", ""))
            opsi_d = _strip_option_prefix(item.get("opsi_d") or opsi_map.get("D", ""))
            opsi_e = (
                _strip_option_prefix(item.get("opsi_e") or opsi_map.get("E", ""))
                if jumlah_opsi >= 5
                else ""
            )

            kunci = _clean_kunci_pg(item.get("kunci_jawaban"), jumlah_opsi)
            if not kunci:
                raise ValueError(
                    f"Kunci jawaban soal pilihan ganda nomor {idx} tidak valid: "
                    f"{item.get('kunci_jawaban')!r}"
                )
            clean_pg.append({
                "nomor": idx,
                "indikator": _to_str(item.get("indikator"), "Peserta didik dapat menjawab pertanyaan sesuai materi."),
                "level_kognitif": _to_str(item.get("level_kognitif"), "C2").upper()[:6],
                "tingkat_kesulitan": _to_str(item.get("tingkat_kesulitan"), "Sedang"),
                "pertanyaan": re.sub(r"^\d+[\.\)]\s*", "", _to_str(item.get("pertanyaan"))),
                "opsi_a": opsi_a,
                "opsi_b": opsi_b,
                "opsi_c": opsi_c,
                "opsi_d": opsi_d,
                "opsi_e": opsi_e,
                "kunci_jawaban": kunci,
                "pembahasan": _to_str(item.get("pembahasan"), "-"),
                "skor": _to_int(item.get("skor"), 1),
            })
    data["pilihan_ganda"] = clean_pg

    # 4. Normalisasi Uraian
    raw_ur = data.get("uraian") or []
    clean_ur = []
    if isinstance(raw_ur, list):
        for idx, item in enumerate(raw_ur, start=1):
            if not isinstance(item, dict):
                continue
            clean_ur.append({
                "nomor": idx,
                "indikator": _to_str(item.get("indikator"), "Peserta didik dapat menjelaskan konsep sesuai materi."),
                "level_kognitif": _to_str(item.get("level_kognitif"), "C4").upper()[:6],
                "tingkat_kesulitan": _to_str(item.get("tingkat_kesulitan"), "Sedang"),
                "pertanyaan": re.sub(r"^\d+[\.\)]\s*", "", _to_str(item.get("pertanyaan"))),
                "kunci_jawaban": _to_str(item.get("kunci_jawaban"), "-"),
                "pedoman_penskoran": _to_str(item.get("pedoman_penskoran"), "Skor maksimal jika jawaban lengkap dan tepat."),
                "skor_maksimal": _to_int(item.get("skor_maksimal"), 5),
            })
    data["uraian"] = clean_ur

    # 5. Penandatangan
    ttd = data.get("penandatangan")
    if not isinstance(ttd, dict):
        ttd = {}
        data["penandatangan"] = ttd
    ttd_defaults = {
        "kota_tanggal": user_config.get("kota_tanggal", "Bekasi, Desember 2026"),
        "nama_kepala_sekolah": user_config.get("nama_kepala_sekolah", "........................................"),
        "nip_kepala_sekolah": user_config.get("nip_kepala_sekolah", "-"),
        "nip_penyusun": user_config.get("nip_penyusun", "-"),
    }
    for k, v in ttd_defaults.items():
        if not ttd.get(k):
            ttd[k] = v

    return data


def _build_soal_prompts(module_text: str, user_config: dict) -> Tuple[str, str]:
    module_text = limit_module_text(module_text)
    jumlah_pg = int(user_config.get("jumlah_pg", 10))
    jumlah_uraian = int(user_config.get("jumlah_uraian", 5))
    jumlah_opsi = int(user_config.get("jumlah_opsi", 4))
    opsi_rule = (
        "Setiap soal Pilihan Ganda WAJIB memiliki 5 opsi lengkap (opsi_a sampai opsi_e) dan kunci A-E."
        if jumlah_opsi >= 5
        else "Setiap soal Pilihan Ganda WAJIB memiliki 4 opsi (opsi_a sampai opsi_d), isi opsi_e dengan string kosong '', dan kunci A-D."
    )

    ref_lama = user_config.get("referensi_soal_lama", "").strip()
    ref_block = ""
    if ref_lama:
        ref_block = (
            f"\n[REFERENSI SOAL LAMA / CATATAN KHUSUS GURU]\n"
            f"Gunakan gaya/konteks berikut sebagai acuan variasi (jangan menyalin mentah tanpa penyesuaian):\n{ref_lama}\n"
        )

    jenjang = _get_jenjang_guidance(user_config.get("fase_kelas", ""))
    system_instruction = (
        "Anda adalah pakar asesmen pendidikan dan penyusun Bank Soal serta Kisi-Kisi Kurikulum Merdeka di Indonesia.\n"
        "ATURAN WAJIB:\n"
        "1. Seluruh pertanyaan, opsi jawaban, kunci, pembahasan, dan indikator WAJIB 100% bersumber dari teks modul referensi.\n"
        f"2. Buat TEPAT {jumlah_pg} soal pilihan_ganda dan TEPAT {jumlah_uraian} soal uraian. Jika salah satunya 0, kembalikan array kosong [].\n"
        f"3. {opsi_rule}\n"
        "4. Pastikan pengecoh (distraktor) logis, homogen, hanya ada 1 jawaban benar yang pasti, dan sebaran kunci jawaban merata.\n"
        "5. Jika Mata Pelajaran atau Topik Materi kosong/'Otomatis', tentukan secara akurat dari teks modul.\n"
        f"6. PENYESUAIAN JENJANG ({user_config.get('fase_kelas', '-')}): {jenjang}\n"
        "7. Kembalikan HANYA 1 objek JSON murni dengan NAMA KEY PERSIS SAMA seperti struktur berikut (tanpa markdown):\n"
        f"{SOAL_JSON_TEMPLATE}"
    )

    user_prompt = f"""
Susun paket Bank Soal, Kisi-Kisi, Kunci Jawaban, dan Pembahasan lengkap dalam format JSON.

[PARAMETER ASESMEN]
- Nama Penyusun: {user_config['nama_penyusun']}
- Satuan Pendidikan: {user_config['satuan_pendidikan']}
- Tahun Pelajaran: {user_config['tahun_pelajaran']}
- Jenis Asesmen: {user_config['jenis_asesmen']}
- Mata Pelajaran: {user_config.get('mata_pelajaran') or 'Otomatis (deteksi dari modul)'}
- Topik Materi: {user_config.get('topik_materi') or 'Otomatis (deteksi dari modul)'}
- Fase / Kelas: {user_config['fase_kelas']}
- Alokasi Waktu: {user_config['alokasi_waktu']}
- Jumlah Pilihan Ganda: {jumlah_pg} soal ({jumlah_opsi} opsi jawaban)
- Jumlah Uraian: {jumlah_uraian} soal
- Profil Tingkat Kesulitan: {user_config['tingkat_kesulitan']}
{ref_block}
[TEKS MODUL REFERENSI]
{module_text}
"""
    return system_instruction, user_prompt


def _call_openai_soal(
    provider_name: str,
    base_url: str,
    api_key: str,
    model_name: str,
    system_instruction: str,
    user_prompt: str,
    user_config: dict,
    use_json_mode: bool = True,
) -> PaketBankSoal:
    extra_headers = {}
    if provider_name == "OpenRouter":
        extra_headers = {
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Guru AI MVP",
        }

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=120.0)
    kwargs = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.35,
    }
    if use_json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    if extra_headers:
        kwargs["extra_headers"] = extra_headers

    response = client.chat.completions.create(**kwargs)
    raw_content = response.choices[0].message.content or ""
    parsed = json.loads(_extract_clean_json(raw_content))
    normalized = _normalize_soal_payload(parsed, user_config)
    return PaketBankSoal.model_validate(normalized)


def _call_gemini_soal(
    api_key: str,
    model_name: str,
    system_instruction: str,
    user_prompt: str,
    user_config: dict,
) -> PaketBankSoal:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=PaketBankSoal,
            temperature=0.35,
        ),
    )
    parsed = json.loads(response.text)
    normalized = _normalize_soal_payload(parsed, user_config)
    return PaketBankSoal.model_validate(normalized)


def generate_soal_from_module(
    module_text: str, user_config: dict
) -> Tuple[PaketBankSoal, str]:
    routes = _get_active_routes()
    if not routes:
        raise EnvironmentError("Belum ada API key yang aktif di file .env. Atau aktifkan DEMO_MODE=true untuk uji lokal.")

    system_instruction, user_prompt = _build_soal_prompts(module_text, user_config)
    error_logs = []

    for route in routes:
        label = f"{route['provider']} ({route['model']})"
        print(f"[Bank Soal] Mencoba {label}...")
        try:
            if route["type"] == "demo":
                import demo_ai

                result = demo_ai.build_demo_soal(module_text, user_config)
            elif route["type"] == "openai":
                result = _call_openai_soal(
                    provider_name=route["provider"],
                    base_url=route["base_url"],
                    api_key=route["api_key"],
                    model_name=route["model"],
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    user_config=user_config,
                    use_json_mode=route["use_json_mode"],
                )
            else:
                result = _call_gemini_soal(
                    api_key=route["api_key"],
                    model_name=route["model"],
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    user_config=user_config,
                )

            if not result.pilihan_ganda and not result.uraian:
                raise ValueError("AI mengembalikan 0 soal.")

            print(f"[Bank Soal] BERHASIL generate menggunakan {label}")
            return result, label

        except ValidationError as ve:
            detail = "; ".join(
                f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}"
                for err in ve.errors()[:4]
            )
            msg = f"{label} -> JSON tidak sesuai skema ({ve.error_count()} error: {detail})"
            print(f"  [Lewati] {msg}")
            error_logs.append(msg)
        except Exception as e:
            msg = f"{label} -> {type(e).__name__}: {str(e)[:180]}"
            print(f"  [Lewati] {msg}")
            error_logs.append(msg)
            time.sleep(1)

    raise RuntimeError(
        "Semua provider/model gagal menyusun Bank Soal:\n- " + "\n- ".join(error_logs)
    )
