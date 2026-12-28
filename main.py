import datetime
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Optional, Tuple

from ai_generator import generate_rpp_from_module
from buat_template import create_starter_template
from exporter import export_rpp_to_docx, resolve_unique_output_paths
from pdf_extractor import (
    SUPPORTED_EXTENSIONS,
    extract_document_text,
    get_pdf_page_count,
)
from profil_manager import (
    MODEL_PEMBELAJARAN_PRESETS,
    get_or_create_profile,
    load_profile,
    prompt_document_params,
    save_profile,
)

BULAN_ID = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]


def _today_indonesian() -> str:
    now = datetime.datetime.now()
    return f"{now.day} {BULAN_ID[now.month]} {now.year}"


def _open_file_explorer() -> Optional[str]:
    """Membuka dialog File Explorer Windows agar pengguna bebas memilih file apa saja."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        root.update()

        file_path = filedialog.askopenfilename(
            title="Pilih Dokumen Modul Referensi",
            filetypes=[
                ("Dokumen Modul (PDF, Word, TXT)", "*.pdf *.docx *.txt"),
                ("PDF Files", "*.pdf"),
                ("Word Documents", "*.docx"),
                ("Text Files", "*.txt"),
            ],
        )
        root.destroy()
        return file_path if file_path else None
    except Exception as e:
        print(f"Dialog File Explorer tidak tersedia ({e}). Silakan masukkan path secara manual.")
        return None


def _scan_local_documents() -> list:
    """Memindai file modul yang ada di folder proyek utama dan folder input/."""
    found = []
    for folder in (".", "input"):
        if not os.path.isdir(folder):
            continue
        for entry in sorted(os.listdir(folder)):
            full_path = os.path.join(folder, entry)
            if os.path.isfile(full_path) and entry.lower().endswith(SUPPORTED_EXTENSIONS):
                normalized = os.path.normpath(full_path)
                if normalized not in found:
                    found.append(normalized)
    return found


def _clean_cli_path(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("& "):
        cleaned = cleaned[2:].strip()
    return cleaned.strip('"').strip("'")


def select_document_interactively() -> str:
    while True:
        local_files = _scan_local_documents()

        print("\n=== PILIH DOKUMEN MODUL REFERENSI ===")
        print("  [0] Buka File Explorer Windows (pilih dari folder mana saja)")
        for idx, fpath in enumerate(local_files, start=1):
            print(f"  [{idx}] {fpath}")
        print("  Atau langsung tempel / drag-and-drop path file ke terminal (ketik 'q' untuk batal).")

        choice = input("\nPilihan Anda [Enter = Buka File Explorer]: ").strip()

        if choice.lower() == "q":
            raise SystemExit("Proses dibatalkan oleh pengguna.")

        if choice == "" or choice == "0":
            picked = _open_file_explorer()
            if picked and os.path.isfile(picked):
                return picked
            print("Belum ada file yang dipilih. Silakan coba lagi.")
            continue

        if choice.isdigit():
            num = int(choice)
            if 1 <= num <= len(local_files):
                return local_files[num - 1]
            print(f"Nomor {num} tidak ada di daftar. Silakan coba lagi.")
            continue

        manual_path = _clean_cli_path(choice)
        if os.path.isfile(manual_path):
            if manual_path.lower().endswith(SUPPORTED_EXTENSIONS):
                return manual_path
            print(f"Format file tidak didukung. Gunakan: {', '.join(SUPPORTED_EXTENSIONS)}")
        else:
            print(f"File tidak ditemukan: {manual_path}")


def prompt_pdf_page_range(pdf_path: str) -> Tuple[int, Optional[int]]:
    total_pages = get_pdf_page_count(pdf_path)
    print(f"Terdeteksi PDF dengan total {total_pages} halaman.")

    raw_start = input("Halaman awal [Enter = 1]: ").strip()
    raw_end = input(f"Halaman akhir [Enter = {total_pages} / semua]: ").strip()

    start_page = int(raw_start) if raw_start.isdigit() and int(raw_start) >= 1 else 1
    end_page = int(raw_end) if raw_end.isdigit() and int(raw_end) >= start_page else None
    return start_page, end_page


def _enforce_user_identity(rpp_result, user_config: dict):
    """Memastikan data identitas & penandatangan 100% sesuai input pengguna, bukan tebakan AI."""
    rpp_result.identitas.nama_penyusun = user_config["nama_penyusun"]
    rpp_result.identitas.satuan_pendidikan = user_config["satuan_pendidikan"]
    rpp_result.identitas.tahun_pelajaran = user_config["tahun_pelajaran"]
    rpp_result.identitas.fase_kelas = user_config["fase_kelas"]
    rpp_result.identitas.alokasi_waktu = user_config["alokasi_waktu"]
    rpp_result.identitas.model_pembelajaran = user_config["model_pembelajaran"]
    rpp_result.identitas.target_peserta_didik = user_config["target_peserta_didik"]

    if user_config["mata_pelajaran"]:
        rpp_result.identitas.mata_pelajaran = user_config["mata_pelajaran"]
    if user_config["topik_materi"]:
        rpp_result.identitas.topik_materi = user_config["topik_materi"]

    rpp_result.penandatangan.kota_tanggal = user_config["kota_tanggal"]
    rpp_result.penandatangan.nama_kepala_sekolah = user_config["nama_kepala_sekolah"]
    rpp_result.penandatangan.nip_kepala_sekolah = user_config["nip_kepala_sekolah"]
    rpp_result.penandatangan.nip_penyusun = user_config["nip_penyusun"]


def execute_generation(
    doc_path: str,
    halaman_awal: int,
    halaman_akhir: Optional[int],
    user_config: dict,
    kop_config: Optional[dict],
    nama_dokumen: str = "",
    status_callback=None,
) -> Tuple[str, str, str, float]:
    """Menjalankan pipeline inti (dipakai bersama oleh mode CLI dan GUI)."""
    def _notify(msg: str):
        print(msg)
        if status_callback:
            status_callback(msg)

    template_path = "templates/template_rpp.docx"
    if not os.path.exists(template_path):
        create_starter_template(template_path)

    start_time = time.time()

    _notify(f"[1/3] Membaca dokumen {os.path.basename(doc_path)}...")
    module_text = extract_document_text(doc_path, halaman_awal, halaman_akhir)

    _notify("[2/3] Menyusun RPP terstruktur via Multi-Provider AI Router...")
    rpp_result, used_provider = generate_rpp_from_module(module_text, user_config)
    _enforce_user_identity(rpp_result, user_config)

    json_path, docx_path = resolve_unique_output_paths(
        output_dir="output",
        custom_name=nama_dokumen,
        rpp_data=rpp_result,
    )

    with open(json_path, "w", encoding="utf-8") as f:
        f.write(rpp_result.model_dump_json(indent=2))

    _notify("[3/3] Merender dokumen ke format Word (.docx) dengan Kop Surat...")
    export_rpp_to_docx(
        rpp_data=rpp_result,
        template_path=template_path,
        output_path=docx_path,
        kop_config=kop_config,
    )

    elapsed = time.time() - start_time
    _notify(f"Selesai dalam {elapsed:.1f} detik ({used_provider}) -> {docx_path}")
    return json_path, docx_path, used_provider, elapsed


def run_pipeline():
    """Mode terminal interaktif (CLI)."""
    profile = get_or_create_profile()
    doc_path = select_document_interactively()
    print(f"\nDokumen dipilih: {doc_path}")

    halaman_awal, halaman_akhir = 1, None
    if doc_path.lower().endswith(".pdf"):
        halaman_awal, halaman_akhir = prompt_pdf_page_range(doc_path)

    user_config = prompt_document_params(profile)
    nama_dokumen = input(
        "\nMasukkan nama dokumen output [Enter = otomatis dari Mapel & Topik]: "
    ).strip()

    execute_generation(
        doc_path=doc_path,
        halaman_awal=halaman_awal,
        halaman_akhir=halaman_akhir,
        user_config=user_config,
        kop_config=profile.get("kop_surat"),
        nama_dokumen=nama_dokumen,
    )


class RPPUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Guru AI — Generator Modul Ajar / RPP")
        self.root.geometry("680x620")
        self.root.resizable(True, True)

        self.profile = load_profile() or {}
        self.create_widgets()

    def _add_row(self, parent, row: int, label_text: str, default: str = "") -> tk.Entry:
        tk.Label(parent, text=label_text, anchor="w").grid(row=row, column=0, sticky="w", padx=6, pady=4)
        entry = tk.Entry(parent, width=52)
        entry.insert(0, default)
        entry.grid(row=row, column=1, columnspan=2, sticky="ew", padx=6, pady=4)
        return entry

    def create_widgets(self):
        container = ttk.Frame(self.root, padding=14)
        container.pack(fill="both", expand=True)

        # --- Bagian 1: Dokumen Modul ---
        doc_frame = ttk.LabelFrame(container, text="1. Dokumen Modul Referensi", padding=10)
        doc_frame.pack(fill="x", pady=(0, 10))
        doc_frame.columnconfigure(1, weight=1)

        tk.Label(doc_frame, text="File Modul:").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        self.file_entry = tk.Entry(doc_frame)
        self.file_entry.grid(row=0, column=1, sticky="ew", padx=6, pady=4)
        ttk.Button(doc_frame, text="Pilih File...", command=self.open_file_explorer).grid(row=0, column=2, padx=6, pady=4)

        page_row = ttk.Frame(doc_frame)
        page_row.grid(row=1, column=0, columnspan=3, sticky="w", padx=6, pady=4)
        tk.Label(page_row, text="Halaman PDF — Awal:").pack(side="left")
        self.start_page_entry = tk.Entry(page_row, width=6)
        self.start_page_entry.insert(0, "1")
        self.start_page_entry.pack(side="left", padx=(4, 12))
        tk.Label(page_row, text="Akhir (kosong = semua):").pack(side="left")
        self.end_page_entry = tk.Entry(page_row, width=6)
        self.end_page_entry.pack(side="left", padx=4)
        self.page_info_label = tk.Label(page_row, text="", fg="#555555")
        self.page_info_label.pack(side="left", padx=10)

        # --- Bagian 2: Profil Guru & Kop Sekolah ---
        kop = self.profile.get("kop_surat", {})
        prof_frame = ttk.LabelFrame(container, text="2. Profil Guru & Kop Surat (otomatis tersimpan)", padding=10)
        prof_frame.pack(fill="x", pady=(0, 10))
        prof_frame.columnconfigure(1, weight=1)

        self.instansi_entry = self._add_row(prof_frame, 0, "Instansi / Dinas / Yayasan:", kop.get("instansi", ""))
        self.sekolah_entry = self._add_row(prof_frame, 1, "Satuan Pendidikan *:", self.profile.get("satuan_pendidikan", ""))
        self.alamat_entry = self._add_row(prof_frame, 2, "Alamat Sekolah:", kop.get("alamat", ""))
        self.penyusun_entry = self._add_row(prof_frame, 3, "Nama Penyusun *:", self.profile.get("nama_penyusun", ""))
        self.kepsek_entry = self._add_row(
            prof_frame, 4, "Nama Kepala Sekolah:", self.profile.get("nama_kepala_sekolah", "")
        )

        # --- Bagian 3: Parameter RPP ---
        param_frame = ttk.LabelFrame(container, text="3. Parameter Dokumen RPP", padding=10)
        param_frame.pack(fill="x", pady=(0, 10))
        param_frame.columnconfigure(1, weight=1)

        self.mapel_entry = self._add_row(param_frame, 0, "Mata Pelajaran (kosong = otomatis):", "")
        self.topik_entry = self._add_row(param_frame, 1, "Topik Materi (kosong = otomatis):", "")
        self.fase_entry = self._add_row(param_frame, 2, "Fase / Kelas:", "Fase E / Kelas X")
        self.alokasi_entry = self._add_row(param_frame, 3, "Alokasi Waktu:", "2 JP (2 x 45 Menit)")

        tk.Label(param_frame, text="Model Pembelajaran:", anchor="w").grid(row=4, column=0, sticky="w", padx=6, pady=4)
        self.model_combo = ttk.Combobox(param_frame, values=MODEL_PEMBELAJARAN_PRESETS, width=49)
        self.model_combo.set(MODEL_PEMBELAJARAN_PRESETS[0])
        self.model_combo.grid(row=4, column=1, columnspan=2, sticky="ew", padx=6, pady=4)

        self.output_name_entry = self._add_row(param_frame, 5, "Nama File Output (kosong = otomatis):", "")

        # --- Tombol Aksi & Status ---
        action_frame = ttk.Frame(container)
        action_frame.pack(fill="x", pady=(4, 6))

        self.generate_btn = ttk.Button(action_frame, text="Generate RPP (.docx)", command=self.start_generation)
        self.generate_btn.pack(side="left")

        self.progress = ttk.Progressbar(action_frame, mode="indeterminate", length=200)
        self.progress.pack(side="left", padx=12)

        self.status_var = tk.StringVar(value="Siap. Pilih dokumen modul lalu klik Generate.")
        tk.Label(container, textvariable=self.status_var, anchor="w", fg="#1B365D", wraplength=640).pack(
            fill="x", pady=(4, 0)
        )

    def open_file_explorer(self):
        file_path = filedialog.askopenfilename(
            title="Pilih Dokumen Modul Referensi",
            filetypes=[
                ("Dokumen Modul (PDF, Word, TXT)", "*.pdf *.docx *.txt"),
                ("PDF Files", "*.pdf"),
                ("Word Documents", "*.docx"),
                ("Text Files", "*.txt"),
            ],
        )
        if not file_path:
            return

        self.file_entry.delete(0, tk.END)
        self.file_entry.insert(0, file_path)

        if file_path.lower().endswith(".pdf"):
            try:
                total = get_pdf_page_count(file_path)
                self.page_info_label.config(text=f"(Total {total} halaman)")
            except Exception:
                self.page_info_label.config(text="")
        else:
            self.page_info_label.config(text="(Non-PDF: baca seluruh isi)")

    def _set_status(self, message: str):
        self.root.after(0, lambda: self.status_var.set(message))

    def start_generation(self):
        doc_path = self.file_entry.get().strip()
        satuan_pendidikan = self.sekolah_entry.get().strip()
        nama_penyusun = self.penyusun_entry.get().strip()

        if not doc_path or not os.path.isfile(doc_path):
            messagebox.showwarning("Dokumen Belum Dipilih", "Silakan pilih file modul yang valid terlebih dahulu.")
            return
        if not satuan_pendidikan or not nama_penyusun:
            messagebox.showwarning("Data Wajib Kosong", "Satuan Pendidikan dan Nama Penyusun wajib diisi.")
            return

        raw_start = self.start_page_entry.get().strip()
        raw_end = self.end_page_entry.get().strip()
        start_page = int(raw_start) if raw_start.isdigit() and int(raw_start) >= 1 else 1
        end_page = int(raw_end) if raw_end.isdigit() and int(raw_end) >= start_page else None

        # Simpan pembaruan profil agar tidak perlu mengisi ulang di sesi berikutnya
        old_kop = self.profile.get("kop_surat", {})
        updated_profile = {
            "nama_penyusun": nama_penyusun,
            "nip_penyusun": self.profile.get("nip_penyusun", "-"),
            "satuan_pendidikan": satuan_pendidikan,
            "tahun_pelajaran": self.profile.get("tahun_pelajaran", "2026/2027"),
            "kota": self.profile.get("kota", "Bekasi"),
            "nama_kepala_sekolah": self.kepsek_entry.get().strip() or "........................................",
            "nip_kepala_sekolah": self.profile.get("nip_kepala_sekolah", "-"),
            "kop_surat": {
                "instansi": self.instansi_entry.get().strip().upper(),
                "nama_sekolah": satuan_pendidikan.upper(),
                "alamat": self.alamat_entry.get().strip(),
                "kontak": old_kop.get("kontak", ""),
                "logo_kiri": old_kop.get("logo_kiri", ""),
                "logo_kanan": old_kop.get("logo_kanan", ""),
            },
        }
        self.profile = updated_profile
        save_profile(updated_profile)

        user_config = {
            "nama_penyusun": updated_profile["nama_penyusun"],
            "nip_penyusun": updated_profile["nip_penyusun"],
            "satuan_pendidikan": updated_profile["satuan_pendidikan"],
            "tahun_pelajaran": updated_profile["tahun_pelajaran"],
            "mata_pelajaran": self.mapel_entry.get().strip(),
            "fase_kelas": self.fase_entry.get().strip() or "Fase E / Kelas X",
            "topik_materi": self.topik_entry.get().strip(),
            "alokasi_waktu": self.alokasi_entry.get().strip() or "2 JP (2 x 45 Menit)",
            "model_pembelajaran": self.model_combo.get().strip() or MODEL_PEMBELAJARAN_PRESETS[0],
            "target_peserta_didik": "Peserta didik reguler / tipikal",
            "kota_tanggal": f"{updated_profile['kota']}, {_today_indonesian()}",
            "nama_kepala_sekolah": updated_profile["nama_kepala_sekolah"],
            "nip_kepala_sekolah": updated_profile["nip_kepala_sekolah"],
        }
        nama_dokumen = self.output_name_entry.get().strip()

        self.generate_btn.config(state="disabled")
        self.progress.start(10)

        def _worker():
            try:
                _, docx_path, used_provider, elapsed = execute_generation(
                    doc_path=doc_path,
                    halaman_awal=start_page,
                    halaman_akhir=end_page,
                    user_config=user_config,
                    kop_config=updated_profile["kop_surat"],
                    nama_dokumen=nama_dokumen,
                    status_callback=self._set_status,
                )
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Berhasil",
                        f"RPP selesai dibuat dalam {elapsed:.1f} detik.\n"
                        f"Model: {used_provider}\n\n"
                        f"File tersimpan di:\n{os.path.abspath(docx_path)}",
                    ),
                )
            except Exception as exc:
                self._set_status(f"Gagal: {exc}")
                self.root.after(0, lambda err=exc: messagebox.showerror("Terjadi Kesalahan", str(err)))
            finally:
                self.root.after(0, self._finish_ui_state)

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_ui_state(self):
        self.progress.stop()
        self.generate_btn.config(state="normal")

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    if "--cli" in sys.argv:
        run_pipeline()
    else:
        root = tk.Tk()
        app = RPPUI(root)
        app.run()
