import os
from typing import Optional, Tuple

import pymupdf
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from exporter import sanitize_filename
from ppt_schemas import DeckPresentasi, SlideItem

THEMES = {
    "navy": {
        "bg": RGBColor(0xF8, 0xFA, 0xFC),
        "cover_bg": RGBColor(0x1B, 0x36, 0x5D),
        "primary": RGBColor(0x1B, 0x36, 0x5D),
        "accent": RGBColor(0x25, 0x63, 0xEB),
        "card_bg": RGBColor(0xE0, 0xEC, 0xFF),
        "card_text": RGBColor(0x1E, 0x3A, 0x8A),
        "text": RGBColor(0x0F, 0x17, 0x2A),
        "muted": RGBColor(0x47, 0x55, 0x69),
        "cover_text": RGBColor(0xFF, 0xFF, 0xFF),
        "cover_sub": RGBColor(0xCB, 0xD5, 0xE1),
    },
    "emerald": {
        "bg": RGBColor(0xF7, 0xFE, 0xFA),
        "cover_bg": RGBColor(0x06, 0x4E, 0x3B),
        "primary": RGBColor(0x06, 0x5F, 0x46),
        "accent": RGBColor(0x10, 0xB9, 0x81),
        "card_bg": RGBColor(0xD1, 0xFA, 0xE5),
        "card_text": RGBColor(0x06, 0x4E, 0x3B),
        "text": RGBColor(0x0F, 0x17, 0x2A),
        "muted": RGBColor(0x47, 0x55, 0x69),
        "cover_text": RGBColor(0xFF, 0xFF, 0xFF),
        "cover_sub": RGBColor(0xA7, 0xF3, 0xD0),
    },
    "dark": {
        "bg": RGBColor(0x0F, 0x17, 0x2A),
        "cover_bg": RGBColor(0x02, 0x06, 0x17),
        "primary": RGBColor(0x1E, 0x29, 0x3B),
        "accent": RGBColor(0x38, 0xBD, 0xF8),
        "card_bg": RGBColor(0x1E, 0x29, 0x3B),
        "card_text": RGBColor(0xE0, 0xF2, 0xFE),
        "text": RGBColor(0xF1, 0xF5, 0xF9),
        "muted": RGBColor(0x94, 0xA3, 0xB8),
        "cover_text": RGBColor(0xF8, 0xFA, 0xFC),
        "cover_sub": RGBColor(0x94, 0xA3, 0xB8),
    },
}

TYPE_LABELS = {
    "tujuan": "TUJUAN & PEMANTIK",
    "pemantik": "APERSEPSI",
    "materi": "MATERI INTI",
    "contoh": "CONTOH & PENERAPAN",
    "aktivitas": "AKTIVITAS / KUIS KELAS",
    "ringkasan": "RINGKASAN & REFLEKSI",
}


def resolve_unique_ppt_paths(
    output_dir: str,
    custom_name: Optional[str],
    deck_data: DeckPresentasi,
) -> Tuple[str, str, str]:
    """Menghasilkan triple path unik (json_path, pptx_path, pdf_path) anti-overwrite."""
    os.makedirs(output_dir, exist_ok=True)
    if custom_name and custom_name.strip():
        base_name = sanitize_filename(custom_name)
    else:
        auto_title = f"PPT_{deck_data.mata_pelajaran}_{deck_data.judul_presentasi}"
        base_name = sanitize_filename(auto_title)

    candidate = base_name
    counter = 2
    while any(
        os.path.exists(os.path.join(output_dir, f"{candidate}{ext}"))
        for ext in (".json", ".pptx", ".pdf")
    ):
        candidate = f"{base_name}_{counter}"
        counter += 1

    return (
        os.path.join(output_dir, f"{candidate}.json"),
        os.path.join(output_dir, f"{candidate}.pptx"),
        os.path.join(output_dir, f"{candidate}.pdf"),
    )


# ==================== EXPORTER POWERPOINT (.pptx) ====================

def _add_run(
    paragraph,
    text: str,
    size: float,
    color: RGBColor,
    bold: bool = False,
    font_name: str = "Calibri",
):
    run = paragraph.add_run()
    run.text = str(text)
    run.font.name = font_name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return run


def _set_slide_bg(slide, color: RGBColor):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_rect(slide, left, top, width, height, fill_color: RGBColor, shape_type=MSO_SHAPE.RECTANGLE):
    shape = slide.shapes.add_shape(shape_type, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    shape.line.fill.background()
    return shape


def _add_cover_slide(prs: Presentation, deck: DeckPresentasi, theme: dict, kop_config: Optional[dict]):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_slide_bg(slide, theme["cover_bg"])

    _add_rect(slide, Inches(0), Inches(0), Inches(0.32), Inches(7.5), theme["accent"])
    _add_rect(slide, Inches(0.85), Inches(5.35), Inches(2.2), Inches(0.08), theme["accent"])

    kop = kop_config or {}
    logo_x = 11.7
    for key in ("logo_kanan", "logo_kiri"):
        logo_path = kop.get(key, "")
        if logo_path and os.path.isfile(logo_path):
            try:
                slide.shapes.add_picture(logo_path, Inches(logo_x), Inches(0.45), height=Inches(0.9))
                logo_x -= 1.2
            except Exception:
                pass

    tb_tag = slide.shapes.add_textbox(Inches(0.85), Inches(0.75), Inches(9.2), Inches(0.5))
    tf_tag = tb_tag.text_frame
    tf_tag.word_wrap = True
    _add_run(
        tf_tag.paragraphs[0],
        f"{deck.mata_pelajaran.upper()}  •  {deck.fase_kelas.upper()}",
        size=14,
        color=theme["accent"],
        bold=True,
    )

    tb_title = slide.shapes.add_textbox(Inches(0.85), Inches(1.55), Inches(11.4), Inches(2.3))
    tf_title = tb_title.text_frame
    tf_title.word_wrap = True
    _add_run(
        tf_title.paragraphs[0],
        deck.judul_presentasi,
        size=40 if len(deck.judul_presentasi) <= 45 else 34,
        color=theme["cover_text"],
        bold=True,
    )

    tb_sub = slide.shapes.add_textbox(Inches(0.85), Inches(3.95), Inches(10.8), Inches(1.1))
    tf_sub = tb_sub.text_frame
    tf_sub.word_wrap = True
    _add_run(tf_sub.paragraphs[0], deck.subjudul, size=20, color=theme["cover_sub"])

    tb_meta = slide.shapes.add_textbox(Inches(0.85), Inches(5.65), Inches(11.4), Inches(1.2))
    tf_meta = tb_meta.text_frame
    tf_meta.word_wrap = True

    _add_run(
        tf_meta.paragraphs[0],
        f"Disusun oleh: {deck.nama_penyusun}",
        size=15,
        color=theme["cover_text"],
        bold=True,
    )

    p_m2 = tf_meta.add_paragraph()
    p_m2.space_before = Pt(4)
    _add_run(
        p_m2,
        f"{deck.satuan_pendidikan}  |  Tahun Pelajaran {deck.tahun_pelajaran}",
        size=13,
        color=theme["cover_sub"],
    )

    slide.notes_slide.notes_text_frame.text = (
        f"Slide pembuka untuk materi '{deck.judul_presentasi}' ({deck.mata_pelajaran}, {deck.fase_kelas}). "
        "Sapa peserta didik dan perkenalkan gambaran umum topik hari ini."
    )


def _add_content_slide(
    prs: Presentation,
    deck: DeckPresentasi,
    item: SlideItem,
    slide_index: int,
    total_slides: int,
    theme: dict,
):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_slide_bg(slide, theme["bg"])

    _add_rect(slide, Inches(0), Inches(0), Inches(13.333), Inches(1.32), theme["primary"])
    _add_rect(slide, Inches(0), Inches(1.32), Inches(13.333), Inches(0.06), theme["accent"])

    badge_text = TYPE_LABELS.get(item.tipe, "MATERI INTI")
    tb_badge = slide.shapes.add_textbox(Inches(0.65), Inches(0.16), Inches(6.0), Inches(0.3))
    _add_run(tb_badge.text_frame.paragraphs[0], badge_text, size=11, color=theme["accent"], bold=True)

    tb_judul = slide.shapes.add_textbox(Inches(0.65), Inches(0.45), Inches(11.9), Inches(0.75))
    tf_judul = tb_judul.text_frame
    tf_judul.word_wrap = True
    _add_run(
        tf_judul.paragraphs[0],
        item.judul,
        size=26 if len(item.judul) <= 52 else 22,
        color=RGBColor(0xFF, 0xFF, 0xFF),
        bold=True,
    )

    has_highlight = bool(item.kotak_sorotan and item.kotak_sorotan.strip())

    poin_width = Inches(7.7) if has_highlight else Inches(12.0)
    tb_poin = slide.shapes.add_textbox(Inches(0.7), Inches(1.75), poin_width, Inches(4.95))
    tf_poin = tb_poin.text_frame
    tf_poin.word_wrap = True

    font_size = 18 if len(item.poin) <= 4 else 16
    for idx, point_text in enumerate(item.poin):
        p = tf_poin.paragraphs[0] if idx == 0 else tf_poin.add_paragraph()
        p.space_before = Pt(0 if idx == 0 else 12)
        p.space_after = Pt(4)
        p.line_spacing = 1.2

        _add_run(p, "▸  ", size=font_size, color=theme["accent"], bold=True)
        _add_run(p, point_text, size=font_size, color=theme["text"])

    if has_highlight:
        card = _add_rect(
            slide,
            Inches(8.75),
            Inches(1.85),
            Inches(3.95),
            Inches(4.55),
            theme["card_bg"],
            shape_type=MSO_SHAPE.ROUNDED_RECTANGLE,
        )
        card.adjustments[0] = 0.06
        _add_rect(slide, Inches(8.75), Inches(1.85), Inches(0.12), Inches(4.55), theme["accent"])

        tb_card = slide.shapes.add_textbox(Inches(9.05), Inches(2.1), Inches(3.45), Inches(4.1))
        tf_card = tb_card.text_frame
        tf_card.word_wrap = True
        tf_card.vertical_anchor = MSO_ANCHOR.TOP

        _add_run(
            tf_card.paragraphs[0],
            "PERTANYAAN / FOKUS" if item.tipe in ("tujuan", "aktivitas") else "POIN KUNCI / CONTOH",
            size=12,
            color=theme["accent"],
            bold=True,
        )

        p_cb = tf_card.add_paragraph()
        p_cb.space_before = Pt(12)
        p_cb.line_spacing = 1.25
        _add_run(p_cb, item.kotak_sorotan, size=15, color=theme["card_text"])

    _add_rect(slide, Inches(0.65), Inches(6.92), Inches(12.0), Inches(0.02), theme["muted"])

    tb_foot = slide.shapes.add_textbox(Inches(0.65), Inches(7.0), Inches(9.5), Inches(0.35))
    _add_run(
        tb_foot.text_frame.paragraphs[0],
        f"{deck.satuan_pendidikan}  •  {deck.mata_pelajaran} ({deck.fase_kelas})",
        size=10,
        color=theme["muted"],
    )

    tb_num = slide.shapes.add_textbox(Inches(10.8), Inches(7.0), Inches(1.85), Inches(0.35))
    p_num = tb_num.text_frame.paragraphs[0]
    p_num.alignment = PP_ALIGN.RIGHT
    _add_run(p_num, f"{slide_index} / {total_slides}", size=10, color=theme["muted"], bold=True)

    if item.catatan_guru:
        slide.notes_slide.notes_text_frame.text = item.catatan_guru


def export_ppt_to_pptx(
    deck: DeckPresentasi,
    output_path: str,
    kop_config: Optional[dict] = None,
):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    theme = THEMES.get(deck.tema_warna, THEMES["navy"])
    total_slides = len(deck.slides) + 1

    _add_cover_slide(prs, deck, theme, kop_config)
    for idx, slide_item in enumerate(deck.slides, start=2):
        _add_content_slide(prs, deck, slide_item, idx, total_slides, theme)

    prs.save(output_path)
    print(f"File PowerPoint siap tayang tersimpan di: {output_path}")


# ==================== EXPORTER SLIDE PDF (.pdf — 16:9) ====================

def _rgb_norm(c: RGBColor) -> Tuple[float, float, float]:
    """Konversi RGBColor (0-255) menjadi tuple float (0.0-1.0) untuk PyMuPDF."""
    return (c[0] / 255.0, c[1] / 255.0, c[2] / 255.0)


def _insert_text_fit(
    page: pymupdf.Page,
    rect: pymupdf.Rect,
    text: str,
    fontsize: float,
    color: Tuple[float, float, float],
    bold: bool = False,
    align: int = pymupdf.TEXT_ALIGN_LEFT,
    min_size: float = 10.0,
) -> float:
    """Menulis teks ke kotak PDF; otomatis mengecilkan font jika melebihi ruang."""
    fontname = "hebo" if bold else "helv"
    size = fontsize
    while size >= min_size:
        rc = page.insert_textbox(
            rect,
            str(text),
            fontsize=size,
            fontname=fontname,
            color=color,
            align=align,
        )
        if rc >= 0:
            return rc
        size -= 1.5
    return -1.0


def export_ppt_to_pdf(
    deck: DeckPresentasi,
    output_path: str,
    kop_config: Optional[dict] = None,
):
    """Merender presentasi 16:9 (960x540 pt) langsung menjadi PDF siap tayang via PyMuPDF."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    pdf = pymupdf.open()
    W, H = 960.0, 540.0  # 13.333 x 7.5 inci pada 72 dpi

    raw_theme = THEMES.get(deck.tema_warna, THEMES["navy"])
    t = {k: _rgb_norm(v) for k, v in raw_theme.items()}
    white = (1.0, 1.0, 1.0)
    total_slides = len(deck.slides) + 1

    # --- SLIDE 1: COVER ---
    p_cov = pdf.new_page(width=W, height=H)
    p_cov.draw_rect(pymupdf.Rect(0, 0, W, H), color=None, fill=t["cover_bg"])
    p_cov.draw_rect(pymupdf.Rect(0, 0, 23, H), color=None, fill=t["accent"])
    p_cov.draw_rect(pymupdf.Rect(61, 385, 220, 391), color=None, fill=t["accent"])

    kop = kop_config or {}
    logo_x = 840.0
    for key in ("logo_kanan", "logo_kiri"):
        logo_path = kop.get(key, "")
        if logo_path and os.path.isfile(logo_path):
            try:
                p_cov.insert_image(
                    pymupdf.Rect(logo_x, 32, logo_x + 76, 98),
                    filename=logo_path,
                    keep_proportion=True,
                )
                logo_x -= 88.0
            except Exception:
                pass

    _insert_text_fit(
        p_cov,
        pymupdf.Rect(61, 54, 720, 92),
        f"{deck.mata_pelajaran.upper()}  •  {deck.fase_kelas.upper()}",
        fontsize=13,
        color=t["accent"],
        bold=True,
    )
    _insert_text_fit(
        p_cov,
        pymupdf.Rect(61, 112, 885, 280),
        deck.judul_presentasi,
        fontsize=38 if len(deck.judul_presentasi) <= 45 else 32,
        color=t["cover_text"],
        bold=True,
    )
    _insert_text_fit(
        p_cov,
        pymupdf.Rect(61, 285, 840, 368),
        deck.subjudul,
        fontsize=18,
        color=t["cover_sub"],
    )
    _insert_text_fit(
        p_cov,
        pymupdf.Rect(61, 408, 860, 442),
        f"Disusun oleh: {deck.nama_penyusun}",
        fontsize=14,
        color=t["cover_text"],
        bold=True,
    )
    _insert_text_fit(
        p_cov,
        pymupdf.Rect(61, 434, 860, 470),
        f"{deck.satuan_pendidikan}  |  Tahun Pelajaran {deck.tahun_pelajaran}",
        fontsize=12.5,
        color=t["cover_sub"],
    )

    # --- SLIDE 2..N: ISI MATERI ---
    for idx, item in enumerate(deck.slides, start=2):
        page = pdf.new_page(width=W, height=H)
        page.draw_rect(pymupdf.Rect(0, 0, W, H), color=None, fill=t["bg"])

        # Header Bar
        page.draw_rect(pymupdf.Rect(0, 0, W, 95), color=None, fill=t["primary"])
        page.draw_rect(pymupdf.Rect(0, 95, W, 100), color=None, fill=t["accent"])

        badge_text = TYPE_LABELS.get(item.tipe, "MATERI INTI")
        _insert_text_fit(
            page,
            pymupdf.Rect(46, 13, 500, 34),
            badge_text,
            fontsize=10.5,
            color=t["accent"],
            bold=True,
        )
        _insert_text_fit(
            page,
            pymupdf.Rect(46, 34, 912, 90),
            item.judul,
            fontsize=24 if len(item.judul) <= 52 else 20,
            color=white,
            bold=True,
        )

        has_highlight = bool(item.kotak_sorotan and item.kotak_sorotan.strip())

        # Area Poin Utama
        poin_x = 50.0
        poin_right = 602.0 if has_highlight else 912.0
        cur_y = 128.0
        max_y = 486.0
        base_fs = 16.5 if len(item.poin) <= 4 else 14.5

        for point_text in item.poin:
            if cur_y >= max_y - 20:
                break
            # Kotak kecil aksen sebagai bullet (bebas masalah glyph font)
            page.draw_rect(
                pymupdf.Rect(poin_x, cur_y + 5, poin_x + 7, cur_y + 12),
                color=None,
                fill=t["accent"],
            )
            avail_h = max(36.0, max_y - cur_y)
            box = pymupdf.Rect(poin_x + 16, cur_y, poin_right, cur_y + avail_h)
            rc = _insert_text_fit(page, box, point_text, fontsize=base_fs, color=t["text"])
            used_h = (avail_h - rc) if rc >= 0 else 44.0
            cur_y += max(used_h + 12.0, 28.0)

        # Kartu Sorotan di Kanan (jika ada)
        if has_highlight:
            page.draw_rect(pymupdf.Rect(630, 132, 914, 462), color=None, fill=t["card_bg"])
            page.draw_rect(pymupdf.Rect(630, 132, 639, 462), color=None, fill=t["accent"])

            card_title = (
                "PERTANYAAN / FOKUS"
                if item.tipe in ("tujuan", "aktivitas")
                else "POIN KUNCI / CONTOH"
            )
            _insert_text_fit(
                page,
                pymupdf.Rect(654, 150, 898, 176),
                card_title,
                fontsize=11.5,
                color=t["accent"],
                bold=True,
            )
            _insert_text_fit(
                page,
                pymupdf.Rect(654, 184, 898, 448),
                item.kotak_sorotan,
                fontsize=14,
                color=t["card_text"],
            )

        # Footer & Nomor Halaman
        page.draw_rect(pymupdf.Rect(46, 498, 914, 499.5), color=None, fill=t["muted"])
        _insert_text_fit(
            page,
            pymupdf.Rect(46, 505, 760, 530),
            f"{deck.satuan_pendidikan}  •  {deck.mata_pelajaran} ({deck.fase_kelas})",
            fontsize=9.5,
            color=t["muted"],
        )
        _insert_text_fit(
            page,
            pymupdf.Rect(780, 505, 914, 530),
            f"{idx} / {total_slides}",
            fontsize=9.5,
            color=t["muted"],
            bold=True,
            align=pymupdf.TEXT_ALIGN_RIGHT,
        )

    pdf.save(output_path)
    pdf.close()
    print(f"File PDF Presentasi siap tayang tersimpan di: {output_path}")
