# Deploy ke Render

Repo ini sudah punya `Dockerfile` dan `render.yaml`, jadi Render bisa membangun dan menjalankan backend FastAPI tanpa langkah manual.

> Render kadang meminta kartu untuk verifikasi identitas. Bila tidak punya kartu, pakai Railway: lihat [DEPLOY_RAILWAY.md](DEPLOY_RAILWAY.md).

## Langkah

1. Masuk ke https://dashboard.render.com dengan akun GitHub yang punya repo `Firdho-03/guru-ai-workspace`.
2. Pilih **New +** → **Blueprint**.
3. Pilih repo `guru-ai-workspace`. Render membaca `render.yaml`.
4. Isi environment variable yang diminta (lihat daftar secrets di bawah). Variabel yang bertanda `sync: false` akan diminta saat itu juga.
5. Klik **Apply / Deploy**. Tunggu build Docker selesai.
6. Buka URL publik `https://<nama-layanan>.onrender.com`. Halaman utama harus tampil.
7. Bila tautan berbagi atau reset password menunjuk alamat yang salah, isi `APP_BASE_URL` dengan URL publik di atas, lalu redeploy.

## Secrets / environment variable yang perlu diisi

Wajib minimal satu API key AI agar fitur generate (RPP, soal, PPT, paket, semester) berjalan:

| Variabel | Fungsi |
| --- | --- |
| `GROQ_API_KEY` | Provider AI prioritas 1 |
| `OPENROUTER_API_KEY` | Provider AI prioritas 2 |
| `GEMINI_API_KEY` | Provider AI prioritas 4 |
| `DEEPSEEK_API_KEY` | Provider AI prioritas 3 (opsional) |

Opsional:

| Variabel | Fungsi |
| --- | --- |
| `RESEND_API_KEY` | Kirim email reset password. Tanpa ini tautan hanya ditulis ke log server. |
| `MAIL_FROM` | Alamat pengirim email, misal `Guru AI Workspace <onboarding@resend.dev>`. |
| `APP_BASE_URL` | URL publik aplikasi. Kosongkan saja; default memakai `RENDER_EXTERNAL_URL` milik Render. |

Yang diisi otomatis oleh `render.yaml` (tidak perlu diubah):

- `STORAGE_DIR=/app/storage` — semua database, output, logo, dan template ditulis ke sini.
- `REGISTRATION_INVITE_CODE` — dibuat acak oleh Render. Lihat nilainya di **Environment**, lalu bagikan ke guru yang boleh mendaftar. Akun pertama selalu bisa daftar tanpa kode.
- `COOKIE_SECURE=true`, `RATE_LIMIT_ENABLED=true`, `ENABLE_API_DOCS=false`, `REGISTRATION_MODE=invite`, batas kuota.

## Penyimpanan data (penting)

Paket **Free** tidak punya persistent disk. Database SQLite dan berkas hasil generate akan hilang setiap layanan restart atau redeploy. Paket Free juga tidur setelah 15 menit tanpa akses dan bangun lagi saat dibuka.

Untuk data permanen:

1. Upgrade layanan ke paket **Starter** (berbayar).
2. Di `render.yaml`, ubah `plan: free` menjadi `plan: starter`.
3. Hapus tanda `#` pada blok `disk` (`mountPath: /app/storage`, `sizeGB: 1`).
4. Commit, push, lalu **Manual Deploy** di Render.

## Setelah deploy

- Uji halaman utama dan login.
- Buka **Environment** untuk melihat `REGISTRATION_INVITE_CODE`.
- Bila ada error, buka tab **Logs** di dashboard Render.
