import json
import os
import re
import time

import config
from typing import Any, Optional, Tuple
from dotenv import load_dotenv
from openai import OpenAI
from pydantic import ValidationError
from schemas import ModulAjarRPP

load_dotenv()

DEFAULT_MAX_MODULE_TEXT_CHARS = 60000


def get_max_module_text_chars() -> int:
    """Batas panjang teks modul yang dikirim ke AI (bisa diatur lewat MAX_MODULE_TEXT_CHARS)."""
    raw = os.getenv("MAX_MODULE_TEXT_CHARS", str(DEFAULT_MAX_MODULE_TEXT_CHARS)).strip()
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_MODULE_TEXT_CHARS
    return value


def limit_module_text(module_text: str, max_chars: Optional[int] = None) -> str:
    """Potong teks modul agar tidak melebihi batas karakter sebelum dikirim ke LLM."""
    if max_chars is None:
        max_chars = get_max_module_text_chars()
    if max_chars <= 0 or len(module_text) <= max_chars:
        return module_text
    marker = "\n\n[... teks modul dipotong ...]"
    if max_chars <= len(marker):
        return module_text[:max_chars]
    keep = max_chars - len(marker)
    return module_text[:keep] + marker


JSON_TEMPLATE_EXAMPLE = """{
  "identitas": {
    "nama_penyusun": "string",
    "satuan_pendidikan": "string",
    "tahun_pelajaran": "string",
    "mata_pelajaran": "string (deteksi akurat dari isi modul jika parameter kosong)",
    "fase_kelas": "string",
    "topik_materi": "string (judul topik spesifik sesuai isi modul, bukan placeholder)",
    "alokasi_waktu": "string",
    "model_pembelajaran": "string",
    "target_peserta_didik": "string",
    "kompetensi_awal": "string (1 paragraf pengetahuan prasyarat)",
    "profil_pelajar_pancasila": ["string (3-4 item dimensi beserta konteks singkat)"],
    "sarana_prasarana": ["string (alat, bahan, media, sumber belajar)"]
  },
  "komponen_inti": {
    "capaian_pembelajaran": "string",
    "tujuan_pembelajaran": ["string (3-4 tujuan terukur dengan kata kerja operasional)"],
    "pemahaman_bermakna": "string",
    "pertanyaan_pemantik": ["string (3 pertanyaan kontekstual)"]
  },
  "kegiatan_pembelajaran": {
    "pendahuluan": {
      "durasi_menit": 15,
      "langkah": ["string (langkah pendahuluan)"]
    },
    "inti": {
      "durasi_menit": 60,
      "sintaks": [
        {
          "tahap": "string (nama tahap sintaks model pembelajaran)",
          "durasi_menit": 15,
          "aktivitas_guru": "string (langkah konkret guru merujuk isi modul)",
          "aktivitas_siswa": "string (langkah konkret siswa merujuk isi modul)"
        }
      ]
    },
    "penutup": {
      "durasi_menit": 15,
      "langkah": ["string (langkah penutup)"]
    }
  },
  "asesmen": {
    "diagnostik": "string",
    "formatif": "string",
    "sumatif": "string",
    "rubrik_penilaian": [
      {
        "aspek": "string (aspek yang dinilai, minimal 3 objek rubrik)",
        "sangat_baik": "string (skor 4 / Mahir)",
        "baik": "string (skor 3 / Cakap)",
        "cukup": "string (skor 2 / Layak)",
        "perlu_bimbingan": "string (skor 1 / Baru Berkembang)"
      }
    ]
  },
  "pengayaan_remedial": {
    "pengayaan": "string",
    "remedial": "string"
  },
  "refleksi": {
    "refleksi_guru": ["string (2-3 pertanyaan refleksi guru)"],
    "refleksi_siswa": ["string (2-3 pertanyaan refleksi siswa)"]
  },
  "lampiran": {
    "ringkasan_materi": "string (2-3 paragraf ringkasan mendalam 100% merujuk isi modul)",
    "tugas_lkpd": ["string (4-5 instruksi kerja atau soal praktik LKPD berdasarkan modul)"],
    "glosarium": [
      {
        "istilah": "string (4-6 istilah penting dari modul)",
        "definisi": "string"
      }
    ]
  },
  "penandatangan": {
    "kota_tanggal": "string",
    "nama_kepala_sekolah": "string",
    "nip_kepala_sekolah": "string",
    "nip_penyusun": "string"
  }
}"""


def _extract_clean_json(raw_text: str) -> str:
    """Membersihkan wrapper ```json ... ``` atau teks ekstra di luar objek JSON."""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _to_int(val: Any, default: int = 15) -> int:
    if isinstance(val, bool):
        return default
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str):
        match = re.search(r"\d+", val)
        if match:
            return int(match.group())
    return default


def _to_str(val: Any, default: str = "") -> str:
    if val is None:
        return default
    if isinstance(val, list):
        return "\n\n".join(str(x).strip() for x in val if str(x).strip())
    return str(val).strip()


def _to_list_str(val: Any) -> list:
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if isinstance(val, str):
        lines = []
        for line in val.splitlines():
            # Hanya buang penanda daftar ("- ", "* ", "• ", "1. ", "2) "), bukan angka isi teks.
            cleaned = re.sub(r"^(?:[\-\*\u2022]\s*|\d+[\.\)]\s+)", "", line).strip()
            if cleaned:
                lines.append(cleaned)
        return lines
    return []


def _normalize_rpp_payload(data: Any, user_config: dict) -> dict:
    """Menyelaraskan variasi kecil output LLM agar selalu cocok dengan skema Pydantic."""
    if not isinstance(data, dict):
        raise ValueError("Output JSON bukan objek dictionary.")

    # Buka pembungkus jika AI menaruh JSON di dalam 1 root key (mis. {"ModulAjarRPP": {...}})
    if "identitas" not in data and len(data) == 1:
        only_val = next(iter(data.values()))
        if isinstance(only_val, dict):
            data = only_val

    # 1. Identitas (isi otomatis data statis dari user_config jika AI mengosongkan/melewatkan)
    identitas = data.setdefault("identitas", {})
    if isinstance(identitas, dict):
        static_id_defaults = {
            "nama_penyusun": user_config.get("nama_penyusun", "-"),
            "satuan_pendidikan": user_config.get("satuan_pendidikan", "-"),
            "tahun_pelajaran": user_config.get("tahun_pelajaran", "2026/2027"),
            "fase_kelas": user_config.get("fase_kelas", "-"),
            "alokasi_waktu": user_config.get("alokasi_waktu", "2 JP"),
            "model_pembelajaran": user_config.get("model_pembelajaran", "Problem Based Learning"),
            "target_peserta_didik": user_config.get("target_peserta_didik", "Peserta didik reguler / tipikal"),
        }
        for key, fallback in static_id_defaults.items():
            if not identitas.get(key):
                identitas[key] = fallback

        identitas["kompetensi_awal"] = _to_str(identitas.get("kompetensi_awal"))
        identitas["profil_pelajar_pancasila"] = _to_list_str(identitas.get("profil_pelajar_pancasila"))
        identitas["sarana_prasarana"] = _to_list_str(identitas.get("sarana_prasarana"))

    # 2. Komponen Inti
    komponen = data.get("komponen_inti")
    if isinstance(komponen, dict):
        komponen["capaian_pembelajaran"] = _to_str(komponen.get("capaian_pembelajaran"))
        komponen["pemahaman_bermakna"] = _to_str(komponen.get("pemahaman_bermakna"))
        komponen["tujuan_pembelajaran"] = _to_list_str(komponen.get("tujuan_pembelajaran"))
        komponen["pertanyaan_pemantik"] = _to_list_str(komponen.get("pertanyaan_pemantik"))

    # 3. Kegiatan Pembelajaran (pastikan durasi_menit selalu integer)
    kegiatan = data.get("kegiatan_pembelajaran")
    if isinstance(kegiatan, dict):
        for bagian, default_durasi in (("pendahuluan", 15), ("penutup", 15)):
            sec = kegiatan.get(bagian)
            if isinstance(sec, dict):
                sec["durasi_menit"] = _to_int(sec.get("durasi_menit"), default_durasi)
                sec["langkah"] = _to_list_str(sec.get("langkah"))

        inti = kegiatan.get("inti")
        if isinstance(inti, dict):
            inti["durasi_menit"] = _to_int(inti.get("durasi_menit"), 60)
            sintaks = inti.get("sintaks")
            if isinstance(sintaks, list):
                for item in sintaks:
                    if isinstance(item, dict):
                        item["durasi_menit"] = _to_int(item.get("durasi_menit"), 15)
                        item["tahap"] = _to_str(item.get("tahap"))
                        item["aktivitas_guru"] = _to_str(item.get("aktivitas_guru"))
                        item["aktivitas_siswa"] = _to_str(item.get("aktivitas_siswa"))

    # 4. Asesmen & Rubrik
    asesmen = data.get("asesmen")
    if isinstance(asesmen, dict):
        for k in ("diagnostik", "formatif", "sumatif"):
            asesmen[k] = _to_str(asesmen.get(k))

    # 5. Pengayaan & Remedial
    pr = data.get("pengayaan_remedial")
    if isinstance(pr, dict):
        pr["pengayaan"] = _to_str(pr.get("pengayaan"))
        pr["remedial"] = _to_str(pr.get("remedial"))

    # 6. Refleksi
    refleksi = data.get("refleksi")
    if isinstance(refleksi, dict):
        refleksi["refleksi_guru"] = _to_list_str(refleksi.get("refleksi_guru"))
        refleksi["refleksi_siswa"] = _to_list_str(refleksi.get("refleksi_siswa"))

    # 7. Lampiran
    lampiran = data.get("lampiran")
    if isinstance(lampiran, dict):
        lampiran["ringkasan_materi"] = _to_str(lampiran.get("ringkasan_materi"))
        lampiran["tugas_lkpd"] = _to_list_str(lampiran.get("tugas_lkpd"))

    # 8. Penandatangan (selalu aman terisi dari user_config)
    ttd = data.get("penandatangan")
    if not isinstance(ttd, dict):
        ttd = {}
        data["penandatangan"] = ttd
    ttd_defaults = {
        "kota_tanggal": user_config.get("kota_tanggal", "Bekasi, ........................ 2026"),
        "nama_kepala_sekolah": user_config.get("nama_kepala_sekolah", "........................................"),
        "nip_kepala_sekolah": user_config.get("nip_kepala_sekolah", "........................"),
        "nip_penyusun": user_config.get("nip_penyusun", "........................"),
    }
    for key, fallback in ttd_defaults.items():
        if not ttd.get(key):
            ttd[key] = fallback

    return data


def _get_jenjang_guidance(fase_kelas: str) -> str:
    """Panduan gaya bahasa dan aktivitas sesuai jenjang (SD/SMP/SMA/SMK)."""
    teks = (fase_kelas or "").lower()
    if re.search(r"fase\s*d\b|\bsmp\b|\bmts\b|kelas\s*(vii|viii|ix)\b", teks):
        return (
            "Jenjang SMP/MTs: gunakan bahasa yang jelas, contoh semi-konkret, aktivitas berkelompok, "
            "dan tingkat abstraksi sedang."
        )
    if re.search(r"fase\s*e\b|fase\s*f\b|\bsma\b|\bsmk\b|\bma\b|kelas\s*(x|xi|xii)\b", teks):
        return (
            "Jenjang SMA/SMK/MA: gunakan bahasa akademis, contoh kontekstual dan aplikatif, "
            "serta dorong analisis, argumentasi, dan penerapan."
        )
    if re.search(r"fase\s*[abc]\b|\bsd\b|\bmi\b|kelas\s*(i|ii|iii|iv|v|vi)\b", teks):
        return (
            "Jenjang SD/MI: gunakan bahasa sederhana, kegiatan konkret dan menyenangkan, contoh sehari-hari, "
            "serta langkah pendek dan bertahap."
        )
    return "Sesuaikan bahasa, tingkat abstraksi, dan aktivitas dengan fase/kelas pada parameter."


def _build_prompts(module_text: str, user_config: dict) -> Tuple[str, str]:
    module_text = limit_module_text(module_text)
    jenjang = _get_jenjang_guidance(user_config.get("fase_kelas", ""))
    system_instruction = (
        "Anda adalah pakar kurikulum dan penyusun Modul Ajar / RPP Kurikulum Merdeka di Indonesia.\n"
        "ATURAN WAJIB:\n"
        "1. Seluruh tujuan pembelajaran, aktivitas guru & siswa, rubrik KKTP, ringkasan materi, LKPD, dan glosarium WAJIB merujuk strictly pada teks modul referensi.\n"
        "2. Jika parameter 'Mata Pelajaran' atau 'Topik Materi' berisi 'Otomatis' atau kosong, WAJIB tentukan nama mata pelajaran dan judul topik yang akurat berdasarkan teks modul—JANGAN menulis teks placeholder seperti 'Sesuai Isi Modul'.\n"
        "3. Tulis aktivitas guru dan siswa secara operasional, konkret, dan detail (sebutkan konsep, contoh, atau bagian materi nyata dari modul), minimal 4 tahap sintaks di kegiatan inti.\n"
        "4. Semua field `durasi_menit` WAJIB berupa angka integer murni (contoh: 15, bukan '15 menit').\n"
        f"5. PENYESUAIAN JENJANG ({user_config.get('fase_kelas', '-')}): {jenjang}\n"
        "6. Kembalikan HANYA 1 objek JSON murni dengan NAMA KEY PERSIS SAMA seperti struktur berikut (tanpa teks pembuka/penutup, tanpa markdown):\n"
        f"{JSON_TEMPLATE_EXAMPLE}"
    )

    user_prompt = f"""
Susun Modul Ajar / RPP yang lengkap, matang, dan siap cetak dalam format JSON berdasarkan parameter berikut.

[PARAMETER GURU]
- Nama Penyusun: {user_config['nama_penyusun']}
- NIP Penyusun: {user_config.get('nip_penyusun', '........................')}
- Satuan Pendidikan: {user_config['satuan_pendidikan']}
- Tahun Pelajaran: {user_config.get('tahun_pelajaran', '2026/2027')}
- Mata Pelajaran: {user_config.get('mata_pelajaran') or 'Otomatis (deteksi dari modul)'}
- Fase / Kelas: {user_config['fase_kelas']}
- Topik Materi: {user_config.get('topik_materi') or 'Otomatis (deteksi dari modul)'}
- Alokasi Waktu: {user_config['alokasi_waktu']}
- Model Pembelajaran: {user_config['model_pembelajaran']}
- Target Peserta Didik: {user_config.get('target_peserta_didik', 'Peserta didik reguler / tipikal')}
- Kota & Tanggal: {user_config.get('kota_tanggal', 'Bekasi, ........................ 2026')}
- Nama Kepala Sekolah: {user_config.get('nama_kepala_sekolah', '........................................')}
- NIP Kepala Sekolah: {user_config.get('nip_kepala_sekolah', '........................')}

[TEKS MODUL REFERENSI]
{module_text}
"""
    return system_instruction, user_prompt


def _call_openai_compatible(
    provider_name: str,
    base_url: str,
    api_key: str,
    model_name: str,
    system_instruction: str,
    user_prompt: str,
    user_config: dict,
    use_json_mode: bool = True,
) -> ModulAjarRPP:
    extra_headers = {}
    if provider_name == "OpenRouter":
        extra_headers = {
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Guru AI MVP",
        }

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=90.0)

    kwargs = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.3,
    }
    if use_json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    if extra_headers:
        kwargs["extra_headers"] = extra_headers

    response = client.chat.completions.create(**kwargs)
    raw_content = response.choices[0].message.content or ""
    clean_json = _extract_clean_json(raw_content)
    parsed = json.loads(clean_json)
    normalized = _normalize_rpp_payload(parsed, user_config)
    return ModulAjarRPP.model_validate(normalized)


def _call_gemini(
    api_key: str,
    model_name: str,
    system_instruction: str,
    user_prompt: str,
    user_config: dict,
) -> ModulAjarRPP:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=ModulAjarRPP,
            temperature=0.3,
        ),
    )
    parsed = json.loads(response.text)
    normalized = _normalize_rpp_payload(parsed, user_config)
    return ModulAjarRPP.model_validate(normalized)


def _get_active_routes() -> list:
    """Menyusun urutan provider aktif berdasarkan API key yang diisi di file .env."""
    routes = []

    if config.demo_mode():
        # Mode uji lokal: tidak memanggil provider luar, hasil dibuat oleh demo_ai.
        routes.append({
            "provider": "Demo Lokal",
            "type": "demo",
            "base_url": "",
            "api_key": "demo",
            "model": "demo-ai",
            "use_json_mode": False,
        })
        return routes

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        groq_models = os.getenv(
            "GROQ_MODELS",
            "openai/gpt-oss-120b,qwen/qwen3.8-27b,openai/gpt-oss-20b",
        ).split(",")
        for model in groq_models:
            if model.strip():
                routes.append({
                    "provider": "Groq",
                    "type": "openai",
                    "base_url": "https://api.groq.com/openai/v1",
                    "api_key": groq_key,
                    "model": model.strip(),
                    "use_json_mode": True,
                })

    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if openrouter_key:
        or_models = os.getenv(
            "OPENROUTER_MODELS",
            "google/gemma-4-31b-it:free,nvidia/nemotron-3-ultra-550b-a55b:free,google/gemma-4-26b-a4b-it:free",
        ).split(",")
        for model in or_models:
            if model.strip():
                routes.append({
                    "provider": "OpenRouter",
                    "type": "openai",
                    "base_url": "https://openrouter.ai/api/v1",
                    "api_key": openrouter_key,
                    "model": model.strip(),
                    "use_json_mode": False,
                })

    deepseek_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if deepseek_key:
        routes.append({
            "provider": "DeepSeek",
            "type": "openai",
            "base_url": "https://api.deepseek.com",
            "api_key": deepseek_key,
            "model": os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip(),
            "use_json_mode": True,
        })

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        gemini_models = os.getenv(
            "GEMINI_MODELS",
            "gemini-3.8-flash,gemini-3.7-flash,gemini-3.5-flash,gemini-3.5-flash-lite",
        ).split(",")
        for model in gemini_models:
            if model.strip():
                routes.append({
                    "provider": "Gemini",
                    "type": "gemini",
                    "api_key": gemini_key,
                    "model": model.strip(),
                })

    return routes


RPP_SECTION_SPECS = {
    "tujuan_pembelajaran": {
        "label": "Tujuan Pembelajaran",
        "instruksi": (
            "Buat 3-4 tujuan pembelajaran terukur dengan kata kerja operasional. "
            "Format JSON: {\"nilai\": [\"tujuan 1\", \"tujuan 2\", ...]}."
        ),
    },
    "pertanyaan_pemantik": {
        "label": "Pertanyaan Pemantik",
        "instruksi": (
            "Buat 3 pertanyaan pemantik kontekstual yang memicu diskusi. "
            "Format JSON: {\"nilai\": [\"pertanyaan 1\", \"pertanyaan 2\", \"pertanyaan 3\"]}."
        ),
    },
    "ringkasan_materi": {
        "label": "Ringkasan Materi",
        "instruksi": (
            "Tulis ringkasan materi mendalam 2-3 paragraf yang bersumber dari modul. "
            "Format JSON: {\"nilai\": \"teks ringkasan\"}."
        ),
    },
    "tugas_lkpd": {
        "label": "Tugas LKPD",
        "instruksi": (
            "Buat 4-5 instruksi kerja atau soal praktik LKPD berdasarkan modul. "
            "Format JSON: {\"nilai\": [\"instruksi 1\", ...]}."
        ),
    },
    "glosarium": {
        "label": "Glosarium",
        "instruksi": (
            "Buat 4-6 istilah penting dari modul beserta definisinya. "
            "Format JSON: {\"nilai\": [{\"istilah\": \"...\", \"definisi\": \"...\"}]}."
        ),
    },
    "asesmen": {
        "label": "Asesmen dan Rubrik",
        "instruksi": (
            "Susun ulang asesmen diagnostik, formatif, sumatif, dan rubrik penilaian minimal 3 aspek. "
            "Format JSON: {\"nilai\": {\"diagnostik\": \"...\", \"formatif\": \"...\", \"sumatif\": \"...\", "
            "\"rubrik_penilaian\": [{\"aspek\": \"...\", \"sangat_baik\": \"...\", \"baik\": \"...\", "
            "\"cukup\": \"...\", \"perlu_bimbingan\": \"...\"}]}}."
        ),
    },
    "pengayaan_remedial": {
        "label": "Pengayaan dan Remedial",
        "instruksi": (
            "Susun ulang pengayaan dan remedial. "
            "Format JSON: {\"nilai\": {\"pengayaan\": \"...\", \"remedial\": \"...\"}}."
        ),
    },
    "refleksi": {
        "label": "Refleksi",
        "instruksi": (
            "Susun ulang 2-3 pertanyaan refleksi guru dan 2-3 pertanyaan refleksi siswa. "
            "Format JSON: {\"nilai\": {\"refleksi_guru\": [\"...\"], \"refleksi_siswa\": [\"...\"]}}."
        ),
    },
}


def _get_rpp_section_value(rpp_data: ModulAjarRPP, bagian: str):
    if bagian in ("tujuan_pembelajaran", "pertanyaan_pemantik"):
        return getattr(rpp_data.komponen_inti, bagian)
    if bagian in ("ringkasan_materi", "tugas_lkpd", "glosarium"):
        return getattr(rpp_data.lampiran, bagian)
    return getattr(rpp_data, bagian)


def _set_rpp_section_value(rpp_data: ModulAjarRPP, bagian: str, value: dict) -> ModulAjarRPP:
    data = rpp_data.model_dump()
    if bagian in ("tujuan_pembelajaran", "pertanyaan_pemantik"):
        data["komponen_inti"][bagian] = value
    elif bagian in ("ringkasan_materi", "tugas_lkpd", "glosarium"):
        data["lampiran"][bagian] = value
    else:
        data[bagian] = value
    return ModulAjarRPP.model_validate(data)


def _call_openai_json(
    provider_name: str,
    base_url: str,
    api_key: str,
    model_name: str,
    system_instruction: str,
    user_prompt: str,
    use_json_mode: bool = True,
) -> str:
    extra_headers = {}
    if provider_name == "OpenRouter":
        extra_headers = {"HTTP-Referer": "http://localhost:8000", "X-Title": "Guru AI MVP"}
    client = OpenAI(api_key=api_key, base_url=base_url, timeout=90.0)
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
    return response.choices[0].message.content or ""


def _call_gemini_json(
    api_key: str,
    model_name: str,
    system_instruction: str,
    user_prompt: str,
) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            temperature=0.35,
        ),
    )
    return response.text or ""


def regenerate_rpp_section(
    module_text: str,
    rpp_data: ModulAjarRPP,
    bagian: str,
    user_config: dict,
) -> Tuple[ModulAjarRPP, str]:
    """Menyusun ulang satu bagian RPP saja memakai AI, lalu menggabungkannya ke data lama."""
    bagian = bagian.strip().lower()
    if bagian not in RPP_SECTION_SPECS:
        raise ValueError(
            "Bagian tidak dikenal. Pilihan: " + ", ".join(RPP_SECTION_SPECS.keys())
        )

    routes = _get_active_routes()
    if not routes:
        raise EnvironmentError("Belum ada API key yang aktif di file .env.")

    spec = RPP_SECTION_SPECS[bagian]
    current_value = _get_rpp_section_value(rpp_data, bagian)
    if hasattr(current_value, "model_dump"):
        current_value = current_value.model_dump()
    elif isinstance(current_value, list) and current_value and hasattr(current_value[0], "model_dump"):
        current_value = [item.model_dump() for item in current_value]

    jenjang = _get_jenjang_guidance(rpp_data.identitas.fase_kelas)
    system_instruction = (
        "Anda adalah penyusun Modul Ajar / RPP Kurikulum Merdeka di Indonesia.\n"
        "Susun ulang HANYA bagian yang diminta berdasarkan teks modul referensi.\n"
        f"Panduan jenjang: {jenjang}\n"
        "Kembalikan HANYA satu objek JSON murni tanpa markdown.\n"
        f"{spec['instruksi']}"
    )
    user_prompt = (
        f"[KONTEKS RPP]\n"
        f"Mata Pelajaran: {rpp_data.identitas.mata_pelajaran}\n"
        f"Topik Materi: {rpp_data.identitas.topik_materi}\n"
        f"Fase / Kelas: {rpp_data.identitas.fase_kelas}\n"
        f"Model Pembelajaran: {rpp_data.identitas.model_pembelajaran}\n"
        f"[ISI SAAT INI untuk {spec['label']}]\n{json.dumps(current_value, ensure_ascii=False)}\n\n"
        f"[TEKS MODUL REFERENSI]\n{limit_module_text(module_text)}\n"
    )

    error_logs = []
    for route in routes:
        label = f"{route['provider']} ({route['model']})"
        print(f"[Regenerate {bagian}] Mencoba {label}...")
        try:
            if route["type"] == "demo":
                import demo_ai

                value = demo_ai.build_demo_rpp_section(module_text, rpp_data, bagian)
                updated = _set_rpp_section_value(rpp_data, bagian, value)
                print(f"[Regenerate {bagian}] BERHASIL menggunakan {label}")
                return updated, label
            if route["type"] == "openai":
                raw = _call_openai_json(
                    provider_name=route["provider"],
                    base_url=route["base_url"],
                    api_key=route["api_key"],
                    model_name=route["model"],
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    use_json_mode=route["use_json_mode"],
                )
            else:
                raw = _call_gemini_json(
                    api_key=route["api_key"],
                    model_name=route["model"],
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                )
            parsed = json.loads(_extract_clean_json(raw))
            if not isinstance(parsed, dict) or "nilai" not in parsed:
                raise ValueError("JSON tidak memiliki key 'nilai'.")
            updated = _set_rpp_section_value(rpp_data, bagian, parsed["nilai"])
            print(f"[Regenerate {bagian}] BERHASIL menggunakan {label}")
            return updated, label
        except ValidationError as ve:
            detail = "; ".join(
                f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in ve.errors()[:4]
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
        f"Semua provider/model gagal menyusun ulang bagian {bagian}:\n- " + "\n- ".join(error_logs)
    )


def generate_rpp_from_module(
    module_text: str, user_config: dict
) -> Tuple[ModulAjarRPP, str]:
    routes = _get_active_routes()
    if not routes:
        raise EnvironmentError(
            "Belum ada API key yang terisi di file .env. "
            "Isi minimal salah satu: GROQ_API_KEY, OPENROUTER_API_KEY, DEEPSEEK_API_KEY, atau GEMINI_API_KEY, "
            "atau aktifkan DEMO_MODE=true untuk uji lokal tanpa API key."
        )

    system_instruction, user_prompt = _build_prompts(module_text, user_config)
    error_logs = []

    for route in routes:
        label = f"{route['provider']} ({route['model']})"
        print(f"Mencoba {label}...")
        try:
            if route["type"] == "demo":
                import demo_ai

                result = demo_ai.build_demo_rpp(module_text, user_config)
            elif route["type"] == "openai":
                result = _call_openai_compatible(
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
                result = _call_gemini(
                    api_key=route["api_key"],
                    model_name=route["model"],
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    user_config=user_config,
                )

            print(f"BERHASIL generate menggunakan {label}")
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
        "Semua provider/model gagal merespons:\n- " + "\n- ".join(error_logs)
    )
