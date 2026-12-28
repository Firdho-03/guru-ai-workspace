from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

import pymupdf

from exporter import (
    export_rpp_to_docx,
    export_rpp_to_pdf,
    render_rpp_html,
    resolve_unique_output_paths,
    sanitize_filename,
)
from factories import deck_model, rpp_model, soal_model, soal_payload
from soal_schemas import PaketBankSoal
from ppt_exporter import export_ppt_to_pdf, export_ppt_to_pptx, resolve_unique_ppt_paths
from soal_exporter import export_soal_to_docx, export_soal_to_xlsx, resolve_unique_soal_paths


def test_sanitize_filename():
    assert sanitize_filename('RPP: Bab/1 *? "uji"') == "RPP_Bab1_uji"
    assert sanitize_filename("   ") == "RPP_Modul_Ajar"
    assert len(sanitize_filename("x" * 200)) == 80


def test_resolve_unique_output_paths_anti_overwrite(tmp_path):
    rpp = rpp_model()
    json_path, docx_path, pdf_path = resolve_unique_output_paths(str(tmp_path), "Uji", rpp)
    assert Path(json_path).name == "Uji.json"
    assert Path(docx_path).name == "Uji.docx"
    assert Path(pdf_path).name == "Uji.pdf"

    Path(docx_path).write_bytes(b"x")
    json_path2, docx_path2, pdf_path2 = resolve_unique_output_paths(str(tmp_path), "Uji", rpp)
    assert Path(json_path2).name == "Uji_2.json"
    assert Path(docx_path2).name == "Uji_2.docx"
    assert Path(pdf_path2).name == "Uji_2.pdf"

    json_path3, _, _ = resolve_unique_output_paths(str(tmp_path), "", rpp)
    assert "RPP_Matematika_Persamaan_Linear" in Path(json_path3).name


def test_export_rpp_ke_pdf_dan_gaya_kop(tmp_path):
    out = tmp_path / "rpp.pdf"
    export_rpp_to_pdf(
        rpp_model(),
        output_path=str(out),
        kop_config={
            "instansi": "DINAS PENDIDIKAN UJI",
            "nama_sekolah": "SMA NEGERI 1 UJI",
            "alamat": "Jl. Uji No. 1",
            "kontak": "Telp. 123",
        },
    )
    assert out.is_file() and out.stat().st_size > 1000
    doc = pymupdf.open(str(out))
    text = "\n".join(page.get_text() for page in doc)
    doc.close()
    assert "Persamaan Linear" in text
    assert "Siti Rahma" in text
    assert "DINAS PENDIDIKAN UJI" in text
    assert "Glosarium" in text

    html_ringkas = render_rpp_html(rpp_model(), kop_config={"gaya_kop": "ringkas", "instansi": "DINAS PENDIDIKAN UJI"})
    assert "DINAS PENDIDIKAN UJI" not in html_ringkas
    assert "SMA NEGERI 1 UJI" in html_ringkas


def test_export_rpp_ke_docx(tmp_path):
    out = tmp_path / "rpp.docx"
    export_rpp_to_docx(rpp_model(), template_path="templates/template_rpp.docx", output_path=str(out))
    assert out.is_file() and out.stat().st_size > 1000

    doc = Document(str(out))
    all_text = "\n".join(p.text for p in doc.paragraphs)
    table_text = "\n".join(cell.text for t in doc.tables for row in t.rows for cell in row.cells)
    combined = all_text + "\n" + table_text
    assert "Persamaan Linear" in combined
    assert "Siti Rahma" in combined


def test_export_soal_ke_docx_dan_xlsx(tmp_path):
    soal = soal_model()
    json_path, docx_path, xlsx_path = resolve_unique_soal_paths(str(tmp_path), "Bank Uji", soal)
    assert Path(json_path).name == "Bank_Uji.json"

    export_soal_to_docx(soal_data=soal, output_path=docx_path)
    export_soal_to_xlsx(soal_data=soal, output_path=xlsx_path)
    assert Path(docx_path).is_file() and Path(docx_path).stat().st_size > 1000
    assert Path(xlsx_path).is_file() and Path(xlsx_path).stat().st_size > 1000

    wb = load_workbook(xlsx_path)
    assert set(wb.sheetnames) == {"Kisi-Kisi", "Pilihan Ganda", "Uraian"}
    assert wb["Pilihan Ganda"]["B2"].value.startswith("Nilai x dari")


def test_export_xlsx_menetralkan_formula_injection(tmp_path):
    payload = soal_payload()
    payload["pilihan_ganda"][0]["pertanyaan"] = '=HYPERLINK("http://contoh","klik")'
    soal = PaketBankSoal.model_validate(payload)
    out = tmp_path / "formula.xlsx"
    export_soal_to_xlsx(soal_data=soal, output_path=str(out))

    wb = load_workbook(str(out))
    value = wb["Pilihan Ganda"]["B2"].value
    assert value.startswith("'=")


def test_export_ppt_ke_pptx_dan_pdf(tmp_path):
    deck = deck_model()
    json_path, pptx_path, pdf_path = resolve_unique_ppt_paths(str(tmp_path), "Presentasi Uji", deck)
    assert Path(json_path).name == "Presentasi_Uji.json"

    export_ppt_to_pptx(deck=deck, output_path=pptx_path)
    export_ppt_to_pdf(deck=deck, output_path=pdf_path)
    assert Path(pptx_path).is_file() and Path(pptx_path).stat().st_size > 1000
    assert Path(pdf_path).is_file() and Path(pdf_path).stat().st_size > 1000

    prs = Presentation(pptx_path)
    assert len(prs.slides) == len(deck.slides) + 1
