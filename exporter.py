import base64
import html
import os
import re
from typing import Optional, Tuple

import pymupdf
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
) -> Tuple[str, str, str]:
    """Menghasilkan triple path unik (json_path, docx_path, pdf_path) anti-overwrite."""
    os.makedirs(output_dir, exist_ok=True)

    if custom_name and custom_name.strip():
        base_name = sanitize_filename(custom_name)
    else:
        auto_title = f"RPP_{rpp_data.identitas.mata_pelajaran}_{rpp_data.identitas.topik_materi}"
        base_name = sanitize_filename(auto_title)

    candidate = base_name
    counter = 2
    while any(
        os.path.exists(os.path.join(output_dir, f"{candidate}{ext}"))
        for ext in (".json", ".docx", ".pdf")
    ):
        candidate = f"{base_name}_{counter}"
        counter += 1

    json_path = os.path.join(output_dir, f"{candidate}.json")
    docx_path = os.path.join(output_dir, f"{candidate}.docx")
    pdf_path = os.path.join(output_dir, f"{candidate}.pdf")
    return json_path, docx_path, pdf_path


def _load_logo(doc: DocxTemplate, path: str, width_mm: int = 20):
    if path and os.path.isfile(path):
        try:
            return InlineImage(doc, path, width=Mm(width_mm))
        except Exception as e:
            print(f"  [Peringatan] Gagal memuat logo '{path}': {e}")
    return ""


def _kop_context(rpp_data: ModulAjarRPP, kop_config: Optional[dict]) -> dict:
    kop_src = kop_config or {}
    gaya = (kop_src.get("gaya_kop") or "formal").strip().lower()
    ringkas = gaya == "ringkas"
    return {
        "gaya_kop": "ringkas" if ringkas else "formal",
        "instansi": "" if ringkas else kop_src.get("instansi", ""),
        "nama_sekolah": kop_src.get("nama_sekolah") or rpp_data.identitas.satuan_pendidikan.upper(),
        "alamat": "" if ringkas else kop_src.get("alamat", ""),
        "kontak": "" if ringkas else kop_src.get("kontak", ""),
        "logo_kiri": kop_src.get("logo_kiri", ""),
        "logo_kanan": kop_src.get("logo_kanan", ""),
    }


def export_rpp_to_docx(
    rpp_data: ModulAjarRPP,
    template_path: str = "templates/template_rpp.docx",
    output_path: str = "output/hasil_rpp.docx",
    kop_config: Optional[dict] = None,
):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc = DocxTemplate(template_path)

    kop = _kop_context(rpp_data, kop_config)
    context = rpp_data.model_dump()
    context["kop"] = {
        "instansi": kop["instansi"],
        "nama_sekolah": kop["nama_sekolah"],
        "alamat": kop["alamat"],
        "kontak": kop["kontak"],
        "logo_kiri": _load_logo(doc, kop["logo_kiri"]),
        "logo_kanan": _load_logo(doc, kop["logo_kanan"]),
    }

    # autoescape=True mencegah karakter seperti '&' atau '<' hilang/rusak di XML Word
    doc.render(context, autoescape=True)
    doc.save(output_path)
    print(f"File Word siap cetak tersimpan di: {output_path}")


# ==================== EKSPOR PDF (PyMuPDF Story) ====================

RPP_PDF_CSS = """
@page { size: A4; margin: 2cm; }
body { font-family: sans-serif; font-size: 10pt; color: #222; line-height: 1.35; }
h1 { font-size: 13pt; text-align: center; color: #1B365D; margin: 8px 0 2px 0; }
h2 { font-size: 11pt; color: #1B365D; margin: 14px 0 4px 0; border-bottom: 1px solid #1B365D; }
p { margin: 3px 0; }
ul, ol { margin: 3px 0 3px 16px; padding: 0; }
li { margin: 2px 0; }
table.kop { width: 100%; border-bottom: 2px solid #1B365D; margin-bottom: 10px; }
table.kop td { vertical-align: middle; padding: 2px 4px; }
table.kop td.logo { width: 60px; text-align: center; }
td.kop-mid { text-align: center; }
div.instansi { font-size: 10pt; font-weight: bold; }
div.sekolah { font-size: 14pt; font-weight: bold; color: #1B365D; }
div.kop-kecil { font-size: 8.5pt; }
table.data { width: 100%; border-collapse: collapse; margin: 6px 0; }
table.data th, table.data td { border: 1px solid #9AA5B1; padding: 4px 6px; font-size: 9pt; vertical-align: top; text-align: left; }
table.data th { background-color: #EEF2F7; font-weight: bold; }
table.ttd { width: 100%; margin-top: 18px; }
table.ttd td { width: 50%; text-align: center; font-size: 10pt; vertical-align: top; }
div.kosong { height: 46px; }
"""


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


def _ul(items) -> str:
    rows = "".join(f"<li>{_esc(item)}</li>" for item in (items or []) if str(item).strip())
    return f"<ul>{rows}</ul>" if rows else "<p>-</p>"


def _logo_data_uri(path: str) -> str:
    if not path or not os.path.isfile(path):
        return ""
    try:
        with open(path, "rb") as f:
            raw = f.read()
        mime = "image/png" if raw.startswith(b"\x89PNG") else "image/jpeg"
        return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    except OSError:
        return ""


def _kop_html(kop: dict) -> str:
    logo_kiri = _logo_data_uri(kop.get("logo_kiri", ""))
    logo_kanan = _logo_data_uri(kop.get("logo_kanan", ""))
    img_kiri = f"<img src='{logo_kiri}' width='46'/>" if logo_kiri else ""
    img_kanan = f"<img src='{logo_kanan}' width='46'/>" if logo_kanan else ""
    lines = []
    if kop.get("instansi"):
        lines.append(f"<div class='instansi'>{_esc(kop['instansi'])}</div>")
    lines.append(f"<div class='sekolah'>{_esc(kop['nama_sekolah'])}</div>")
    if kop.get("alamat"):
        lines.append(f"<div class='kop-kecil'>{_esc(kop['alamat'])}</div>")
    if kop.get("kontak"):
        lines.append(f"<div class='kop-kecil'>{_esc(kop['kontak'])}</div>")
    return (
        "<table class='kop'><tr>"
        f"<td class='logo'>{img_kiri}</td>"
        f"<td class='kop-mid'>{''.join(lines)}</td>"
        f"<td class='logo'>{img_kanan}</td>"
        "</tr></table>"
    )


def render_rpp_html(rpp_data: ModulAjarRPP, kop_config: Optional[dict] = None) -> str:
    """Menyusun HTML RPP lengkap untuk dirender menjadi PDF."""
    idn = rpp_data.identitas
    ki = rpp_data.komponen_inti
    kp = rpp_data.kegiatan_pembelajaran
    ases = rpp_data.asesmen
    pr = rpp_data.pengayaan_remedial
    ref = rpp_data.refleksi
    lam = rpp_data.lampiran
    ttd = rpp_data.penandatangan
    kop = _kop_context(rpp_data, kop_config)

    identitas_rows = [
        ("Mata Pelajaran", idn.mata_pelajaran, "Fase / Kelas", idn.fase_kelas),
        ("Topik Materi", idn.topik_materi, "Alokasi Waktu", idn.alokasi_waktu),
        ("Model Pembelajaran", idn.model_pembelajaran, "Target Peserta Didik", idn.target_peserta_didik),
        ("Nama Penyusun", idn.nama_penyusun, "NIP Penyusun", ttd.nip_penyusun),
        ("Satuan Pendidikan", idn.satuan_pendidikan, "Tahun Pelajaran", idn.tahun_pelajaran),
    ]
    identitas_html = "".join(
        f"<tr><th>{_esc(a)}</th><td>{_esc(b)}</td><th>{_esc(c)}</th><td>{_esc(d)}</td></tr>"
        for a, b, c, d in identitas_rows
    )

    def langkah_sel(items) -> str:
        rows = "".join(f"{_esc(x)}<br/>" for x in (items or []) if str(x).strip())
        return rows.rstrip("<br/>") or "-"

    kegiatan_rows = [
        (
            "Pendahuluan",
            f"{kp.pendahuluan.durasi_menit} menit",
            langkah_sel(kp.pendahuluan.langkah),
            "-",
        )
    ]
    for s in kp.inti.sintaks:
        kegiatan_rows.append(
            (s.tahap, f"{s.durasi_menit} menit", _esc(s.aktivitas_guru), _esc(s.aktivitas_siswa))
        )
    kegiatan_rows.append(
        (
            "Penutup",
            f"{kp.penutup.durasi_menit} menit",
            langkah_sel(kp.penutup.langkah),
            "-",
        )
    )
    kegiatan_html = "".join(
        f"<tr><td>{_esc(tahap)}</td><td>{_esc(durasi)}</td><td>{guru}</td><td>{siswa}</td></tr>"
        for tahap, durasi, guru, siswa in kegiatan_rows
    )

    rubrik_html = "".join(
        "<tr>"
        f"<td>{_esc(r.aspek)}</td><td>{_esc(r.sangat_baik)}</td><td>{_esc(r.baik)}</td>"
        f"<td>{_esc(r.cukup)}</td><td>{_esc(r.perlu_bimbingan)}</td>"
        "</tr>"
        for r in ases.rubrik_penilaian
    )

    glosarium_html = "".join(
        f"<tr><td>{_esc(g.istilah)}</td><td>{_esc(g.definisi)}</td></tr>"
        for g in lam.glosarium
    )

    return f"""
<html><head><meta charset="utf-8"/><style>{RPP_PDF_CSS}</style></head>
<body>
{_kop_html(kop)}
<h1>MODUL AJAR / RENCANA PELAKSANAAN PEMBELAJARAN (RPP)</h1>
<p style="text-align:center; margin-bottom:8px;"><b>{_esc(idn.topik_materi)}</b></p>

<table class="data">{identitas_html}</table>

<h2>A. Kompetensi Awal, Profil Pelajar Pancasila, dan Sarana Prasarana</h2>
<p><b>Kompetensi Awal:</b> {_esc(idn.kompetensi_awal)}</p>
<p><b>Profil Pelajar Pancasila:</b></p>{_ul(idn.profil_pelajar_pancasila)}
<p><b>Sarana dan Prasarana:</b></p>{_ul(idn.sarana_prasarana)}

<h2>B. Komponen Inti</h2>
<p><b>Capaian Pembelajaran:</b> {_esc(ki.capaian_pembelajaran)}</p>
<p><b>Tujuan Pembelajaran:</b></p>{_ul(ki.tujuan_pembelajaran)}
<p><b>Pemahaman Bermakna:</b> {_esc(ki.pemahaman_bermakna)}</p>
<p><b>Pertanyaan Pemantik:</b></p>{_ul(ki.pertanyaan_pemantik)}

<h2>C. Kegiatan Pembelajaran</h2>
<table class="data">
<tr><th style="width:16%;">Tahap</th><th style="width:12%;">Durasi</th><th>Aktivitas Guru</th><th>Aktivitas Siswa</th></tr>
{kegiatan_html}
</table>

<h2>D. Asesmen</h2>
<p><b>Diagnostik:</b> {_esc(ases.diagnostik)}</p>
<p><b>Formatif:</b> {_esc(ases.formatif)}</p>
<p><b>Sumatif:</b> {_esc(ases.sumatif)}</p>
<p><b>Rubrik Penilaian (KKTP):</b></p>
<table class="data">
<tr><th style="width:18%;">Aspek</th><th>Sangat Baik (4)</th><th>Baik (3)</th><th>Cukup (2)</th><th>Perlu Bimbingan (1)</th></tr>
{rubrik_html}
</table>

<h2>E. Pengayaan dan Remedial</h2>
<p><b>Pengayaan:</b> {_esc(pr.pengayaan)}</p>
<p><b>Remedial:</b> {_esc(pr.remedial)}</p>

<h2>F. Refleksi</h2>
<p><b>Refleksi Guru:</b></p>{_ul(ref.refleksi_guru)}
<p><b>Refleksi Siswa:</b></p>{_ul(ref.refleksi_siswa)}

<h2>G. Lampiran</h2>
<p><b>Ringkasan Materi:</b></p>
<p>{_esc(lam.ringkasan_materi)}</p>
<p><b>Tugas / LKPD:</b></p>{_ul(lam.tugas_lkpd)}
<p><b>Glosarium:</b></p>
<table class="data"><tr><th style="width:24%;">Istilah</th><th>Definisi</th></tr>{glosarium_html}</table>

<h2>H. Penandatangan</h2>
<table class="ttd"><tr>
<td>Mengetahui,<br/>Kepala {_esc(idn.satuan_pendidikan)}<div class="kosong"></div>
{_esc(ttd.nama_kepala_sekolah)}<br/>NIP. {_esc(ttd.nip_kepala_sekolah)}</td>
<td>{_esc(ttd.kota_tanggal)}<br/>Guru Mata Pelajaran,<div class="kosong"></div>
{_esc(idn.nama_penyusun)}<br/>NIP. {_esc(ttd.nip_penyusun)}</td>
</tr></table>
</body></html>
"""


def export_rpp_to_pdf(
    rpp_data: ModulAjarRPP,
    output_path: str = "output/hasil_rpp.pdf",
    kop_config: Optional[dict] = None,
):
    """Mengekspor RPP menjadi PDF siap cetak memakai PyMuPDF Story."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    html_doc = render_rpp_html(rpp_data, kop_config)
    story = pymupdf.Story(html=html_doc)
    writer = pymupdf.DocumentWriter(output_path)
    mediabox = pymupdf.paper_rect("a4")
    margin = 48
    where = mediabox + (margin, margin, -margin, -margin)

    more = 1
    pages = 0
    while more and pages < 100:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
        pages += 1
    writer.close()
    print(f"File PDF RPP siap cetak tersimpan di: {output_path}")
