"""Ekspor dokumen perencanaan semester (ATP, Prota, Promes) dan rapor ke DOCX/PDF/XLSX."""
import html as html_lib
import os

import pymupdf
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from exporter import sanitize_filename

HEADER_FILL = PatternFill("solid", fgColor="1B365D")
HEADER_FONT = Font(bold=True, color="FFFFFF")


def _unique_paths(output_dir: str, base: str, extensions: tuple):
    os.makedirs(output_dir, exist_ok=True)
    candidate = base
    counter = 2
    while any(os.path.exists(os.path.join(output_dir, f"{candidate}{ext}")) for ext in extensions):
        candidate = f"{base}_{counter}"
        counter += 1
    return {ext: os.path.join(output_dir, f"{candidate}{ext}") for ext in extensions}


def resolve_plan_paths(output_dir: str, kind: str, mapel: str, fase: str, semester: int, custom_name: str = ""):
    base = sanitize_filename(
        custom_name.strip() or f"{kind}_{mapel or 'Mapel'}_{fase or 'Kelas'}_Semester_{semester}"
    )
    paths = _unique_paths(output_dir, base, (".json", ".docx", ".xlsx"))
    return paths[".json"], paths[".docx"], paths[".xlsx"]


def resolve_rapor_paths(output_dir: str, kelas: str, semester: int, custom_name: str = ""):
    base = sanitize_filename(custom_name.strip() or f"Rapor_{kelas or 'Kelas'}_Semester_{semester}")
    paths = _unique_paths(output_dir, base, (".json", ".zip", ".xlsx"))
    return paths[".json"], paths[".zip"], paths[".xlsx"]


def _new_document(profile: dict, judul: str, subjudul: str) -> Document:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(10)
    for section in doc.sections:
        section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Pt(40)

    if profile.get("satuan_pendidikan"):
        p = doc.add_paragraph(profile["satuan_pendidikan"].upper())
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in p.runs:
            run.bold = True
            run.font.size = Pt(13)
    p = doc.add_paragraph(judul)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in p.runs:
        run.bold = True
        run.font.size = Pt(12)
    p = doc.add_paragraph(subjudul)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in p.runs:
        run.font.size = Pt(9)
    return doc


def _add_identitas(doc: Document, data: dict):
    ident = data.get("identitas", {})
    rows = [
        ("Mata Pelajaran", ident.get("mata_pelajaran", ""), "Fase / Kelas", ident.get("fase_kelas", "")),
        ("Semester", "Ganjil" if int(ident.get("semester", 1)) == 1 else "Genap", "Tahun Pelajaran", ident.get("tahun_pelajaran", "")),
        ("Nama Penyusun", data.get("nama_penyusun", ""), "Satuan Pendidikan", data.get("satuan_pendidikan", "")),
    ]
    table = doc.add_table(rows=0, cols=4)
    table.style = "Table Grid"
    for a, b, c, d in rows:
        cells = table.add_row().cells
        cells[0].text, cells[1].text, cells[2].text, cells[3].text = str(a), str(b), str(c), str(d)
        for idx in (0, 2):
            for run in cells[idx].paragraphs[0].runs:
                run.bold = True


def _add_table(doc: Document, headers: list, rows: list):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = str(h)
        for run in cell.paragraphs[0].runs:
            run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = str(value if value is not None else "")
    return table


def _add_signature(doc: Document, data: dict):
    doc.add_paragraph("")
    table = doc.add_table(rows=1, cols=2)
    left, right = table.rows[0].cells
    left.text = f"Mengetahui,\nKepala Sekolah\n\n\n{data.get('kepala_sekolah') or '........................................'}"
    right.text = f"{data.get('kota_tanggal', '')}\nGuru Mata Pelajaran\n\n\n{data.get('nama_penyusun') or '........................................'}"
    return table


def export_atp_docx(data: dict, profile: dict, output_path: str):
    ident = data["identitas"]
    doc = _new_document(
        profile,
        "ALUR TUJUAN PEMBELAJARAN (ATP)",
        f"{ident.get('mata_pelajaran', '')} · {ident.get('fase_kelas', '')} · Semester {ident.get('semester', '')}",
    )
    _add_identitas(doc, {**data, **profile})
    doc.add_paragraph("")
    rows = []
    for item in data.get("atp", []):
        rows.append(
            [
                item["no"],
                item["elemen"],
                item["capaian_pembelajaran"],
                "\n".join(f"- {tp}" for tp in item.get("tujuan_pembelajaran", [])),
                item["materi"],
                f"{item['alokasi_jp']} JP",
                item.get("asesmen", ""),
            ]
        )
    _add_table(
        doc,
        ["No", "Elemen", "Capaian Pembelajaran", "Tujuan Pembelajaran", "Materi", "Alokasi", "Asesmen"],
        rows,
    )
    _add_signature(doc, {**data, **profile})
    doc.save(output_path)


def export_prota_docx(data: dict, profile: dict, output_path: str):
    ident = data["identitas"]
    doc = _new_document(
        profile,
        "PROGRAM TAHUNAN (PROTA)",
        f"{ident.get('mata_pelajaran', '')} · {ident.get('fase_kelas', '')} · Tahun Pelajaran {ident.get('tahun_pelajaran', '')}",
    )
    _add_identitas(doc, {**data, **profile})
    doc.add_paragraph("")
    rows = [[p["no"], p["materi"], p["semester"], f"{p['alokasi_jp']} JP", p.get("keterangan", "")] for p in data.get("prota", [])]
    _add_table(doc, ["No", "Materi / Topik", "Semester", "Alokasi", "Keterangan"], rows)
    doc.add_paragraph(f"Total alokasi waktu: {ident.get('total_jp', 0)} JP")
    _add_signature(doc, {**data, **profile})
    doc.save(output_path)


def export_promes_docx(data: dict, profile: dict, output_path: str):
    ident = data["identitas"]
    doc = _new_document(
        profile,
        "PROGRAM SEMESTER (PROMES)",
        f"{ident.get('mata_pelajaran', '')} · {ident.get('fase_kelas', '')} · Semester {ident.get('semester', '')} · {ident.get('tahun_pelajaran', '')}",
    )
    _add_identitas(doc, {**data, **profile})
    doc.add_paragraph("")
    rows = [
        [p["minggu_ke"], p.get("tanggal_mulai", ""), p.get("tanggal_selesai", ""), p["materi"], p.get("kegiatan", "")]
        for p in data.get("promes", [])
    ]
    _add_table(doc, ["Minggu Ke", "Tanggal Mulai", "Tanggal Selesai", "Materi", "Kegiatan / Asesmen"], rows)
    doc.add_paragraph(f"Jumlah minggu efektif: {ident.get('jumlah_minggu_efektif', 0)}")
    _add_signature(doc, {**data, **profile})
    doc.save(output_path)


def _write_sheet(ws, headers: list, rows: list):
    ws.append(headers)
    for cell in ws[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    for row in rows:
        ws.append(row)
    for column in ws.columns:
        max_len = max(len(str(c.value or "")) for c in column)
        ws.column_dimensions[column[0].column_letter].width = min(60, max(12, max_len + 2))


def export_plan_xlsx(data: dict, kind: str, output_path: str):
    """kind: 'atp', 'prota', atau 'promes'."""
    wb = Workbook()
    ws = wb.active
    if kind == "atp":
        ws.title = "ATP"
        rows = [
            [item["no"], item["elemen"], item["capaian_pembelajaran"],
             "\n".join(item.get("tujuan_pembelajaran", [])), item["materi"], item["alokasi_jp"], item.get("asesmen", "")]
            for item in data.get("atp", [])
        ]
        _write_sheet(ws, ["No", "Elemen", "Capaian Pembelajaran", "Tujuan Pembelajaran", "Materi", "Alokasi JP", "Asesmen"], rows)
    elif kind == "prota":
        ws.title = "Prota"
        rows = [[p["no"], p["materi"], p["semester"], p["alokasi_jp"], p.get("keterangan", "")] for p in data.get("prota", [])]
        _write_sheet(ws, ["No", "Materi / Topik", "Semester", "Alokasi JP", "Keterangan"], rows)
    else:
        ws.title = "Promes"
        rows = [
            [p["minggu_ke"], p.get("tanggal_mulai", ""), p.get("tanggal_selesai", ""), p["materi"], p.get("kegiatan", "")]
            for p in data.get("promes", [])
        ]
        _write_sheet(ws, ["Minggu Ke", "Tanggal Mulai", "Tanggal Selesai", "Materi", "Kegiatan / Asesmen"], rows)
    wb.save(output_path)


def export_rapor_docx(rapor_siswa: dict, output_path: str):
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(10)
    for section in doc.sections:
        section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Pt(40)

    p = doc.add_paragraph(rapor_siswa.get("sekolah", "").upper())
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in p.runs:
        run.bold = True
        run.font.size = Pt(13)
    p = doc.add_paragraph("LAPORAN HASIL BELAJAR (RAPOR)")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in p.runs:
        run.bold = True
        run.font.size = Pt(12)
    p = doc.add_paragraph(
        f"Semester {rapor_siswa.get('semester')} · Tahun Pelajaran {rapor_siswa.get('tahun_pelajaran', '')}"
    )
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    ident = [
        ("Nama Siswa", rapor_siswa.get("nama", ""), "NIS", rapor_siswa.get("nis", "")),
        ("Kelas", rapor_siswa.get("kelas", ""), "Wali Kelas", rapor_siswa.get("wali_kelas", "")),
    ]
    table = doc.add_table(rows=0, cols=4)
    table.style = "Table Grid"
    for a, b, c, d in ident:
        cells = table.add_row().cells
        cells[0].text, cells[1].text, cells[2].text, cells[3].text = str(a), str(b), str(c), str(d)

    doc.add_paragraph("")
    doc.add_paragraph("A. Nilai Mata Pelajaran").runs[0].bold = True
    rows = []
    for m in rapor_siswa.get("nilai", []):
        detail = ", ".join(f"{n['jenis']}: {n['nilai']:g}" for n in m.get("nilai", []))
        rows.append([m["mata_pelajaran"], detail, m["rata_rata"], m["predikat"], "Tuntas" if m["tuntas"] else "Remedial"])
    _add_table(doc, ["Mata Pelajaran", "Rincian Nilai", "Rata-rata", "Predikat", "Ketuntasan"], rows)

    doc.add_paragraph("")
    doc.add_paragraph("B. Ketidakhadiran").runs[0].bold = True
    absen = rapor_siswa.get("absensi", {})
    _add_table(
        doc,
        ["Hadir", "Sakit", "Izin", "Alfa", "Persentase Kehadiran"],
        [[absen.get("hadir", 0), absen.get("sakit", 0), absen.get("izin", 0), absen.get("alfa", 0),
          f"{absen.get('persen_hadir', 0)}%"]],
    )

    doc.add_paragraph("")
    doc.add_paragraph(
        f"C. Rata-rata: {rapor_siswa.get('rata_rata', 0)} · Predikat: {rapor_siswa.get('predikat', '-')}"
    )
    doc.add_paragraph(f"Catatan Wali Kelas: {rapor_siswa.get('catatan', '')}")

    doc.add_paragraph("")
    table = doc.add_table(rows=1, cols=2)
    left, right = table.rows[0].cells
    left.text = f"Mengetahui,\nKepala Sekolah\n\n\n{rapor_siswa.get('kepala_sekolah', '')}"
    right.text = f"Wali Kelas\n\n\n\n{rapor_siswa.get('wali_kelas', '')}"
    doc.save(output_path)


def export_rapor_pdf(rapor_siswa: dict, output_path: str):
    """Rapor satu siswa dalam PDF siap cetak memakai PyMuPDF Story."""
    esc = html_lib.escape
    nilai_parts = []
    for m in rapor_siswa.get("nilai", []):
        detail = ", ".join(f"{n['jenis']}: {n['nilai']:g}" for n in m.get("nilai", []))
        status = "Tuntas" if m["tuntas"] else "Remedial"
        nilai_parts.append(
            f"<tr><td>{esc(str(m['mata_pelajaran']))}</td><td>{esc(detail)}</td>"
            f"<td class='c'>{m['rata_rata']}</td><td class='c'>{esc(str(m['predikat']))}</td>"
            f"<td class='c'>{status}</td></tr>"
        )
    nilai_rows = "".join(nilai_parts) or "<tr><td colspan='5' class='c'>Belum ada nilai.</td></tr>"
    absen = rapor_siswa.get("absensi", {})
    html_doc = f"""<html><head><style>
body {{ font-family: Helvetica, Arial, sans-serif; font-size: 9.5pt; color: #181a1f; }}
.sekolah {{ text-align: center; font-size: 13pt; font-weight: bold; margin-bottom: 2px; }}
.judul {{ text-align: center; font-size: 12pt; font-weight: bold; margin: 2px 0; }}
.sub {{ text-align: center; font-size: 9pt; color: #444; margin-bottom: 10px; }}
h3 {{ font-size: 10pt; margin: 12px 0 4px; }}
table {{ border-collapse: collapse; width: 100%; }}
td, th {{ border: 0.6px solid #555; padding: 4px 5px; vertical-align: top; }}
th {{ background-color: #e8eef6; font-weight: bold; text-align: left; }}
.c {{ text-align: center; }}
.label {{ background-color: #f1f4f8; font-weight: bold; width: 18%; }}
.ttd td {{ border: none; padding-top: 28px; width: 50%; text-align: center; }}
</style></head><body>
<div class="sekolah">{esc(str(rapor_siswa.get('sekolah', '')).upper())}</div>
<div class="judul">LAPORAN HASIL BELAJAR (RAPOR)</div>
<div class="sub">Semester {esc(str(rapor_siswa.get('semester', '')))} &middot; Tahun Pelajaran {esc(str(rapor_siswa.get('tahun_pelajaran', '')))}</div>
<table>
<tr><td class="label">Nama Siswa</td><td>{esc(str(rapor_siswa.get('nama', '')))}</td><td class="label">NIS</td><td>{esc(str(rapor_siswa.get('nis', '')))}</td></tr>
<tr><td class="label">Kelas</td><td>{esc(str(rapor_siswa.get('kelas', '')))}</td><td class="label">Wali Kelas</td><td>{esc(str(rapor_siswa.get('wali_kelas', '')))}</td></tr>
</table>
<h3>A. Nilai Mata Pelajaran</h3>
<table><tr><th>Mata Pelajaran</th><th>Rincian Nilai</th><th class="c">Rata-rata</th><th class="c">Predikat</th><th class="c">Ketuntasan</th></tr>{nilai_rows}</table>
<h3>B. Ketidakhadiran</h3>
<table><tr><th class="c">Hadir</th><th class="c">Sakit</th><th class="c">Izin</th><th class="c">Alfa</th><th class="c">Persentase Kehadiran</th></tr>
<tr><td class="c">{absen.get('hadir', 0)}</td><td class="c">{absen.get('sakit', 0)}</td><td class="c">{absen.get('izin', 0)}</td><td class="c">{absen.get('alfa', 0)}</td><td class="c">{absen.get('persen_hadir', 0)}%</td></tr></table>
<h3>C. Ringkasan</h3>
<p>Rata-rata: {esc(str(rapor_siswa.get('rata_rata', 0)))} &middot; Predikat: {esc(str(rapor_siswa.get('predikat', '-')))}</p>
<p>Catatan Wali Kelas: {esc(str(rapor_siswa.get('catatan', '')))}</p>
<table class="ttd"><tr>
<td>Mengetahui,<br/>Kepala Sekolah<br/><br/><br/><b>{esc(str(rapor_siswa.get('kepala_sekolah', '')))}</b></td>
<td>Wali Kelas<br/><br/><br/><br/><b>{esc(str(rapor_siswa.get('wali_kelas', '')))}</b></td>
</tr></table>
</body></html>"""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    story = pymupdf.Story(html=html_doc)
    writer = pymupdf.DocumentWriter(output_path)
    mediabox = pymupdf.paper_rect("a4")
    margin = 42
    where = mediabox + (margin, margin, -margin, -margin)
    more = 1
    pages = 0
    while more and pages < 20:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
        pages += 1
    writer.close()


def export_rapor_xlsx(rapor_doc: dict, output_path: str):
    wb = Workbook()
    ws = wb.active
    ws.title = "Rekap Rapor"
    mapel_list = sorted({m["mata_pelajaran"] for s in rapor_doc.get("siswa", []) for m in s.get("nilai", [])})
    headers = ["No", "NIS", "Nama", "Kelas"] + mapel_list + ["Rata-rata", "Predikat", "Hadir", "Sakit", "Izin", "Alfa", "Catatan"]
    rows = []
    for idx, s in enumerate(rapor_doc.get("siswa", []), start=1):
        nilai_map = {m["mata_pelajaran"]: m["rata_rata"] for m in s.get("nilai", [])}
        absen = s.get("absensi", {})
        rows.append(
            [idx, s.get("nis", ""), s.get("nama", ""), s.get("kelas", "")]
            + [nilai_map.get(mp, "") for mp in mapel_list]
            + [s.get("rata_rata", 0), s.get("predikat", ""), absen.get("hadir", 0), absen.get("sakit", 0),
               absen.get("izin", 0), absen.get("alfa", 0), s.get("catatan", "")]
        )
    _write_sheet(ws, headers, rows)
    wb.save(output_path)
