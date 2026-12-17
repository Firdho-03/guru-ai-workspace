import os
import re
from typing import Optional, Tuple
from docx.shared import Mm
from docxtpl import DocxTemplate, InlineImage
from schemas import ModulAjarRPP


def sanitize_filename(name: str, max_length: int = 80) -> str:
    """Membersihkan karakter ilegal Windows agar nama file selalu aman."""
    cleaned = re.sub(r'[\\/*?:"<>|]+', "", name).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("._")
    if not cleaned:
        return "RPP_Modul_Ajar"
    return cleaned[:max_length]


def resolve_unique_output_paths(
    output_dir: str,
    custom_name: Optional[str],
    rpp_data: ModulAjarRPP,
) -> Tuple[str, str]:
    """Menghasilkan pasangan path (json_path, docx_path) unik (anti-overwrite)."""
    os.makedirs(output_dir, exist_ok=True)

    if custom_name and custom_name.strip():
        base_name = sanitize_filename(custom_name)
    else:
        auto_title = f"RPP_{rpp_data.identitas.mata_pelajaran}_{rpp_data.identitas.topik_materi}"
        base_name = sanitize_filename(auto_title)

    candidate = base_name
    counter = 2
    while (
        os.path.exists(os.path.join(output_dir, f"{candidate}.docx"))
        or os.path.exists(os.path.join(output_dir, f"{candidate}.json"))
    ):
        candidate = f"{base_name}_{counter}"
        counter += 1

    json_path = os.path.join(output_dir, f"{candidate}.json")
    docx_path = os.path.join(output_dir, f"{candidate}.docx")
    return json_path, docx_path


def _load_logo(doc: DocxTemplate, path: str, width_mm: int = 20):
    if path and os.path.isfile(path):
        try:
            return InlineImage(doc, path, width=Mm(width_mm))
        except Exception as e:
            print(f"  [Peringatan] Gagal memuat logo '{path}': {e}")
    return ""


def export_rpp_to_docx(
    rpp_data: ModulAjarRPP,
    template_path: str = "templates/template_rpp.docx",
    output_path: str = "output/hasil_rpp.docx",
    kop_config: Optional[dict] = None,
):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc = DocxTemplate(template_path)

    kop_src = kop_config or {}
    context = rpp_data.model_dump()
    context["kop"] = {
        "instansi": kop_src.get("instansi", ""),
        "nama_sekolah": kop_src.get("nama_sekolah") or rpp_data.identitas.satuan_pendidikan.upper(),
        "alamat": kop_src.get("alamat", ""),
        "kontak": kop_src.get("kontak", ""),
        "logo_kiri": _load_logo(doc, kop_src.get("logo_kiri", "")),
        "logo_kanan": _load_logo(doc, kop_src.get("logo_kanan", "")),
    }

    # autoescape=True mencegah karakter seperti '&' atau '<' hilang/rusak di XML Word
    doc.render(context, autoescape=True)
    doc.save(output_path)
    print(f"File Word siap cetak tersimpan di: {output_path}")