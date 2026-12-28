# Dokumentasi API — Guru AI Workspace

Semua endpoint mengembalikan JSON. Autentikasi memakai cookie sesi `guru_ai_session` (HttpOnly).
Endpoint yang butuh login akan mengembalikan `401` bila sesi tidak ada atau kedaluwarsa.
Dokumentasi interaktif (`/docs`, `/redoc`, `/openapi.json`) hanya aktif bila `ENABLE_API_DOCS=true`.

## Autentikasi

| Metode | Path | Keterangan |
|---|---|---|
| POST | `/api/auth/register` | Daftar akun: `full_name`, `email`, `password`, `invite_code`. |
| POST | `/api/auth/login` | Masuk: `email`, `password`. |
| POST | `/api/auth/logout` | Hapus sesi perangkat ini. |
| POST | `/api/auth/logout-all` | Hapus semua sesi akun. |
| GET | `/api/auth/me` | Data akun yang sedang masuk. |

## Profil & Kop Surat

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/profile` | Ambil profil guru dan kop surat. |
| POST | `/api/profile` | Simpan profil (form-data). Logo kiri/kanan PNG/JPG maks 3 MB; `hapus_logo_kiri`/`hapus_logo_kanan` untuk menghapus. |

## Pustaka Modul

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/modules` | Daftar modul tersimpan. |
| POST | `/api/modules/upload` | Unggah modul PDF/DOCX/TXT (maks 25 MB). Form: `file`, `start_page`, `end_page`, `async_mode`. `async_mode=true` mengembalikan `202` + job OCR. |
| DELETE | `/api/modules/{module_id}` | Hapus modul. |

## Generate Dokumen (antrian job)

`POST` mengembalikan `202` dengan `job_id`. Polling `GET /api/jobs/{job_id}` sampai `status` bernilai `done` atau `error`.

| Metode | Path | Keterangan |
|---|---|---|
| POST | `/api/jobs/rpp` | Antrikan generate RPP. Body: `module_id`, `mata_pelajaran`, `topik_materi`, `fase_kelas`, `alokasi_waktu`, `model_pembelajaran`, `target_peserta_didik`, `kota_tanggal`, `nama_dokumen`. |
| POST | `/api/jobs/soal` | Antrikan generate Bank Soal. Body: `module_id`, `jumlah_pg` (maks 30), `jumlah_opsi` (4/5), `jumlah_uraian` (maks 15), `jenis_asesmen`, `tingkat_kesulitan`, `referensi_soal_lama`, dan identitas. |
| POST | `/api/jobs/ppt` | Antrikan generate PPT. Body: `module_id`, `jumlah_slide` (5–16), `tema_warna` (`navy`/`emerald`/`dark`), `gaya_penyampaian`, dan identitas. |
| POST | `/api/jobs/paket` | Antrikan Paket Ajar 1-Klik (RPP + Soal + PPT + ZIP). Body: `module_id`, `jumlah_pg`, `jumlah_opsi`, `jumlah_uraian`, `jumlah_slide`, `tema_warna`, `nama_paket`, dan identitas. |
| GET | `/api/jobs/{job_id}` | Status job: `queued`, `running`, `done`, `error`, beserta `result` atau `error`. |

Endpoint sinkron lama tetap ada untuk kompatibilitas: `/api/rpp/generate`, `/api/soal/generate`, `/api/ppt/generate`, `/api/paket/generate`.

Hasil AI di-cache per modul + parameter. Bila modul dan parameter sama, AI tidak dipanggil ulang.
Atur lewat `AI_CACHE_ENABLED` (default `true`) dan `AI_CACHE_MAX_ENTRIES` (default `500`).

## Dokumen & Editor

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/documents` | Daftar dokumen milik akun. |
| GET | `/api/documents/{doc_id}` | Detail dokumen termasuk data JSON. |
| GET | `/api/documents/{doc_id}/download` | Unduh DOCX. |
| GET | `/api/documents/{doc_id}/download-xlsx` | Unduh XLSX (Bank Soal). |
| GET | `/api/documents/{doc_id}/download-pptx` | Unduh PPTX. |
| GET | `/api/documents/{doc_id}/download-pdf` | Unduh PDF (RPP/PPT). |
| GET | `/api/documents/{doc_id}/download-zip` | Unduh ZIP (Paket Ajar). |
| PUT | `/api/documents/{doc_id}` | Sunting RPP lalu render ulang DOCX + PDF. |
| POST | `/api/documents/{doc_id}/regenerate-section` | Susun ulang satu bagian RPP via AI. Body: `{"bagian": "ringkasan_materi"}`. |
| PUT | `/api/soal/{doc_id}` | Sunting Bank Soal lalu render ulang DOCX + XLSX. |
| PUT | `/api/ppt/{doc_id}` | Sunting PPT lalu render ulang PPTX + PDF. |
| DELETE | `/api/documents/{doc_id}` | Hapus dokumen dan semua filenya. |

## Sistem & Aktivitas

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/dashboard/summary` | Statistik akun, dokumen terbaru, status provider. |
| POST | `/api/system/providers/ping` | Uji koneksi ke provider AI. |
| GET | `/api/audit-logs?limit=50` | Log aktivitas akun (maks 200). |

## Konfigurasi Penting (.env)

| Variabel | Default | Keterangan |
|---|---|---|
| `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`, `GEMINI_API_KEY` | kosong | Kunci provider AI. Urutan fallback: Groq → OpenRouter → DeepSeek → Gemini. |
| `COOKIE_SECURE` | `true` | Cookie hanya lewat HTTPS. Set `false` untuk uji lokal HTTP. |
| `ENABLE_API_DOCS` | `false` | Buka `/docs`, `/redoc`, `/openapi.json`. |
| `REGISTRATION_MODE` | `invite` | `invite`, `open`, atau `closed`. |
| `REGISTRATION_INVITE_CODE` | kosong | Kode undangan pendaftaran. |
| `MAX_DOCUMENTS_PER_USER` | `100` | Batas dokumen per akun; `0` = tanpa batas. |
| `MAX_MODULE_TEXT_CHARS` | `60000` | Batas teks modul yang dikirim ke AI. |
| `RATE_LIMIT_ENABLED` | `true` | Batas laju permintaan per IP. |
| `AI_CACHE_ENABLED` | `true` | Cache hasil AI per modul + parameter. |
| `AI_CACHE_MAX_ENTRIES` | `500` | Jumlah maksimal entri cache AI. |

## Pemakaian & Kuota

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/usage` | Pemakaian generate hari ini dan total per jenis + `daily_limit`. Generate ditolak `429` bila batas harian habis (`MAX_GENERATE_PER_DAY`, default 100; 0 = tanpa batas). |

## Riwayat Versi Dokumen

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/documents/{doc_id}/versions` | Daftar versi tersimpan (maks `MAX_VERSIONS_PER_DOCUMENT`, default 20). |
| POST | `/api/documents/{doc_id}/versions/{version_id}/restore` | Pulihkan isi dokumen ke versi lama lalu render ulang file. |

Versi otomatis dibuat sebelum dokumen disunting, digenerate ulang per bagian, atau dipulihkan.

## Berbagi Dokumen (Tautan Publik)

| Metode | Path | Keterangan |
|---|---|---|
| POST | `/api/documents/{doc_id}/share` | Buat tautan publik acak (berlaku `SHARE_EXPIRE_DAYS`, default 7 hari). |
| DELETE | `/api/documents/{doc_id}/share` | Cabut semua tautan berbagi dokumen. |
| GET | `/share/{token}` | Halaman web publik berisi tautan unduh. |
| GET | `/api/share/{token}` | Info dokumen yang dibagikan (JSON). |
| GET | `/api/share/{token}/download/{kind}` | Unduh file: `docx`, `xlsx`, `pptx`, `pdf`, atau `zip`. |

## Impor Modul dari URL

`POST /api/modules/import-url` — body JSON `{"url": "...", "start_page": 1, "end_page": ""}`.
Hanya `http`/`https` publik; alamat internal/private diblokir. Format didukung: PDF, DOCX, TXT, atau halaman web (teks HTML diambil). Maksimal 25 MB.

## Impor Bank Soal Lama

`POST /api/soal/import` — form-data `file` (DOCX/TXT/PDF) atau `text` (teks soal), maksimal 25 MB.
Format teks: `1. pertanyaan`, `A. opsi` … `E. opsi`, `Kunci: B` atau `Jawaban: B`, opsional `Pembahasan: ...`.
Mengembalikan `{"count": n, "items": [...]}`.

## Reset Password

| Metode | Path | Keterangan |
|---|---|---|
| POST | `/api/auth/forgot-password` | Body `{"email": "..."}`. Selalu menjawab umum. Bila `RESEND_API_KEY` diisi, email dikirim via Resend; jika kosong, tautan ditulis ke log server. `RESET_LINK_DEBUG=true` (khusus pengembangan) menyertakan `reset_token` di respons. |
| POST | `/api/auth/reset-password` | Body `{"token": "...", "new_password": "..."}`. Token sekali pakai, berlaku `RESET_PASSWORD_HOURS` jam. Semua sesi lama dihapus. |

## Satu Semester (Kalender, ATP/Prota/Promes, Siswa, Absensi, Nilai, Rapor)

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/semester/calendar?semester=1&tahun_pelajaran=` | Ambil kalender pendidikan + daftar minggu (hari efektif, libur). |
| POST | `/api/semester/calendar` | Body `{"tahun_pelajaran", "semester", "start_date", "end_date", "holidays": [{"tanggal", "keterangan"}]}`. Tanggal format `YYYY-MM-DD`. |
| POST | `/api/semester/planning` | Body `SemesterPlanningRequest`: `module_id` (opsional), `mata_pelajaran`, `fase_kelas`, `cp`, `topik` (satu per baris), `semester`, `tahun_pelajaran`, `jp_per_topik`, `max_topik`, `nama_dokumen`. Membuat 3 dokumen: `atp`, `prota`, `promes` (DOCX + XLSX). Deterministik, tanpa AI. |
| GET/POST | `/api/students`, `/api/students/import`, `/api/students/import-file`, `/api/students/import-template` | Daftar/tambah siswa. Impor teks: body `{"text": "NIS,Nama,Kelas,JK\n..."}`. Impor file: multipart `file` (.xlsx/.csv/.txt, maks 2 MB). Template XLSX: GET `/api/students/import-template`. Duplikat NIS dilewati. `DELETE /api/students/{id}` menghapus siswa beserta absensi & nilainya. |
| GET | `/api/attendance?tanggal=YYYY-MM-DD`, `/api/attendance/summary` | Absensi per tanggal atau rekap kehadiran per siswa. |
| POST | `/api/attendance/bulk` | Body `{"tanggal", "records": [{"student_id", "status": "hadir|sakit|izin|alfa", "keterangan"}]}`. |
| GET | `/api/grades?mata_pelajaran=` | Daftar nilai tersimpan. |
| POST | `/api/grades/bulk` | Body `{"mata_pelajaran", "jenis", "kktp", "records": [{"student_id", "nilai"}]}`. Nilai 0–100. `DELETE /api/grades/{id}`. |
| GET | `/api/grades/analysis?mata_pelajaran=&kktp=&kelas=` | Rata-rata, predikat, ketuntasan, statistik per mapel. |
| POST | `/api/rapor/generate` | Body `RaporRequest`: `kelas`, `mata_pelajaran` (kosong = semua), `semester`, `tahun_pelajaran`, `kktp`, `catatan`, `wali_kelas` (kosong = nama penyusun), `nama_dokumen`. Menghasilkan ZIP berisi DOCX + PDF rapor per siswa + XLSX rekap (`doc_type: rapor`). |
| POST | `/api/semester/paket` | Body `SemesterPaketRequest` (gabungan perencanaan + paket). Sinkron; versi antrian: `POST /api/jobs/semester-paket`. Menghasilkan ZIP berisi ATP, Prota, Promes, RPP, Bank Soal, PPT (`doc_type: semester`). |

Semua dokumen baru (`atp`, `prota`, `promes`, `rapor`, `semester`) ikut muncul di `/api/documents`, bisa diunduh/dihapus/dibagikan lewat endpoint dokumen yang sudah ada.

## Variabel .env Tambahan

| Variabel | Default | Keterangan |
|---|---|---|
| `MAX_GENERATE_PER_DAY` | `100` | Batas generate per akun per hari; `0` = tanpa batas. |
| `MAX_VERSIONS_PER_DOCUMENT` | `20` | Versi riwayat per dokumen. |
| `SHARE_EXPIRE_DAYS` | `7` | Masa berlaku tautan berbagi. |
| `APP_BASE_URL` | `http://127.0.0.1:8000` | Alamat publik untuk tautan berbagi & reset. |
| `RESET_PASSWORD_HOURS` | `1` | Masa berlaku token reset. |
| `RESEND_API_KEY` | kosong | Kunci Resend untuk kirim email reset. |
| `MAIL_FROM` | `Guru AI Workspace <onboarding@resend.dev>` | Pengirim email reset. |
| `RESET_LINK_DEBUG` | `false` | Sertakan token reset di respons (khusus pengembangan). |
