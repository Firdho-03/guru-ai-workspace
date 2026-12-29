import json
import time
from typing import Any, Tuple
from openai import OpenAI
from pydantic import ValidationError

from ai_generator import (
    _extract_clean_json,
    _get_active_routes,
    _get_jenjang_guidance,
    _to_list_str,
    _to_str,
    limit_module_text,
)
from ppt_schemas import DeckPresentasi

PPT_JSON_TEMPLATE = """{
  "judul_presentasi": "Judul Utama Materi yang Jelas dan Menarik",
  "subjudul": "Subjudul singkat konteks pembelajaran",
  "mata_pelajaran": "Nama Mata Pelajaran (deteksi akurat dari modul jika kosong)",
  "fase_kelas": "Fase / Kelas",
  "satuan_pendidikan": "Nama Sekolah",
  "nama_penyusun": "Nama Guru",
  "tahun_pelajaran": "2026/2027",
  "tema_warna": "navy",
  "slides": [
    {
      "nomor": 1,
      "tipe": "tujuan",
      "judul": "Tujuan Pembelajaran & Pertanyaan Pemantik",
      "poin": [
        "Poin singkat padat (maks 12-18 kata per poin)",
        "Poin kedua..."
      ],
      "kotak_sorotan": "Pertanyaan pemantik atau ide utama yang memicu rasa ingin tahu siswa",
      "catatan_guru": "Panduan singkat apa yang perlu diucapkan atau ditekankan guru saat slide ini tampil"
    }
  ]
}"""

VALID_SLIDE_TYPES = {"tujuan", "pemantik", "materi", "contoh", "aktivitas", "ringkasan"}


def _normalize_ppt_payload(data: Any, user_config: dict) -> dict:
    if not isinstance(data, dict):
        raise ValueError("Output JSON bukan objek dictionary.")

    if "slides" not in data and len(data) == 1:
        only_val = next(iter(data.values()))
        if isinstance(only_val, dict):
            data = only_val

    data["judul_presentasi"] = _to_str(data.get("judul_presentasi"), "Materi Pembelajaran")
    data["subjudul"] = _to_str(data.get("subjudul"), "Bahan Tayang Kurikulum Merdeka")
    data["mata_pelajaran"] = (
        user_config.get("mata_pelajaran")
        or _to_str(data.get("mata_pelajaran"), "Mata Pelajaran")
    )
    data["fase_kelas"] = user_config.get("fase_kelas", "Fase E / Kelas X")
    data["satuan_pendidikan"] = user_config.get("satuan_pendidikan", "-")
    data["nama_penyusun"] = user_config.get("nama_penyusun", "-")
    data["tahun_pelajaran"] = user_config.get("tahun_pelajaran", "2026/2027")
    data["tema_warna"] = user_config.get("tema_warna", "navy")

    raw_slides = data.get("slides") or []
    clean_slides = []
    if isinstance(raw_slides, list):
        for idx, item in enumerate(raw_slides, start=1):
            if not isinstance(item, dict):
                continue
            tipe = _to_str(item.get("tipe"), "materi").lower()
            if tipe not in VALID_SLIDE_TYPES:
                tipe = "materi"

            poin = _to_list_str(item.get("poin"))
            if not poin:
                fallback_text = _to_str(item.get("isi") or item.get("konten"))
                poin = [fallback_text] if fallback_text else ["Poin materi utama."]

            clean_slides.append({
                "nomor": idx,
                "tipe": tipe,
                "judul": _to_str(item.get("judul"), f"Bagian {idx}"),
                "poin": poin[:6],
                "kotak_sorotan": _to_str(item.get("kotak_sorotan"), ""),
                "catatan_guru": _to_str(item.get("catatan_guru"), ""),
            })

    data["slides"] = clean_slides
    return data


def _build_ppt_prompts(module_text: str, user_config: dict) -> Tuple[str, str]:
    module_text = limit_module_text(module_text)
    jumlah_slide = int(user_config.get("jumlah_slide", 8))
    # 1 slide dipakai untuk cover otomatis oleh exporter, jadi AI membuat (jumlah_slide - 1) slide isi
    isi_slides = max(4, min(15, jumlah_slide - 1))

    jenjang = _get_jenjang_guidance(user_config.get("fase_kelas", ""))
    system_instruction = (
        "Anda adalah perancang media presentasi pembelajaran profesional untuk guru Kurikulum Merdeka di Indonesia.\n"
        "ATURAN WAJIB:\n"
        "1. Seluruh isi slide, contoh, aktivitas/kuis, dan catatan guru WAJIB bersumber strictly dari teks modul referensi.\n"
        f"2. Buat TEPAT {isi_slides} objek di dalam array `slides` dengan alur pedagogis yang rapi: "
        "Slide 1 tipe 'tujuan' (tujuan pembelajaran & pemantik), slide tengah bertipe 'materi'/'contoh' (pembahasan bertahap), "
        "slide menjelang akhir bertipe 'aktivitas' (diskusi atau kuis cepat 2-3 pertanyaan singkat), dan slide terakhir bertipe 'ringkasan'.\n"
        "3. PRINSIP DESAIN SLIDE: Tulis setiap poin ringkas, padat, dan mudah dibaca di proyektor (maksimal 12–18 kata per poin, 3–5 poin per slide). JANGAN menulis paragraf panjang di `poin`.\n"
        "4. Taruh penjelasan lebih lisan/detail untuk guru di field `catatan_guru` (Speaker Notes).\n"
        "5. Gunakan `kotak_sorotan` untuk menampilkan 1 definisi kunci, contoh konkret dari modul, atau takeaway penting.\n"
        f"6. PENYESUAIAN JENJANG ({user_config.get('fase_kelas', '-')}): {jenjang}\n"
        "7. Kembalikan HANYA 1 objek JSON murni dengan NAMA KEY PERSIS SAMA seperti struktur berikut (tanpa markdown):\n"
        f"{PPT_JSON_TEMPLATE}"
    )

    user_prompt = f"""
Susun rancangan dek presentasi PowerPoint siap tayang dalam format JSON berdasarkan parameter dan modul berikut.

[PARAMETER PRESENTASI]
- Satuan Pendidikan: {user_config['satuan_pendidikan']}
- Nama Penyusun: {user_config['nama_penyusun']}
- Tahun Pelajaran: {user_config['tahun_pelajaran']}
- Mata Pelajaran: {user_config.get('mata_pelajaran') or 'Otomatis (deteksi dari modul)'}
- Topik / Fokus Materi: {user_config.get('topik_materi') or 'Otomatis (deteksi dari modul)'}
- Fase / Kelas: {user_config['fase_kelas']}
- Gaya Penyampaian: {user_config['gaya_penyampaian']}
- Jumlah Slide Isi (di luar cover): {isi_slides} slide

[TEKS MODUL REFERENSI]
{module_text}
"""
    return system_instruction, user_prompt


def _call_openai_ppt(
    provider_name: str,
    base_url: str,
    api_key: str,
    model_name: str,
    system_instruction: str,
    user_prompt: str,
    user_config: dict,
    use_json_mode: bool = True,
) -> DeckPresentasi:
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
    normalized = _normalize_ppt_payload(parsed, user_config)
    return DeckPresentasi.model_validate(normalized)


def _call_gemini_ppt(
    api_key: str,
    model_name: str,
    system_instruction: str,
    user_prompt: str,
    user_config: dict,
) -> DeckPresentasi:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=DeckPresentasi,
            temperature=0.35,
        ),
    )
    parsed = json.loads(response.text)
    normalized = _normalize_ppt_payload(parsed, user_config)
    return DeckPresentasi.model_validate(normalized)


def generate_ppt_from_module(
    module_text: str, user_config: dict
) -> Tuple[DeckPresentasi, str]:
    routes = _get_active_routes()
    if not routes:
        raise EnvironmentError("Belum ada API key yang aktif di file .env. Atau aktifkan DEMO_MODE=true untuk uji lokal.")

    system_instruction, user_prompt = _build_ppt_prompts(module_text, user_config)
    error_logs = []

    for route in routes:
        label = f"{route['provider']} ({route['model']})"
        print(f"[PPT] Mencoba {label}...")
        try:
            if route["type"] == "demo":
                import demo_ai

                result = demo_ai.build_demo_ppt(module_text, user_config)
            elif route["type"] == "openai":
                result = _call_openai_ppt(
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
                result = _call_gemini_ppt(
                    api_key=route["api_key"],
                    model_name=route["model"],
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    user_config=user_config,
                )

            if not result.slides:
                raise ValueError("AI mengembalikan 0 slide.")

            print(f"[PPT] BERHASIL generate menggunakan {label}")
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
        "Semua provider/model gagal menyusun PPT:\n- " + "\n- ".join(error_logs)
    )
