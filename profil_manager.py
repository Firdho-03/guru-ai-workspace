import datetime
import json
import os
from typing import Optional

PROFILE_PATH = os.path.join("config", "profil_guru.json")

BULAN_ID = [
    "",
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
]

MODEL_PEMBELAJARAN_PRESETS = [
    "Problem Based Learning (PBL)",
    "Project Based Learning (PjBL)",
    "Discovery Learning",
    "Inquiry Learning",
    "Cooperative Learning",
]


def _pick_image_file(title: str) -> str:
    """Membuka File Explorer untuk memilih file logo (.png/.jpg)."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        root.update()
        path = filedialog.askopenfilename(
            title=title,
            filetypes=[("Gambar Logo (PNG, JPG)", "*.png *.jpg *.jpeg")],
        )
        root.destroy()
        return path or ""
    except Exception:
        return input("Masukkan path file logo secara manual (kosongkan jika tidak ada): ").strip().strip('"')


def _ask(label: str, default: str = "", required: bool = False) -> str:
    """Helper input terminal yang menampilkan nilai bawaan jika sudah ada."""
    while True:
        suffix = f" [{default}]" if default else ""
        val = input(f"  {label}{suffix}: ").strip()
        result = val if val else default
        if required and not result:
            print("    -> Bagian ini wajib diisi.")
            continue
        return result


def _ask_logo(label: str, current_path: str = "") -> str:
    """Menanyakan apakah ingin memakai/mengganti/menghapus logo kop surat."""
    status = os.path.basename(current_path) if current_path else "Tidak ada"
    print(f"  {label} (saat ini: {status})")
    ans = input("    [Enter = pertahankan | p = pilih gambar baru | h = hapus logo]: ").strip().lower()
    if ans == "p":
        picked = _pick_image_file(f"Pilih {label}")
        return picked if picked else current_path
    if ans == "h":
        return ""
    return current_path


def _today_indonesian() -> str:
    now = datetime.datetime.now()
    return f"{now.day} {BULAN_ID[now.month]} {now.year}"


def load_profile() -> Optional[dict]:
    if not os.path.isfile(PROFILE_PATH):
        return None
    try:
        with open(PROFILE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_profile(profile: dict):
    os.makedirs(os.path.dirname(PROFILE_PATH), exist_ok=True)
    with open(PROFILE_PATH, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)
    print(f"Profil tersimpan di: {PROFILE_PATH}")


def edit_profile_interactively(existing: Optional[dict] = None) -> dict:
    """Form pengisian atau penyuntingan Kop Surat, Identitas Guru, dan Kepala Sekolah."""
    old = existing or {}
    old_kop = old.get("kop_surat", {})

    print("\n=== PENGATURAN KOP SURAT & PROFIL SEKOLAH ===")
    print("(Tekan Enter untuk mempertahankan nilai di dalam kurung siku, atau kosongkan bagian opsional)")
    instansi = _ask(
        "Baris Instansi / Dinas / Yayasan (opsional, mis. DINAS PENDIDIKAN KOTA BEKASI)",
        old_kop.get("instansi", ""),
    )
    satuan_pendidikan = _ask(
        "Nama Satuan Pendidikan / Sekolah (wajib)",
        old.get("satuan_pendidikan", ""),
        required=True,
    )
    alamat = _ask(
        "Alamat Lengkap Sekolah (opsional)",
        old_kop.get("alamat", ""),
    )
    kontak = _ask(
        "Kontak / Telp / Email / Website (opsional)",
        old_kop.get("kontak", ""),
    )
    logo_kiri = _ask_logo("Logo Kiri (mis. Logo Pemda / Yayasan)", old_kop.get("logo_kiri", ""))
    logo_kanan = _ask_logo("Logo Kanan (mis. Logo Sekolah)", old_kop.get("logo_kanan", ""))

    print("\n=== IDENTITAS GURU & PENANDATANGAN ===")
    nama_penyusun = _ask(
        "Nama Lengkap Penyusun + Gelar (wajib)",
        old.get("nama_penyusun", ""),
        required=True,
    )
    nip_penyusun = _ask(
        "NIP / NUPTK Penyusun (opsional)",
        old.get("nip_penyusun", "-"),
    )
    nama_kepala_sekolah = _ask(
        "Nama Kepala Sekolah + Gelar (opsional)",
        old.get("nama_kepala_sekolah", "........................................"),
    )
    nip_kepala_sekolah = _ask(
        "NIP Kepala Sekolah (opsional)",
        old.get("nip_kepala_sekolah", "-"),
    )
    kota = _ask("Kota / Kabupaten (untuk tanggal tanda tangan)", old.get("kota", "Bekasi"))
    tahun_pelajaran = _ask("Tahun Pelajaran", old.get("tahun_pelajaran", "2026/2027"))

    profile = {
        "nama_penyusun": nama_penyusun,
        "nip_penyusun": nip_penyusun,
        "satuan_pendidikan": satuan_pendidikan,
        "tahun_pelajaran": tahun_pelajaran,
        "kota": kota,
        "nama_kepala_sekolah": nama_kepala_sekolah,
        "nip_kepala_sekolah": nip_kepala_sekolah,
        "kop_surat": {
            "instansi": instansi.upper() if instansi else "",
            "nama_sekolah": satuan_pendidikan.upper(),
            "alamat": alamat,
            "kontak": kontak,
            "logo_kiri": logo_kiri,
            "logo_kanan": logo_kanan,
        },
    }
    save_profile(profile)
    return profile


def get_or_create_profile() -> dict:
    """Memuat profil tersimpan atau memandu pengguna mengisi profil baru."""
    profile = load_profile()
    if not profile:
        print("\nBelum ada profil guru/sekolah tersimpan. Silakan isi data berikut sekali saja:")
        return edit_profile_interactively()

    kop = profile.get("kop_surat", {})
    print("\n=== PROFIL GURU & KOP SURAT TERSIMPAN ===")
    print(f"  Instansi   : {kop.get('instansi') or '-'}")
    print(f"  Sekolah    : {profile.get('satuan_pendidikan')}")
    print(f"  Alamat     : {kop.get('alamat') or '-'}")
    print(f"  Penyusun   : {profile.get('nama_penyusun')} (NIP: {profile.get('nip_penyusun')})")
    print(f"  Kep. Sek.  : {profile.get('nama_kepala_sekolah')}")
    print(f"  Logo       : Kiri={'Ada' if kop.get('logo_kiri') else 'Tidak'} | Kanan={'Ada' if kop.get('logo_kanan') else 'Tidak'}")

    action = input("\nGunakan profil ini? [Enter = Ya | e = Edit profil & kop surat]: ").strip().lower()
    if action == "e":
        return edit_profile_interactively(profile)
    return profile


def prompt_document_params(profile: dict) -> dict:
    """Menanyakan parameter spesifik RPP untuk dokumen yang sedang dibuat."""
    print("\n=== PARAMETER RPP DOKUMEN INI ===")
    mata_pelajaran = input("  Mata Pelajaran [Enter = Deteksi otomatis dari modul]: ").strip()
    topik_materi = input("  Topik / Judul Materi [Enter = Deteksi otomatis dari modul]: ").strip()
    fase_kelas = _ask("Fase / Kelas (mis. Fase D / Kelas VIII, Fase F / Kelas XI)", "Fase E / Kelas X")
    alokasi_waktu = _ask("Alokasi Waktu", "2 JP (2 x 45 Menit)")

    print("  Pilih Model Pembelajaran:")
    for idx, model in enumerate(MODEL_PEMBELAJARAN_PRESETS, start=1):
        print(f"    [{idx}] {model}")
    raw_model = input("  Pilih nomor [Enter = 1] atau ketik nama model lain: ").strip()
    if raw_model == "":
        model_pembelajaran = MODEL_PEMBELAJARAN_PRESETS[0]
    elif raw_model.isdigit() and 1 <= int(raw_model) <= len(MODEL_PEMBELAJARAN_PRESETS):
        model_pembelajaran = MODEL_PEMBELAJARAN_PRESETS[int(raw_model) - 1]
    else:
        model_pembelajaran = raw_model

    target_peserta_didik = _ask("Target Peserta Didik", "Peserta didik reguler / tipikal")
    default_kota_tgl = f"{profile.get('kota', 'Bekasi')}, {_today_indonesian()}"
    kota_tanggal = _ask("Kota & Tanggal Dokumen", default_kota_tgl)

    return {
        "nama_penyusun": profile["nama_penyusun"],
        "nip_penyusun": profile["nip_penyusun"],
        "satuan_pendidikan": profile["satuan_pendidikan"],
        "tahun_pelajaran": profile["tahun_pelajaran"],
        "mata_pelajaran": mata_pelajaran,
        "fase_kelas": fase_kelas,
        "topik_materi": topik_materi,
        "alokasi_waktu": alokasi_waktu,
        "model_pembelajaran": model_pembelajaran,
        "target_peserta_didik": target_peserta_didik,
        "kota_tanggal": kota_tanggal,
        "nama_kepala_sekolah": profile["nama_kepala_sekolah"],
        "nip_kepala_sekolah": profile["nip_kepala_sekolah"],
    }
