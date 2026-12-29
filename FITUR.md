# Daftar Fitur — Guru AI Workspace

Dokumen ini mencatat semua fitur yang sudah ada di proyek dan fitur yang mungkin dibutuhkan.
Stack utama: **Python** (FastAPI, SQLite, Pydantic, PyMuPDF, RapidOCR, docxtpl, python-docx, openpyxl, python-pptx, google-genai, openai). Frontend: HTML + Bootstrap 5.3 + Vanilla JS (PWA). Versi aplikasi: README `v1.0.0`, FastAPI `0.6.0`.

---

## 1. Fitur yang Sudah Ada

### 1.1 Autentikasi & Akun
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Registrasi akun | Nama, email, password (min. 6 karakter). Akun pertama otomatis mengklaim data lama (`user_id = 0`). | `server.py`, `auth.py`, `database.py` |
| Login | Email + password, verifikasi PBKDF2-SHA256 (260.000 iterasi, salt acak, constant-time). | `server.py`, `auth.py` |
| Sesi cookie | Token acak 32 byte, cookie HttpOnly + SameSite=Lax, masa berlaku 14 hari. | `server.py`, `database.py` |
| Logout | Hapus sesi dari DB dan hapus cookie. Tersedia juga "keluar dari semua perangkat". | `server.py`, `database.py`, `static/app.js` |
| Cek status login | `/api/auth/me` untuk memulihkan sesi di frontend. | `server.py`, `static/app.js` |
| Isolasi data per akun | Modul, dokumen, logo, dan output dipisah per `user_id` (`output/user_<id>`, `config/logos/user_<id>`). | `server.py`, `database.py` |

### 1.2 Pustaka Modul & Ekstraksi Teks
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Unggah modul referensi | Format PDF, DOCX, TXT. Batas 25 MB. | `server.py`, `pdf_extractor.py` |
| Rentang halaman PDF | Pilih halaman awal–akhir saat ekstraksi. | `server.py`, `pdf_extractor.py` |
| Ekstraksi PDF teks | Ambil teks per halaman dengan PyMuPDF. | `pdf_extractor.py` |
| OCR PDF scan | RapidOCR lokal (ONNX) untuk halaman dengan teks < 30 karakter. Lazy-load engine. | `pdf_extractor.py` |
| Ekstraksi DOCX | Ambil paragraf dan isi tabel. | `pdf_extractor.py` |
| Ekstraksi TXT | UTF-8 dengan fallback latin-1. | `pdf_extractor.py` |
| Cache OCR / pustaka modul | Simpan hasil ekstraksi di SQLite, kunci `(user_id, file_hash, page_range)` agar unggahan sama tidak diproses ulang. | `database.py`, `server.py` |
| Daftar & hapus modul | Lihat pustaka modul dan hapus modul dari cache. | `server.py`, `database.py` |

### 1.3 Generator Modul Ajar / RPP (.docx)
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Generate RPP dari modul | Susun RPP Kurikulum Merdeka terstruktur dari teks modul. | `ai_generator.py`, `server.py` |
| Template RPP bawaan | Template `.docx` dibuat otomatis jika belum ada. | `buat_template.py`, `templates/template_rpp.docx` |
| Kop surat & logo | Kop sekolah + logo kiri/kanan dari profil guru. | `exporter.py`, `exporter.py:_load_logo` |
| Identitas dikunci dari input pengguna | Nama penyusun, sekolah, tahun pelajaran, fase/kelas, alokasi waktu, model, mapel, topik, penandatangan tidak ditimpa tebakan AI. | `server.py:_enforce_user_identity` |
| Isi RPP lengkap | Identitas, kompetensi awal, profil Pelajar Pancasila, sarana, CP, tujuan, pemahaman bermakna, pertanyaan pemantik, kegiatan pendahuluan–inti (sintaks model)–penutup, asesmen diagnostik/formatif/sumatif, rubrik KKTP, pengayaan, remedial, refleksi guru/siswa, ringkasan materi, LKPD, glosarium, tanda tangan. | `schemas.py`, `ai_generator.py`, `buat_template.py` |
| Deteksi otomatis mapel & topik | Jika mapel/topik dikosongkan, AI mendeteksinya dari isi modul. | `ai_generator.py` |
| Normalisasi output AI | Perbaiki variasi output LLM (angka durasi, list, pembungkus JSON) sebelum validasi Pydantic. | `ai_generator.py:_normalize_rpp_payload` |
| Nama file output kustom | Nama dokumen bisa ditentukan pengguna; nama dibersihkan dan anti-overwrite. | `exporter.py` |
| Simpan JSON + DOCX + PDF | Hasil disimpan sebagai `.json`, `.docx`, dan `.pdf` unik. | `server.py`, `exporter.py` |

### 1.4 Generator Bank Soal & Kisi-Kisi (.docx + .xlsx)
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Generate bank soal | Pilihan ganda (4 atau 5 opsi, maks 30) + uraian (maks 15), jumlah diatur pengguna. | `soal_generator.py`, `server.py` |
| Jenis asesmen | Formatif / Sumatif Lingkup Materi / PTS (pilihan di form). | `server.py`, `static/index.html` |
| Referensi soal lama | Catatan guru sebagai acuan gaya/variasi soal. | `soal_generator.py` |
| Tingkat kesulitan | Profil proporsional (Mudah/Sedang/HOTS). | `soal_generator.py` |
| Naskah soal DOCX | Petunjuk umum, soal, opsi, tanda tangan, kop surat. | `soal_exporter.py` |
| Kisi-kisi & kunci XLSX | Sheet Kisi-Kisi, Pilihan Ganda, Uraian (termasuk kunci, pembahasan, pedoman penskoran). | `soal_exporter.py` |
| Normalisasi kunci & opsi | Bersihkan awalan opsi (`A.`), validasi huruf kunci, penomoran ulang. | `soal_generator.py` |

### 1.5 Generator Presentasi (.pptx + .pdf)
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Generate dek presentasi | Slide 16:9 dari teks modul, jumlah slide 5–16. | `ppt_generator.py`, `server.py` |
| Tipe slide pedagogis | `tujuan`, `pemantik`, `materi`, `contoh`, `aktivitas`, `ringkasan`. | `ppt_generator.py`, `ppt_schemas.py` |
| 3 tema warna | `navy`, `emerald`, `dark`. | `ppt_exporter.py` |
| Slide cover otomatis | Cover dengan mapel, fase, judul, penyusun, sekolah, logo. | `ppt_exporter.py` |
| Kotak sorotan | Definisi kunci / contoh / pertanyaan pemantik di kartu kanan. | `ppt_exporter.py` |
| Speaker notes | `catatan_guru` ditulis ke notes PPTX. | `ppt_exporter.py` |
| Ekspor PDF | Render PDF dari data dek (PyMuPDF), bukan konversi LibreOffice. | `ppt_exporter.py` |

### 1.6 Paket Ajar 1-Klik (.zip)
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Generate paket lengkap | RPP (.docx/.pdf) + Bank Soal (.docx/.xlsx) + PPT (.pptx/.pdf) berurutan dari satu modul. | `server.py:generate_paket_endpoint` |
| Deteksi mapel & topik terkunci | Hasil RPP dipakai sebagai mapel/topik untuk soal dan PPT. | `server.py` |
| Arsip ZIP + manifest | Semua file dikemas jadi `.zip` + file manifest `.json`. | `server.py` |
| Tautan unduh terpisah | ZIP, RPP, soal DOCX/XLSX, slide PPTX/PDF. | `server.py`, `static/app.js` |

### 1.7 Multi-Provider AI Router
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Urutan fallback | Groq → OpenRouter → DeepSeek → Gemini, berdasarkan API key yang terisi di `.env`. | `ai_generator.py:_get_active_routes` |
| Mode uji lokal | `DEMO_MODE=true` (lewat `python lokal.py`): hasil RPP, Bank Soal, dan PPT disusun dari teks modul tanpa API key dan tanpa panggilan ke luar. Cocok untuk mencoba semua fitur di komputer sendiri. | `demo_ai.py`, `lokal.py`, `.env.lokal` |
| Beberapa model per provider | Daftar model dipisah koma lewat `GROQ_MODELS`, `OPENROUTER_MODELS`, `GEMINI_MODELS`. | `ai_generator.py` |
| JSON mode & Gemini schema | `response_format: json_object` atau `response_schema` native Gemini. | `ai_generator.py` |
| Validasi + retry otomatis | Model yang gagal validasi/error dilewati, lanjut ke model berikutnya, log error dikumpulkan. | `ai_generator.py`, `soal_generator.py`, `ppt_generator.py` |
| Ringkasan status provider | Dashboard menampilkan provider terkonfigurasi, model, dan preview key tersamar. | `server.py:_get_provider_summary` |
| Uji koneksi provider | Ping endpoint `/models` tiap provider dan tampilkan latensi. | `server.py:_ping_one_provider` |

### 1.8 Profil Guru & Kop Surat
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Simpan profil per akun | Instansi, sekolah, alamat, kontak, penyusun, NIP, kepala sekolah, kota, tahun pelajaran. | `server.py`, `database.py` |
| Unggah/hapus logo | Logo kiri/kanan PNG/JPG maks 3 MB; isi file divalidasi (magic bytes); hapus logo bisa lewat UI. | `server.py`, `static/index.html`, `static/app.js` |
| Indikator kelengkapan profil | Banner peringatan di tiap tab dan status logo. | `static/app.js` |

### 1.9 Editor & Riwayat Dokumen
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Riwayat dokumen | Daftar semua dokumen (RPP, soal, PPT, paket), filter per jenis, pencarian teks. | `server.py`, `static/app.js` |
| Unduh hasil | Unduh `.docx`, `.xlsx`, `.pptx`, `.pdf`, `.zip` sesuai jenis dokumen. | `server.py` |
| Editor RPP | Sunting mapel, topik, CP, tujuan, pemahaman bermakna, ringkasan, LKPD lalu render ulang `.docx` + `.pdf`; tersedia "generate ulang bagian tertentu" via AI. | `static/app.js`, `server.py` |
| Editor Bank Soal | Sunting pertanyaan, opsi, kunci, pembahasan, uraian lalu render ulang `.docx` + `.xlsx`. | `static/app.js`, `server.py` |
| Editor PPT | Sunting judul, subjudul, tema, judul slide, poin, sorotan, speaker notes lalu render ulang `.pptx` + `.pdf`. | `static/app.js`, `server.py` |
| Hapus dokumen | Hapus data DB + semua file keluaran terkait. | `server.py`, `database.py` |
| Render ulang tanpa AI | Edit memakai data JSON tersimpan, tidak memanggil AI lagi. | `server.py` |

### 1.10 Dashboard & UI
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Landing page | Halaman publik dengan fitur, alur kerja, modal masuk/daftar. | `static/index.html`, `static/styles.css` |
| Dashboard | Statistik modul, karakter cache, jumlah dokumen, jumlah paket, provider aktif, dokumen terbaru. | `server.py`, `static/app.js` |
| Navigasi 8 tab | Dashboard, Paket, RPP, Bank Soal, PPT, Pustaka Modul, Riwayat & Editor, Profil. | `static/index.html`, `static/app.js` |
| Tema gelap/terang | Toggle tema Bootstrap 5.3, disimpan di `localStorage`. | `static/app.js` |
| Toast notifikasi | Pesan sukses/gagal di pojok. | `static/app.js` |
| PWA | Manifest, service worker (network-first + cache shell), tombol install. | `static/manifest.json`, `static/sw.js` |
| Responsif | Layout mobile dengan sidebar offcanvas. | `static/index.html`, `static/styles.css` |

### 1.11 Mode Desktop / CLI
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| GUI Tkinter | Jendela GUI untuk generate RPP dari modul. | `main.py` |
| Mode CLI | Jalankan `python main.py --cli` untuk alur terminal interaktif. | `main.py` |
| Pemilih file interaktif | Scan folder proyek + `input/`, atau buka File Explorer Windows. | `main.py` |
| Profil lokal | Simpan profil di `config/profil_guru.json` (dipakai sebagai data awal akun pertama). | `profil_manager.py` |
| Generator template | `buat_template.py` membuat template RPP `.docx` bawaan. | `buat_template.py` |
| Cek model provider | `cek_model.py` menampilkan model aktif Groq/OpenRouter/Gemini. | `cek_model.py` |

### 1.12 Deployment & Infrastruktur
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Docker | Image `python:3.11-slim`, dependensi sistem untuk OCR, uvicorn. | `Dockerfile` |
| Docker Compose | Volume `data`, `output`, `config`; port 8000. | `docker-compose.yml` |
| Konfigurasi `.env` | API key provider dan `COOKIE_SECURE`. | `.env.example` |
| SQLite | Database `data/guru_ai.db` dengan migrasi kolom otomatis. | `database.py` |

### 1.13 Satu Semester (Kalender → Perencanaan → Absensi → Nilai → Rapor)
| Fitur | Keterangan | Lokasi kode |
|---|---|---|
| Kalender pendidikan | Simpan tahun pelajaran, semester, tanggal mulai/selesai, hari libur. Hitung minggu efektif & hari efektif (Senin–Sabtu dikurangi libur). | `semester.py`, `database.py`, `routers/semester.py` |
| ATP (Alur Tujuan Pembelajaran) | Susun elemen, CP, tujuan pembelajaran, materi, alokasi JP, asesmen dari CP dan topik modul. Ekspor DOCX + XLSX. | `semester.py:build_planning`, `semester_exporter.py` |
| Prota (Program Tahunan) | Sebaran materi per semester beserta alokasi JP. Ekspor DOCX + XLSX. | `semester.py`, `semester_exporter.py` |
| Promes (Program Semester) | Jadwal mingguan memakai minggu efektif kalender, termasuk minggu STS dan SAS. Ekspor DOCX + XLSX. | `semester.py`, `semester_exporter.py` |
| Data siswa | Tambah satu per satu, impor tempel teks, atau impor file `.xlsx`/`.csv`/`.txt` (`NIS,Nama,Kelas,JK`), plus unduh template XLSX. Duplikat NIS dilewati; hapus siswa ikut menghapus absensi & nilai. | `database.py`, `routers/semester.py` |
| Absensi siswa | Simpan status Hadir/Sakit/Izin/Alfa per tanggal (upsert), rekap kehadiran per siswa. | `database.py`, `routers/semester.py` |
| Nilai & analisis | Simpan nilai per mapel + jenis (Formatif/Sumatif/PTS/PAS), hitung rata-rata, predikat A–D, ketuntasan terhadap KKTP, statistik kelas dan mapel. | `database.py`, `semester.py:analyze_grades`, `routers/semester.py` |
| Rapor siswa | Gabung semua mapel (multi-mapel) + absensi + catatan wali kelas, dengan isian wali kelas per rapor. ZIP berisi DOCX + PDF rapor per siswa, plus XLSX rekap. | `semester.py:build_rapor`, `semester_exporter.py:export_rapor_docx`, `semester_exporter.py:export_rapor_pdf`, `semester_generation.py:run_rapor_result` |
| Paket Satu Semester 1-Klik | Satu proses: ATP, Prota, Promes + RPP, Bank Soal, PPT, dikemas dalam satu ZIP. Ada versi sinkron (`/api/semester/paket`) dan antrian job (`/api/jobs/semester-paket`). Rollback otomatis bila AI gagal. | `semester_generation.py:run_semester_paket_result`, `routers/semester.py`, `routers/jobs.py` |

---

## 2. Fitur yang Mungkin Dibutuhkan

Urutan prioritas: **P0** = penting untuk produksi, **P1** = segera setelah P0, **P2** = pengembangan lanjutan.

### 2.1 Keamanan & Operasional (dari hasil audit)
| Prioritas | Fitur | Alasan |
|---|---|---|
| P0 | Rate limit login/register/generate/upload | Cegah brute force dan pemborosan kuota API AI. |
| P0 | Batasi pendaftaran (kode undangan / allowlist email) | Saat ini siapa pun bisa daftar dan memakai key AI Anda. |
| P0 | Security header middleware (CSP, X-Frame-Options, nosniff, Referrer-Policy, HSTS) | Lindungi PWA dan sesi pengguna. |
| P0 | SRI pada Bootstrap & Bootstrap Icons CDN, atau host aset sendiri | Risiko supply chain dari CDN. |
| P1 | Pembersihan sesi kedaluwarsa + "logout semua perangkat" | Kontrol keamanan akun. |
| P1 | Hapus logo lewat UI (pakai `hapus_logo_kiri/kanan`) | Fitur server sudah ada, UI belum. |
| P1 | Validasi isi file logo (magic bytes) | Ekstensi saja tidak cukup. |
| P1 | `COOKIE_SECURE` konsisten (default aman, compose ikut `.env`) | Cegah konflik konfigurasi. |
| P1 | Tutup `/docs` & `/openapi.json` di produksi | Kurangi informasi yang bocor. |
| P2 ✅ | Audit log aktivitas akun | Jejak untuk multi-user. Tabel `audit_logs`, endpoint `GET /api/audit-logs`, panel "Aktivitas Akun Terbaru" di tab Profil. |
| P2 ✅ | Reset password / verifikasi email | Reset password lewat token sekali pakai (berlaku 1 jam). Email dikirim via Resend bila `RESEND_API_KEY` diisi; jika kosong, tautan ditulis ke log server. Verifikasi email belum ada. |

### 2.2 Keandalan & Performa
| Prioritas | Fitur | Alasan |
|---|---|---|
| P0 | Paket 1-klik atomik atau background job + status progres | Saat ini gagal di tengah meninggalkan dokumen orphan dan rawan timeout. |
| P0 | SQLite `WAL`, `busy_timeout`, `PRAGMA foreign_keys=ON`, index `documents(user_id)` | Hindari "database is locked" dan scan penuh. |
| P0 | Batas panjang teks modul sebelum dikirim ke AI (chunk/ringkas) | Cegah biaya token besar dan gagal konteks. |
| P1 ✅ | Job antrian in-process (`jobs.py`) untuk generate RPP/soal/PPT/paket & OCR; endpoint `/api/jobs/*` + polling di UI | Request panjang tidak memblokir server. |
| P1 | Batas ukuran body JSON & streaming upload | Cegah memori penuh. |
| P1 | Kuota/retensi dokumen per akun + pembersih file lama | Cegah disk penuh. |
| P1 | Lock thread-safe untuk inisialisasi OCR | Cegah duplikasi engine RapidOCR. |
| P2 ✅ | Cache hasil AI per hash modul | Hemat biaya bila generate berulang. Tabel `ai_cache`, kunci = hash modul + parameter; atur via `AI_CACHE_ENABLED` & `AI_CACHE_MAX_ENTRIES`. |
| P2 ✅ | Rate limit/biaya per pengguna | Kuota generate harian per akun (`MAX_GENERATE_PER_DAY`, default 100), endpoint `GET /api/usage`, ringkasan pemakaian di tab Profil. |

### 2.3 Kualitas & Keterpeliharaan Kode
| Prioritas | Fitur | Alasan |
|---|---|---|
| P0 | Pin versi di `requirements.txt` | Build deterministik. |
| P0 | Samakan versi aplikasi (README, FastAPI, sw.js) | Cegah kebingungan rilis. |
| P0 | Test otomatis (pytest) untuk auth, database, normalisasi AI, exporter | Belum ada test sama sekali. |
| P1 ✅ | Pecah `server.py` menjadi router/modul: `routers/auth.py`, `profile.py`, `modules.py`, `generate.py`, `jobs.py`, `editors.py`, `documents.py`, `system.py`; helper di `deps.py`, runner di `generation.py`, skema di `api_schemas.py` | File monolitik sulit dirawat. |
| P1 | Perbaiki bug kecil: `_to_list_str` memotong angka awal, fallback kunci "A", formula injection di XLSX, `pdf_path` tidak tersimpan setelah render ulang | Kualitas data dokumen. |
| P1 ✅ | Konfigurasi terpusat (pengaturan path, batas ukuran, versi) di `config.py` | Konsistensi. |
| P2 ✅ | Linter/formatter (ruff/black) + CI (GitHub Actions) | Standar kode. `pyproject.toml` (ruff), `.github/workflows/ci.yml` (ruff + pytest). |
| P2 ✅ | Pisahkan aplikasi desktop dari image Docker (atau hapus `main.py` dari image) | Image lebih bersih. `.dockerignore` mengecualikan `main.py`, `cek_model.py`, `tests/`, dll. |
| P2 ✅ | Dokumentasi API dan panduan pengguna | Memudahkan kontribusi. `docs/API.md`, `docs/PANDUAN_PENGGUNA.md`. |

### 2.4 Fitur Produk (Pengembangan Lanjutan)
| Prioritas | Fitur | Alasan |
|---|---|---|
| P1 ✅ | Ekspor RPP ke PDF (siap cetak, termasuk kop & logo) | Guru sering butuh PDF siap cetak. |
| P1 ✅ | Pilihan gaya kop RPP: formal / ringkas (berlaku di DOCX & PDF) | Variasi kebutuhan sekolah. |
| P1 ✅ | Template modul ajar per fase (SD/SMP/SMA/SMK) di prompt RPP, soal, dan PPT | Isi dan istilah menyesuaikan jenjang. |
| P1 ✅ | Mode "sunting lalu generate ulang bagian tertentu" (regenerate per bagian RPP) | Hemat waktu & token. |
| P2 ✅ | Bank soal: impor dari foto/DOCX soal lama | Endpoint `POST /api/soal/import` (teks, DOCX, TXT, PDF termasuk scan OCR via RapidOCR) + parser di `soal_import.py`; tombol impor di editor Bank Soal. Gambar JPG/PNG langsung belum didukung. |
| P2 ✅ | Impor modul dari tautan/URL (dengan izin) | Endpoint `POST /api/modules/import-url`, blokir alamat internal/private (SSRF guard), dukung PDF/DOCX/TXT/halaman web; form di tab Pustaka Modul. |
| P2 ✅ | Kolaborasi: berbagi dokumen antar guru | Tautan publik acak dengan masa berlaku (`SHARE_EXPIRE_DAYS`, default 7 hari), halaman `/share/{token}`, unduh per jenis file, bisa dicabut. |
| P2 ⏳ | Ekspor ke Google Docs/Drive (via app/integrasi) | Belum dikerjakan: butuh kredensial OAuth Google (client ID/secret dan izin pengguna), belum tersedia. |
| P2 ✅ | Tracking pemakaian & riwayat versi dokumen | Tabel `usage_events`; versi dokumen otomatis tersimpan sebelum sunting (maks 20 per dokumen), endpoint daftar & pulihkan versi, panel riwayat versi di tab Riwayat & Editor. |
| P2 ✅ | Mode luring penuh (PWA cache data terakhir) | Service worker menyimpan salinan respons GET `/api/*` dan aset shell (network-first, fallback cache); notifikasi luring/luring selesai. Aksi tulis/generate tetap butuh jaringan. |
| P2 ⏳ | Dukungan bahasa Inggris / multibahasa | Belum dikerjakan: perlu ekstraksi seluruh teks UI ke berkas terjemahan. |

---

## 3. Catatan Teknis Singkat
- Backend: `server.py` (entry FastAPI + middleware), `routers/` (endpoint per fitur), `deps.py` (helper bersama), `generation.py` (runner generate & rollback paket), `jobs.py` (antrian job in-process), `api_schemas.py` (skema request), `config.py` (konfigurasi terpusat), `database.py` (SQLite), `auth.py`.
- Generator AI: `ai_generator.py` (RPP), `soal_generator.py`, `ppt_generator.py`, router di `ai_generator._get_active_routes`.
- Skema Pydantic: `schemas.py`, `soal_schemas.py`, `ppt_schemas.py`.
- Exporter: `exporter.py` (RPP DOCX/PDF), `soal_exporter.py` (DOCX/XLSX), `ppt_exporter.py` (PPTX/PDF).
- Frontend PWA: `static/index.html`, `static/app.js`, `static/styles.css`, `static/sw.js`, `static/manifest.json`.

---

## 4. Analisis Kompetitor — AutoAjar (postingan Instagram)

AutoAjar menjual alur **satu semester** yang tersambung: *kalender, CP, ATP, Prota, Promes, modul, absensi, analisis nilai, sampai rapor*. Pesan utamanya: "Satu semester, 3 kali repot" (awal: ATP, tengah: modul, akhir: rapor).

### 4.1 Bagan Alur AutoAjar vs Guru AI Workspace
```
ALUR SATU SEMESTER (AutoAjar)

  [Kalender] → [CP] → [ATP] → [Prota] → [Promes] → [Modul Ajar] → [Absensi] → [Analisis Nilai] → [Rapor]
      ✅        ✅       ✅       ✅        ✅         ✅            ✅            ✅              ✅

  ✅ = sudah ada (semua tahap sudah tersedia di tab Semester)

PAKET SATU SEMESTER 1-KLIK: ATP + Prota + Promes + RPP + Bank Soal + PPT → satu ZIP ✅

FITUR KITA DI LUAR ALUR ITU (sudah ada)

  Modul/RPP ─┬─→ Bank Soal + Kisi-kisi (DOCX/XLSX)
             ├─→ Presentasi (PPTX/PDF)
             ├─→ Paket Ajar 1-Klik (.zip)
             ├─→ Impor modul (PDF/DOCX/TXT/OCR/URL)
             ├─→ Impor soal lama
             ├─→ Editor + riwayat versi + ekspor PDF
             ├─→ Berbagi tautan publik
             └─→ Profil guru + kop surat, cache AI, kuota, audit log, PWA luring
```

### 4.2 Status Alur Semester (sudah dikerjakan)
| Alur semester | Status | Catatan |
|---|---|---|
| Kalender pendidikan | ✅ | Simpan tanggal semester dan hari libur; hitung minggu & hari efektif. |
| CP (Capaian Pembelajaran) | ✅ | Isian CP dipakai ulang untuk ATP; CP juga tetap ada di RPP. |
| ATP (Alur Tujuan Pembelajaran) | ✅ | DOCX + XLSX dari CP dan topik modul. |
| Prota (Program Tahunan) | ✅ | Sebaran materi + alokasi JP, DOCX + XLSX. |
| Promes (Program Semester) | ✅ | Mingguan sesuai kalender, ada STS & SAS, DOCX + XLSX. |
| Modul Ajar / RPP | ✅ | Sudah ada, plus edit dan generate ulang per bagian. |
| Absensi siswa | ✅ | Data siswa + absensi harian + rekap kehadiran. |
| Analisis nilai | ✅ | Rata-rata, predikat, ketuntasan (KKTP), statistik mapel. |
| Rapor | ✅ | ZIP DOCX + PDF per siswa + XLSX rekap; mendukung semua mapel dan wali kelas. |

### 4.3 Rencana Tindak Lanjut (semua selesai)
| Prioritas | Fitur | Status |
|---|---|---|
| P2 | **Paket Perencanaan Semester**: ATP + Prota + Promes (.docx/.xlsx) | ✅ |
| P2 | **Kalender pendidikan**: minggu efektif dan hari libur per semester | ✅ |
| P3 | **Data siswa + absensi** (impor CSV teks, rekap per siswa) | ✅ |
| P3 | **Analisis nilai** (KKTP, predikat, statistik) | ✅ |
| P3 | **Rapor** (nilai + absensi + catatan, DOCX per siswa + XLSX) | ✅ |
| P3 | **Paket "Satu Semester" 1-klik** (ATP → Prota → Promes → RPP → Soal → PPT) | ✅ |

Sisa usulan lanjutan: ekspor Google Docs/Drive (butuh OAuth) dan multibahasa penuh. Impor siswa dari file Excel/CSV, ekspor rapor PDF, serta rapor multi-mapel dengan wali kelas sudah tersedia.

