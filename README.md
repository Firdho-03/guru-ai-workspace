# Guru AI Workspace (v1.0.0)

Aplikasi web berbasis **FastAPI** dan **PWA** untuk menyusun perangkat ajar Kurikulum Merdeka secara otomatis dari satu modul referensi (PDF digital/scan, DOCX, atau TXT).

## Fitur Utama
- **Generator Modul Ajar / RPP (.docx)**: Kop surat, logo sekolah, identitas, sintaks model pembelajaran, rubrik KKTP, dan LKPD.
- **Generator Bank Soal & Kisi-Kisi (.docx & .xlsx)**: Naskah soal siswa, tabel kisi-kisi (C1-C6), kunci jawaban, pembahasan, dan pedoman penskoran.
- **Generator Presentasi 16:9 (.pptx & .pdf)**: Slide siap tayang dengan kotak sorotan, 3 tema warna, dan Speaker Notes.
- **Paket Ajar 1-Klik (.zip)**: Menghasilkan RPP, Bank Soal, dan PPT sekaligus dalam satu arsip.
- **Pustaka Modul & Cache OCR**: Ekstraksi PDF scan lokal (RapidOCR + PyMuPDF) tersimpan di SQLite.
- **Multi-User & Isolasi Data**: Autentikasi PBKDF2-SHA256, sesi cookie HttpOnly, kop surat & arsip terpisah per akun.
- **Multi-Provider AI Router**: Fallback otomatis (Groq -> OpenRouter -> DeepSeek -> Gemini).
- **Editor Cepat di Browser**: Sunting hasil RPP, soal, atau slide lalu render ulang tanpa memanggil AI lagi.

## Tech Stack
- **Backend:** Python, FastAPI, SQLite, Pydantic
- **Dokumen & OCR:** PyMuPDF, RapidOCR, docxtpl, python-docx, openpyxl, python-pptx
- **Frontend:** Bootstrap 5.3, Bootstrap Icons, Vanilla JS, PWA
- **Deployment:** Docker & Docker Compose

## Menjalankan Secara Lokal

### Mode uji lokal (tanpa API key)
Mode ini menyiapkan semua fitur untuk dicoba di komputer sendiri. Hasil generate AI berupa contoh yang disusun dari teks modul, jadi tidak perlu API key dan tidak ada panggilan ke luar.
1. Install dependensi: `pip install -r requirements.txt`
2. Jalankan: `python lokal.py` (opsional `--port 8010`)
3. Buka http://127.0.0.1:8000. Pendaftaran terbuka, data tersimpan di folder `.lokal/`.
4. Opsional, cek otomatis semua alur (daftar, unggah modul, generate RPP/Soal/PPT/Paket, unduh, semester) di terminal lain: `pip install httpx` lalu `python cek_lokal.py`. Bisa juga memakai modul sendiri: `python cek_lokal.py modul.docx`, atau server di port lain: `python cek_lokal.py --base http://127.0.0.1:8010`.

### Mode AI sungguhan
1. Clone repositori: git clone https://github.com/Firdho-03/guru-ai-workspace.git
2. Masuk folder & aktifkan venv, lalu jalankan: pip install -r requirements.txt
3. Salin .env.example menjadi .env dan isi minimal satu API key.
4. Jalankan server: uvicorn server:app --reload
5. Buka http://127.0.0.1:8000 di browser.

## Deploy
Repo ini berisi `Dockerfile` dan `render.yaml`.
- Tanpa kartu: deploy ke Railway. Lihat [docs/DEPLOY_RAILWAY.md](docs/DEPLOY_RAILWAY.md).
- Dengan Render: lihat [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md).
