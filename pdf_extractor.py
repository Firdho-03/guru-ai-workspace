import os
import threading
from typing import Optional
import pymupdf

_ocr_engine = None
_ocr_lock = threading.Lock()
SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".txt")


def _get_ocr_engine():
    """Lazy-load RapidOCR agar tidak memakan memori saat memproses PDF teks biasa."""
    global _ocr_engine
    if _ocr_engine is None:
        with _ocr_lock:
            if _ocr_engine is None:
                from rapidocr_onnxruntime import RapidOCR
                print("Memuat mesin OCR lokal (RapidOCR)...")
                _ocr_engine = RapidOCR()
    return _ocr_engine


def get_pdf_page_count(pdf_path: str) -> int:
    """Mengembalikan total halaman pada file PDF."""
    doc = pymupdf.open(pdf_path)
    total = len(doc)
    doc.close()
    return total


def extract_pdf_text(
    pdf_path: str,
    start_page: int = 1,
    end_page: Optional[int] = None,
    min_chars_per_page: int = 30,
) -> str:
    """
    Mengekstrak teks PDF pada rentang halaman tertentu (1-indexed).
    Halaman yang minim teks (PDF scan/gambar) otomatis dibaca memakai RapidOCR.
    """
    doc = pymupdf.open(pdf_path)
    total_pages = len(doc)

    if total_pages == 0:
        doc.close()
        raise ValueError("File PDF kosong (0 halaman).")

    start_page = max(1, start_page)
    if end_page is None or end_page > total_pages:
        end_page = total_pages

    if start_page > end_page:
        doc.close()
        raise ValueError(
            f"Halaman awal ({start_page}) lebih besar dari total halaman PDF ({total_pages})."
        )

    extracted_chunks = []
    ocr_pages_count = 0
    ocr_error = ""

    for page_num in range(start_page - 1, end_page):
        page = doc[page_num]
        text = page.get_text("text").strip()

        if len(text) < min_chars_per_page and not ocr_error:
            try:
                ocr_engine = _get_ocr_engine()
                pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
                img_bytes = pix.tobytes("png")
                result, _ = ocr_engine(img_bytes)

                if result:
                    text = "\n".join(line[1] for line in result if len(line) >= 2).strip()
                    ocr_pages_count += 1
            except Exception as exc:
                # Mesin OCR gagal dimuat (mis. pustaka sistem kurang): tetap lanjutkan halaman teks.
                ocr_error = f"{type(exc).__name__}: {exc}"
                print(f"[OCR] Dilewati karena gagal dimuat: {ocr_error}")

        if text:
            extracted_chunks.append(f"--- HALAMAN {page_num + 1} ---\n{text}")

    doc.close()
    full_text = "\n\n".join(extracted_chunks)

    if len(full_text.strip()) < 30:
        if ocr_error:
            raise ValueError(
                "Halaman PDF ini butuh OCR, tetapi mesin OCR tidak dapat dimuat di server. "
                f"Detail: {ocr_error}"
            )
        raise ValueError(
            "Tidak ada teks yang berhasil dibaca bahkan setelah OCR. "
            "Pastikan gambar pada PDF tidak buram atau kosong."
        )

    print(
        f"Ekstraksi selesai: halaman {start_page}-{end_page} (total {total_pages} hal, "
        f"{ocr_pages_count} hal diproses via OCR, {len(full_text)} karakter)."
    )
    return full_text


def extract_docx_text(docx_path: str) -> str:
    """Mengekstrak seluruh paragraf dan isi tabel dari file Word (.docx)."""
    from docx import Document

    doc = Document(docx_path)
    chunks = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            chunks.append(text)

    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                chunks.append(row_text)

    full_text = "\n".join(chunks)
    if len(full_text.strip()) < 30:
        raise ValueError("File Word (.docx) terlalu sedikit teks atau kosong.")

    print(f"Ekstraksi Word selesai: {len(full_text)} karakter.")
    return full_text


def extract_txt_text(txt_path: str) -> str:
    """Mengekstrak isi file teks biasa (.txt)."""
    try:
        with open(txt_path, "r", encoding="utf-8") as f:
            full_text = f.read().strip()
    except UnicodeDecodeError:
        with open(txt_path, "r", encoding="latin-1") as f:
            full_text = f.read().strip()

    if len(full_text) < 30:
        raise ValueError("File teks (.txt) terlalu sedikit isi atau kosong.")

    print(f"Ekstraksi TXT selesai: {len(full_text)} karakter.")
    return full_text


def extract_document_text(
    file_path: str,
    start_page: int = 1,
    end_page: Optional[int] = None,
) -> str:
    """Router ekstraksi otomatis berdasarkan ekstensi file (.pdf, .docx, .txt)."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"File tidak ditemukan: {file_path}")

    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return extract_pdf_text(file_path, start_page=start_page, end_page=end_page)
    if ext == ".docx":
        return extract_docx_text(file_path)
    if ext == ".txt":
        return extract_txt_text(file_path)

    raise ValueError(
        f"Format '{ext}' belum didukung. Gunakan file: {', '.join(SUPPORTED_EXTENSIONS)}"
    )
