import os
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

NAVY_HEX = "1B365D"
LIGHT_BG_HEX = "EEF2F7"
NAVY_RGB = RGBColor(0x1B, 0x36, 0x5D)
DARK_GRAY_RGB = RGBColor(0x33, 0x33, 0x33)
WHITE_RGB = RGBColor(0xFF, 0xFF, 0xFF)


def _set_cell_shading(cell, fill_hex: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top=90, bottom=90, left=130, right=130):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_table_borders_none(table):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none"/><w:left w:val="none"/><w:bottom w:val="none"/>'
        '<w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def _set_kop_table_borders(table):
    """Garis kop surat ganda di bagian bawah tabel kop."""
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none"/><w:left w:val="none"/>'
        f'<w:bottom w:val="double" w:sz="12" w:space="0" w:color="{NAVY_HEX}"/>'
        '<w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def _format_cell_text(cell, text: str, bold=False, color=None, size=10, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)
    run = p.add_run(text)
    run.bold = bold
    run.font.name = "Calibri"
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = color
    _set_cell_margins(cell)


def _add_kop_line(cell, text: str, size: float, bold=False, italic=False, color=None, first=False):
    p = cell.paragraphs[0] if first else cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(1)
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.name = "Calibri"
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = color


def _add_section_heading(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.bold = True
    run.font.name = "Calibri"
    run.font.size = Pt(12)
    run.font.color.rgb = NAVY_RGB
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="2" w:color="{NAVY_HEX}"/></w:pBdr>'
    )
    p._p.get_or_add_pPr().append(pBdr)


def _add_sublabel(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.bold = True
    run.font.name = "Calibri"
    run.font.size = Pt(10.5)


def _add_body(doc: Document, text: str, bullet: bool = False):
    p = doc.add_paragraph(style="List Bullet" if bullet else None)
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(10.5)


def _set_col_widths(table, widths_cm):
    table.autofit = False
    for row in table.rows:
        for idx, width in enumerate(widths_cm):
            row.cells[idx].width = Cm(width)


def create_starter_template(output_path: str = "templates/template_rpp.docx"):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc = Document()

    # Pengaturan kertas A4 & margin profesional
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(1.8)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.2)
        section.right_margin = Cm(2.0)

    # ================= KOP SURAT RESMI SEKOLAH =================
    table_kop = doc.add_table(rows=1, cols=3)
    table_kop.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_kop_table_borders(table_kop)

    c_left, c_mid, c_right = table_kop.rows[0].cells
    for cell in (c_left, c_mid, c_right):
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_margins(cell, top=40, bottom=100, left=40, right=40)

    _format_cell_text(c_left, "{{ kop.logo_kiri }}", size=9, align=WD_ALIGN_PARAGRAPH.CENTER)
    _format_cell_text(c_right, "{{ kop.logo_kanan }}", size=9, align=WD_ALIGN_PARAGRAPH.CENTER)

    c_mid.text = ""
    _add_kop_line(c_mid, "{%p if kop.instansi %}", size=9, first=True)
    _add_kop_line(c_mid, "{{ kop.instansi }}", size=11, bold=True, color=DARK_GRAY_RGB)
    _add_kop_line(c_mid, "{%p endif %}", size=9)
    _add_kop_line(c_mid, "{{ kop.nama_sekolah }}", size=14, bold=True, color=NAVY_RGB)
    _add_kop_line(c_mid, "{%p if kop.alamat %}", size=8.5)
    _add_kop_line(c_mid, "{{ kop.alamat }}", size=9, color=DARK_GRAY_RGB)
    _add_kop_line(c_mid, "{%p endif %}", size=8.5)
    _add_kop_line(c_mid, "{%p if kop.kontak %}", size=8.5)
    _add_kop_line(c_mid, "{{ kop.kontak }}", size=8.5, italic=True, color=DARK_GRAY_RGB)
    _add_kop_line(c_mid, "{%p endif %}", size=8.5)

    _set_col_widths(table_kop, [2.4, 12.0, 2.4])

    # Judul Dokumen di Bawah Kop Surat
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_before = Pt(10)
    title_p.paragraph_format.space_after = Pt(2)
    t_run = title_p.add_run("MODUL AJAR / RENCANA PELAKSANAAN PEMBELAJARAN (RPP)")
    t_run.bold = True
    t_run.font.name = "Calibri"
    t_run.font.size = Pt(13)
    t_run.font.color.rgb = NAVY_RGB

    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_p.paragraph_format.space_after = Pt(8)
    s_run = sub_p.add_run("Tahun Pelajaran {{ identitas.tahun_pelajaran }}")
    s_run.font.name = "Calibri"
    s_run.font.size = Pt(10)

    # ================= A. INFORMASI UMUM =================
    _add_section_heading(doc, "A. INFORMASI UMUM")

    identitas_rows = [
        ("Nama Penyusun", "{{ identitas.nama_penyusun }}"),
        ("Satuan Pendidikan", "{{ identitas.satuan_pendidikan }}"),
        ("Mata Pelajaran", "{{ identitas.mata_pelajaran }}"),
        ("Fase / Kelas", "{{ identitas.fase_kelas }}"),
        ("Topik Materi", "{{ identitas.topik_materi }}"),
        ("Alokasi Waktu", "{{ identitas.alokasi_waktu }}"),
        ("Model Pembelajaran", "{{ identitas.model_pembelajaran }}"),
        ("Target Peserta Didik", "{{ identitas.target_peserta_didik }}"),
    ]
    table_id = doc.add_table(rows=len(identitas_rows), cols=2)
    table_id.style = "Table Grid"
    table_id.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, (label, placeholder) in enumerate(identitas_rows):
        _set_cell_shading(table_id.rows[idx].cells[0], LIGHT_BG_HEX)
        _format_cell_text(table_id.rows[idx].cells[0], label, bold=True, size=10)
        _format_cell_text(table_id.rows[idx].cells[1], placeholder, size=10)
    _set_col_widths(table_id, [5.0, 11.8])

    _add_sublabel(doc, "1. Kompetensi Awal")
    _add_body(doc, "{{ identitas.kompetensi_awal }}")

    _add_sublabel(doc, "2. Profil Pelajar Pancasila")
    _add_body(doc, "{%p for p3 in identitas.profil_pelajar_pancasila %}")
    _add_body(doc, "{{ p3 }}", bullet=True)
    _add_body(doc, "{%p endfor %}")

    _add_sublabel(doc, "3. Sarana dan Prasarana")
    _add_body(doc, "{%p for sp in identitas.sarana_prasarana %}")
    _add_body(doc, "{{ sp }}", bullet=True)
    _add_body(doc, "{%p endfor %}")

    # ================= B. KOMPONEN INTI =================
    _add_section_heading(doc, "B. KOMPONEN INTI")

    _add_sublabel(doc, "1. Capaian Pembelajaran (CP)")
    _add_body(doc, "{{ komponen_inti.capaian_pembelajaran }}")

    _add_sublabel(doc, "2. Tujuan Pembelajaran (TP)")
    _add_body(doc, "{%p for tp in komponen_inti.tujuan_pembelajaran %}")
    _add_body(doc, "{{ tp }}", bullet=True)
    _add_body(doc, "{%p endfor %}")

    _add_sublabel(doc, "3. Pemahaman Bermakna")
    _add_body(doc, "{{ komponen_inti.pemahaman_bermakna }}")

    _add_sublabel(doc, "4. Pertanyaan Pemantik")
    _add_body(doc, "{%p for q in komponen_inti.pertanyaan_pemantik %}")
    _add_body(doc, "{{ q }}", bullet=True)
    _add_body(doc, "{%p endfor %}")

    # ================= C. KEGIATAN PEMBELAJARAN =================
    _add_section_heading(doc, "C. KEGIATAN PEMBELAJARAN")

    _add_sublabel(doc, "1. Pendahuluan ({{ kegiatan_pembelajaran.pendahuluan.durasi_menit }} Menit)")
    _add_body(doc, "{%p for step in kegiatan_pembelajaran.pendahuluan.langkah %}")
    _add_body(doc, "{{ step }}", bullet=True)
    _add_body(doc, "{%p endfor %}")

    _add_sublabel(doc, "2. Kegiatan Inti ({{ kegiatan_pembelajaran.inti.durasi_menit }} Menit)")
    table_inti = doc.add_table(rows=4, cols=3)
    table_inti.style = "Table Grid"
    table_inti.alignment = WD_TABLE_ALIGNMENT.CENTER
    headers_inti = ["Tahap Sintaks & Waktu", "Aktivitas Guru", "Aktivitas Peserta Didik"]
    for c_idx, h_text in enumerate(headers_inti):
        _set_cell_shading(table_inti.rows[0].cells[c_idx], NAVY_HEX)
        _format_cell_text(table_inti.rows[0].cells[c_idx], h_text, bold=True, color=WHITE_RGB, size=9.5)

    table_inti.rows[1].cells[0].text = "{%tr for s in kegiatan_pembelajaran.inti.sintaks %}"
    _format_cell_text(table_inti.rows[2].cells[0], "{{ s.tahap }}\n({{ s.durasi_menit }} Menit)", bold=True, size=9.5)
    _format_cell_text(table_inti.rows[2].cells[1], "{{ s.aktivitas_guru }}", size=9.5)
    _format_cell_text(table_inti.rows[2].cells[2], "{{ s.aktivitas_siswa }}", size=9.5)
    table_inti.rows[3].cells[0].text = "{%tr endfor %}"
    _set_col_widths(table_inti, [3.6, 6.6, 6.6])

    _add_sublabel(doc, "3. Penutup ({{ kegiatan_pembelajaran.penutup.durasi_menit }} Menit)")
    _add_body(doc, "{%p for step in kegiatan_pembelajaran.penutup.langkah %}")
    _add_body(doc, "{{ step }}", bullet=True)
    _add_body(doc, "{%p endfor %}")

    # ================= D. ASESMEN & RUBRIK =================
    _add_section_heading(doc, "D. ASESMEN & RUBRIK PENILAIAN (KKTP)")

    _add_body(doc, "Asesmen Diagnostik: {{ asesmen.diagnostik }}")
    _add_body(doc, "Asesmen Formatif: {{ asesmen.formatif }}")
    _add_body(doc, "Asesmen Sumatif: {{ asesmen.sumatif }}")

    _add_sublabel(doc, "Rubrik Kriteria Ketercapaian Tujuan Pembelajaran")
    table_rubrik = doc.add_table(rows=4, cols=5)
    table_rubrik.style = "Table Grid"
    table_rubrik.alignment = WD_TABLE_ALIGNMENT.CENTER
    headers_rubrik = ["Aspek", "Sangat Baik (4)", "Baik (3)", "Cukup (2)", "Perlu Bimbingan (1)"]
    for c_idx, h_text in enumerate(headers_rubrik):
        _set_cell_shading(table_rubrik.rows[0].cells[c_idx], NAVY_HEX)
        _format_cell_text(table_rubrik.rows[0].cells[c_idx], h_text, bold=True, color=WHITE_RGB, size=9)

    table_rubrik.rows[1].cells[0].text = "{%tr for r in asesmen.rubrik_penilaian %}"
    _format_cell_text(table_rubrik.rows[2].cells[0], "{{ r.aspek }}", bold=True, size=9)
    _format_cell_text(table_rubrik.rows[2].cells[1], "{{ r.sangat_baik }}", size=9)
    _format_cell_text(table_rubrik.rows[2].cells[2], "{{ r.baik }}", size=9)
    _format_cell_text(table_rubrik.rows[2].cells[3], "{{ r.cukup }}", size=9)
    _format_cell_text(table_rubrik.rows[2].cells[4], "{{ r.perlu_bimbingan }}", size=9)
    table_rubrik.rows[3].cells[0].text = "{%tr endfor %}"
    _set_col_widths(table_rubrik, [3.0, 3.45, 3.45, 3.45, 3.45])

    # ================= E. PENGAYAAN, REMEDIAL & REFLEKSI =================
    _add_section_heading(doc, "E. PENGAYAAN, REMEDIAL, DAN REFLEKSI")

    _add_sublabel(doc, "1. Pengayaan")
    _add_body(doc, "{{ pengayaan_remedial.pengayaan }}")

    _add_sublabel(doc, "2. Remedial")
    _add_body(doc, "{{ pengayaan_remedial.remedial }}")

    _add_sublabel(doc, "3. Refleksi Guru")
    _add_body(doc, "{%p for rg in refleksi.refleksi_guru %}")
    _add_body(doc, "{{ rg }}", bullet=True)
    _add_body(doc, "{%p endfor %}")

    _add_sublabel(doc, "4. Refleksi Peserta Didik")
    _add_body(doc, "{%p for rs in refleksi.refleksi_siswa %}")
    _add_body(doc, "{{ rs }}", bullet=True)
    _add_body(doc, "{%p endfor %}")

    # ================= F. LAMPIRAN =================
    _add_section_heading(doc, "F. LAMPIRAN")

    _add_sublabel(doc, "1. Ringkasan Materi (Berdasarkan Modul)")
    _add_body(doc, "{{ lampiran.ringkasan_materi }}")

    _add_sublabel(doc, "2. Lembar Kerja Peserta Didik (LKPD)")
    _add_body(doc, "{%p for tugas in lampiran.tugas_lkpd %}")
    _add_body(doc, "{{ tugas }}", bullet=True)
    _add_body(doc, "{%p endfor %}")

    _add_sublabel(doc, "3. Glosarium")
    table_glos = doc.add_table(rows=4, cols=2)
    table_glos.style = "Table Grid"
    table_glos.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c_idx, h_text in enumerate(["Istilah", "Definisi"]):
        _set_cell_shading(table_glos.rows[0].cells[c_idx], NAVY_HEX)
        _format_cell_text(table_glos.rows[0].cells[c_idx], h_text, bold=True, color=WHITE_RGB, size=9.5)

    table_glos.rows[1].cells[0].text = "{%tr for g in lampiran.glosarium %}"
    _format_cell_text(table_glos.rows[2].cells[0], "{{ g.istilah }}", bold=True, size=9.5)
    _format_cell_text(table_glos.rows[2].cells[1], "{{ g.definisi }}", size=9.5)
    table_glos.rows[3].cells[0].text = "{%tr endfor %}"
    _set_col_widths(table_glos, [4.5, 12.3])

    # ================= BLOK TANDA TANGAN =================
    doc.add_paragraph()
    table_ttd = doc.add_table(rows=1, cols=2)
    table_ttd.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders_none(table_ttd)

    left_ttd = (
        "Mengetahui,\n"
        "Kepala {{ identitas.satuan_pendidikan }}\n\n\n\n"
        "{{ penandatangan.nama_kepala_sekolah }}\n"
        "NIP. {{ penandatangan.nip_kepala_sekolah }}"
    )
    right_ttd = (
        "{{ penandatangan.kota_tanggal }}\n"
        "Guru Mata Pelajaran,\n\n\n\n"
        "{{ identitas.nama_penyusun }}\n"
        "NIP. {{ penandatangan.nip_penyusun }}"
    )
    _format_cell_text(table_ttd.rows[0].cells[0], left_ttd, size=10)
    _format_cell_text(table_ttd.rows[0].cells[1], right_ttd, size=10)
    _set_col_widths(table_ttd, [8.4, 8.4])

    doc.save(output_path)
    print(f"Template profesional dengan Kop Surat resmi berhasil dibuat di: {output_path}")


if __name__ == "__main__":
    create_starter_template()
