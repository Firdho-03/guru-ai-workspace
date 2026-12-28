import os
from typing import Optional, Tuple

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Mm, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from exporter import sanitize_filename
from soal_schemas import PaketBankSoal

NAVY_HEX = "1B365D"
LIGHT_BG_HEX = "EEF2F7"
NAVY_RGB = RGBColor(0x1B, 0x36, 0x5D)
DARK_GRAY_RGB = RGBColor(0x33, 0x33, 0x33)
WHITE_RGB = RGBColor(0xFF, 0xFF, 0xFF)


def resolve_unique_soal_paths(
    output_dir: str,
    custom_name: Optional[str],
    soal_data: PaketBankSoal,
) -> Tuple[str, str, str]:
    """Menghasilkan triple path unik (json_path, docx_path, xlsx_path) anti-overwrite."""
    os.makedirs(output_dir, exist_ok=True)
    if custom_name and custom_name.strip():
        base_name = sanitize_filename(custom_name)
    else:
        auto_title = f"BankSoal_{soal_data.identitas.mata_pelajaran}_{soal_data.identitas.topik_materi}"
        base_name = sanitize_filename(auto_title)

    candidate = base_name
    counter = 2
    while any(
        os.path.exists(os.path.join(output_dir, f"{candidate}{ext}"))
        for ext in (".json", ".docx", ".xlsx")
    ):
        candidate = f"{base_name}_{counter}"
        counter += 1

    return (
        os.path.join(output_dir, f"{candidate}.json"),
        os.path.join(output_dir, f"{candidate}.docx"),
        os.path.join(output_dir, f"{candidate}.xlsx"),
    )


# ==================== HELPER WORD ====================

def _set_cell_shading(cell, fill_hex: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top=75, bottom=75, left=110, right=110):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_borders_none(table):
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none"/><w:left w:val="none"/><w:bottom w:val="none"/>'
        '<w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    table._tbl.tblPr.append(borders)


def _set_kop_borders(table):
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none"/><w:left w:val="none"/>'
        f'<w:bottom w:val="double" w:sz="12" w:space="0" w:color="{NAVY_HEX}"/>'
        '<w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    table._tbl.tblPr.append(borders)


def _set_col_widths(table, widths_cm):
    table.autofit = False
    for row in table.rows:
        for idx, width in enumerate(widths_cm):
            row.cells[idx].width = Cm(width)


def _cell_text(cell, text: str, bold=False, color=None, size=9.5, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)
    run = p.add_run(str(text))
    run.bold = bold
    run.font.name = "Calibri"
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = color
    _set_cell_margins(cell)


def _add_heading_bar(doc: Document, title: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(title)
    run.bold = True
    run.font.name = "Calibri"
    run.font.size = Pt(12)
    run.font.color.rgb = NAVY_RGB
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="2" w:color="{NAVY_HEX}"/></w:pBdr>'
    )
    p._p.get_or_add_pPr().append(pBdr)


def _add_kop_surat(doc: Document, soal_data: PaketBankSoal, kop_config: Optional[dict]):
    kop = kop_config or {}
    table_kop = doc.add_table(rows=1, cols=3)
    table_kop.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_kop_borders(table_kop)

    c_left, c_mid, c_right = table_kop.rows[0].cells
    for cell in (c_left, c_mid, c_right):
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_margins(cell, top=30, bottom=90, left=30, right=30)

    for cell, key in ((c_left, "logo_kiri"), (c_right, "logo_kanan")):
        path = kop.get(key, "")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if path and os.path.isfile(path):
            try:
                p.add_run().add_picture(path, width=Mm(20))
            except Exception:
                pass

    lines = []
    if kop.get("instansi"):
        lines.append((kop["instansi"], 11, True, False, DARK_GRAY_RGB))
    nama_sek = kop.get("nama_sekolah") or soal_data.identitas.satuan_pendidikan.upper()
    lines.append((nama_sek, 14, True, False, NAVY_RGB))
    if kop.get("alamat"):
        lines.append((kop["alamat"], 9, False, False, DARK_GRAY_RGB))
    if kop.get("kontak"):
        lines.append((kop["kontak"], 8.5, False, True, DARK_GRAY_RGB))

    c_mid.text = ""
    for i, (txt, size, bold, italic, color) in enumerate(lines):
        p = c_mid.paragraphs[0] if i == 0 else c_mid.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1)
        run = p.add_run(txt)
        run.bold = bold
        run.italic = italic
        run.font.name = "Calibri"
        run.font.size = Pt(size)
        run.font.color.rgb = color

    _set_col_widths(table_kop, [2.4, 12.0, 2.4])


def export_soal_to_docx(
    soal_data: PaketBankSoal,
    output_path: str,
    kop_config: Optional[dict] = None,
):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc = Document()

    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(1.8)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.2)
        section.right_margin = Cm(2.0)

    # ================= BAGIAN 1: NASKAH SOAL SISWA =================
    _add_kop_surat(doc, soal_data, kop_config)

    idn = soal_data.identitas
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(10)
    p_title.paragraph_format.space_after = Pt(2)
    r_title = p_title.add_run(idn.jenis_asesmen.upper())
    r_title.bold = True
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(13)
    r_title.font.color.rgb = NAVY_RGB

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(8)
    r_sub = p_sub.add_run(f"Tahun Pelajaran {idn.tahun_pelajaran}")
    r_sub.font.name = "Calibri"
    r_sub.font.size = Pt(10)

    # Tabel Identitas Ujian (4 kolom ringkas)
    tbl_meta = doc.add_table(rows=3, cols=4)
    tbl_meta.style = "Table Grid"
    tbl_meta.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_rows = [
        ("Mata Pelajaran", idn.mata_pelajaran, "Nama Siswa", "...................................."),
        ("Fase / Kelas", idn.fase_kelas, "Kelas / No. Absen", "...................................."),
        ("Topik Materi", idn.topik_materi, "Alokasi Waktu", idn.alokasi_waktu),
    ]
    for r_idx, (l1, v1, l2, v2) in enumerate(meta_rows):
        _set_cell_shading(tbl_meta.rows[r_idx].cells[0], LIGHT_BG_HEX)
        _set_cell_shading(tbl_meta.rows[r_idx].cells[2], LIGHT_BG_HEX)
        _cell_text(tbl_meta.rows[r_idx].cells[0], l1, bold=True, size=9.5)
        _cell_text(tbl_meta.rows[r_idx].cells[1], v1, size=9.5)
        _cell_text(tbl_meta.rows[r_idx].cells[2], l2, bold=True, size=9.5)
        _cell_text(tbl_meta.rows[r_idx].cells[3], v2, size=9.5)
    _set_col_widths(tbl_meta, [3.2, 5.4, 3.2, 5.0])

    # Petunjuk Umum
    p_pet = doc.add_paragraph()
    p_pet.paragraph_format.space_before = Pt(8)
    p_pet.paragraph_format.space_after = Pt(2)
    r_pet = p_pet.add_run("Petunjuk Umum:")
    r_pet.bold = True
    r_pet.font.name = "Calibri"
    r_pet.font.size = Pt(10)
    for idx, step in enumerate(soal_data.petunjuk_umum, start=1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.5)
        p.paragraph_format.space_after = Pt(1.5)
        run = p.add_run(f"{idx}. {step}")
        run.font.name = "Calibri"
        run.font.size = Pt(9.5)

    # Soal Pilihan Ganda
    if soal_data.pilihan_ganda:
        _add_heading_bar(doc, "A. PILIHAN GANDA")
        for s in soal_data.pilihan_ganda:
            pq = doc.add_paragraph()
            pq.paragraph_format.space_before = Pt(4)
            pq.paragraph_format.space_after = Pt(2)
            pq.paragraph_format.keep_with_next = True
            rq = pq.add_run(f"{s.nomor}. {s.pertanyaan}")
            rq.font.name = "Calibri"
            rq.font.size = Pt(10.5)

            opsi_list = [
                ("A", s.opsi_a),
                ("B", s.opsi_b),
                ("C", s.opsi_c),
                ("D", s.opsi_d),
            ]
            if s.opsi_e and s.opsi_e.strip():
                opsi_list.append(("E", s.opsi_e))

            for huruf, teks in opsi_list:
                po = doc.add_paragraph()
                po.paragraph_format.left_indent = Cm(0.7)
                po.paragraph_format.space_before = Pt(0)
                po.paragraph_format.space_after = Pt(1)
                ro = po.add_run(f"{huruf}. {teks}")
                ro.font.name = "Calibri"
                ro.font.size = Pt(10)

    # Soal Uraian
    if soal_data.uraian:
        label_ur = "B. URAIAN" if soal_data.pilihan_ganda else "A. URAIAN"
        _add_heading_bar(doc, label_ur)
        for u in soal_data.uraian:
            pu = doc.add_paragraph()
            pu.paragraph_format.space_before = Pt(5)
            pu.paragraph_format.space_after = Pt(4)
            ru = pu.add_run(f"{u.nomor}. {u.pertanyaan}")
            ru.font.name = "Calibri"
            ru.font.size = Pt(10.5)

    # ================= BAGIAN 2: KISI-KISI SOAL =================
    doc.add_page_break()
    _add_heading_bar(doc, f"KISI-KISI PENULISAN SOAL — {idn.mata_pelajaran.upper()}")

    p_kinfo = doc.add_paragraph()
    p_kinfo.paragraph_format.space_after = Pt(6)
    rk = p_kinfo.add_run(
        f"Topik: {idn.topik_materi}  |  Fase/Kelas: {idn.fase_kelas}  |  Jenis: {idn.jenis_asesmen}"
    )
    rk.font.name = "Calibri"
    rk.font.size = Pt(9.5)

    kisi_rows = []
    for s in soal_data.pilihan_ganda:
        kisi_rows.append((len(kisi_rows) + 1, "PG", s.indikator, s.level_kognitif, s.tingkat_kesulitan, s.nomor, s.skor))
    for u in soal_data.uraian:
        kisi_rows.append((len(kisi_rows) + 1, "Uraian", u.indikator, u.level_kognitif, u.tingkat_kesulitan, u.nomor, u.skor_maksimal))

    tbl_kisi = doc.add_table(rows=len(kisi_rows) + 1, cols=7)
    tbl_kisi.style = "Table Grid"
    tbl_kisi.alignment = WD_TABLE_ALIGNMENT.CENTER
    kisi_headers = ["No", "Bentuk", "Indikator Soal", "Level", "Kesulitan", "No. Soal", "Skor"]
    for c_idx, h in enumerate(kisi_headers):
        _set_cell_shading(tbl_kisi.rows[0].cells[c_idx], NAVY_HEX)
        _cell_text(tbl_kisi.rows[0].cells[c_idx], h, bold=True, color=WHITE_RGB, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)

    for r_idx, row_vals in enumerate(kisi_rows, start=1):
        for c_idx, val in enumerate(row_vals):
            align = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 2 else WD_ALIGN_PARAGRAPH.CENTER
            _cell_text(tbl_kisi.rows[r_idx].cells[c_idx], val, size=9, align=align)
    _set_col_widths(tbl_kisi, [1.0, 1.6, 7.6, 1.5, 2.0, 1.6, 1.5])

    # ================= BAGIAN 3: KUNCI & PEMBAHASAN (GURU) =================
    doc.add_page_break()
    _add_heading_bar(doc, "KUNCI JAWABAN, PEMBAHASAN & PEDOMAN PENSKORAN (KHUSUS GURU)")

    total_skor_pg = sum(s.skor for s in soal_data.pilihan_ganda)
    total_skor_ur = sum(u.skor_maksimal for u in soal_data.uraian)
    total_skor = total_skor_pg + total_skor_ur

    if soal_data.pilihan_ganda:
        p_pg = doc.add_paragraph()
        p_pg.paragraph_format.space_before = Pt(4)
        p_pg.paragraph_format.space_after = Pt(4)
        r_pg = p_pg.add_run(f"A. Kunci Jawaban & Pembahasan Pilihan Ganda (Total Skor: {total_skor_pg})")
        r_pg.bold = True
        r_pg.font.name = "Calibri"
        r_pg.font.size = Pt(10.5)

        tbl_kpg = doc.add_table(rows=len(soal_data.pilihan_ganda) + 1, cols=4)
        tbl_kpg.style = "Table Grid"
        tbl_kpg.alignment = WD_TABLE_ALIGNMENT.CENTER
        for c_idx, h in enumerate(["No", "Kunci", "Pembahasan", "Skor"]):
            _set_cell_shading(tbl_kpg.rows[0].cells[c_idx], NAVY_HEX)
            _cell_text(tbl_kpg.rows[0].cells[c_idx], h, bold=True, color=WHITE_RGB, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)

        for r_idx, s in enumerate(soal_data.pilihan_ganda, start=1):
            _cell_text(tbl_kpg.rows[r_idx].cells[0], s.nomor, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)
            _cell_text(tbl_kpg.rows[r_idx].cells[1], s.kunci_jawaban, bold=True, size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER)
            _cell_text(tbl_kpg.rows[r_idx].cells[2], s.pembahasan, size=9)
            _cell_text(tbl_kpg.rows[r_idx].cells[3], s.skor, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_col_widths(tbl_kpg, [1.2, 1.6, 12.5, 1.5])

    if soal_data.uraian:
        p_ur = doc.add_paragraph()
        p_ur.paragraph_format.space_before = Pt(10)
        p_ur.paragraph_format.space_after = Pt(4)
        r_ur = p_ur.add_run(f"B. Kunci Jawaban & Pedoman Penskoran Uraian (Total Skor: {total_skor_ur})")
        r_ur.bold = True
        r_ur.font.name = "Calibri"
        r_ur.font.size = Pt(10.5)

        tbl_kur = doc.add_table(rows=len(soal_data.uraian) + 1, cols=4)
        tbl_kur.style = "Table Grid"
        tbl_kur.alignment = WD_TABLE_ALIGNMENT.CENTER
        for c_idx, h in enumerate(["No", "Kunci Jawaban Ideal", "Pedoman Penskoran", "Skor Maks"]):
            _set_cell_shading(tbl_kur.rows[0].cells[c_idx], NAVY_HEX)
            _cell_text(tbl_kur.rows[0].cells[c_idx], h, bold=True, color=WHITE_RGB, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)

        for r_idx, u in enumerate(soal_data.uraian, start=1):
            _cell_text(tbl_kur.rows[r_idx].cells[0], u.nomor, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)
            _cell_text(tbl_kur.rows[r_idx].cells[1], u.kunci_jawaban, size=9)
            _cell_text(tbl_kur.rows[r_idx].cells[2], u.pedoman_penskoran, size=9)
            _cell_text(tbl_kur.rows[r_idx].cells[3], u.skor_maksimal, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_col_widths(tbl_kur, [1.2, 7.6, 6.2, 1.8])

    # Rumus Nilai Akhir
    p_rumus = doc.add_paragraph()
    p_rumus.paragraph_format.space_before = Pt(8)
    r_rumus = p_rumus.add_run(
        f"Rumus Nilai Akhir = (Skor Perolehan / {max(total_skor, 1)}) x 100"
    )
    r_rumus.bold = True
    r_rumus.font.name = "Calibri"
    r_rumus.font.size = Pt(10)

    # Blok Tanda Tangan
    doc.add_paragraph()
    ttd = soal_data.penandatangan
    tbl_ttd = doc.add_table(rows=1, cols=2)
    tbl_ttd.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_borders_none(tbl_ttd)
    _cell_text(
        tbl_ttd.rows[0].cells[0],
        f"Mengetahui,\nKepala {idn.satuan_pendidikan}\n\n\n\n{ttd.nama_kepala_sekolah}\nNIP. {ttd.nip_kepala_sekolah}",
        size=10,
    )
    _cell_text(
        tbl_ttd.rows[0].cells[1],
        f"{ttd.kota_tanggal}\nGuru Mata Pelajaran,\n\n\n\n{idn.nama_penyusun}\nNIP. {ttd.nip_penyusun}",
        size=10,
    )
    _set_col_widths(tbl_ttd, [8.4, 8.4])

    doc.save(output_path)
    print(f"File Word Bank Soal tersimpan di: {output_path}")


# ==================== EXPORTER EXCEL (.xlsx) ====================

def _style_sheet(ws, headers, widths):
    header_fill = PatternFill(start_color=NAVY_HEX, end_color=NAVY_HEX, fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10)
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[1].height = 24

    for col_letter_idx, w in enumerate(widths, start=1):
        col_letter = ws.cell(row=1, column=col_letter_idx).column_letter
        ws.column_dimensions[col_letter].width = w

    return body_font, border


def _safe_xlsx_value(value):
    """Cegah formula injection: teks yang diawali =, +, -, @ diberi awalan apostrof."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _safe_row(values):
    return [_safe_xlsx_value(v) for v in values]


def export_soal_to_xlsx(soal_data: PaketBankSoal, output_path: str):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    wb = Workbook()

    # Sheet 1: Kisi-Kisi
    ws_kisi = wb.active
    ws_kisi.title = "Kisi-Kisi"
    body_font, border = _style_sheet(
        ws_kisi,
        ["No", "Bentuk Soal", "Indikator Soal", "Level Kognitif", "Tingkat Kesulitan", "No. Soal", "Skor"],
        [6, 14, 52, 15, 16, 11, 10],
    )
    no = 1
    for s in soal_data.pilihan_ganda:
        ws_kisi.append(_safe_row([no, "Pilihan Ganda", s.indikator, s.level_kognitif, s.tingkat_kesulitan, s.nomor, s.skor]))
        no += 1
    for u in soal_data.uraian:
        ws_kisi.append(_safe_row([no, "Uraian", u.indikator, u.level_kognitif, u.tingkat_kesulitan, u.nomor, u.skor_maksimal]))
        no += 1

    # Sheet 2: Pilihan Ganda
    ws_pg = wb.create_sheet("Pilihan Ganda")
    _style_sheet(
        ws_pg,
        ["No", "Pertanyaan", "Opsi A", "Opsi B", "Opsi C", "Opsi D", "Opsi E", "Kunci", "Level", "Kesulitan", "Skor", "Pembahasan"],
        [6, 44, 24, 24, 24, 24, 24, 8, 9, 12, 8, 40],
    )
    for s in soal_data.pilihan_ganda:
        ws_pg.append(_safe_row([
            s.nomor, s.pertanyaan, s.opsi_a, s.opsi_b, s.opsi_c, s.opsi_d, s.opsi_e,
            s.kunci_jawaban, s.level_kognitif, s.tingkat_kesulitan, s.skor, s.pembahasan,
        ]))

    # Sheet 3: Uraian
    ws_ur = wb.create_sheet("Uraian")
    _style_sheet(
        ws_ur,
        ["No", "Pertanyaan", "Kunci Jawaban", "Pedoman Penskoran", "Level", "Kesulitan", "Skor Maksimal"],
        [6, 44, 42, 42, 10, 12, 14],
    )
    for u in soal_data.uraian:
        ws_ur.append(_safe_row([
            u.nomor, u.pertanyaan, u.kunci_jawaban, u.pedoman_penskoran,
            u.level_kognitif, u.tingkat_kesulitan, u.skor_maksimal,
        ]))

    # Terapkan wrap text & border ke seluruh baris data
    for ws in (ws_kisi, ws_pg, ws_ur):
        ws.freeze_panes = "A2"
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.font = body_font
                cell.border = border
                cell.alignment = Alignment(vertical="top", wrap_text=True)

    wb.save(output_path)
    print(f"File Excel Bank Soal tersimpan di: {output_path}")
