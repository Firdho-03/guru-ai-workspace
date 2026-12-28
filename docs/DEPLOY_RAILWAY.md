# Deploy ke Railway (tanpa kartu)

Railway bisa dihubungkan ke GitHub dan membangun `Dockerfile` di repo ini. Railway mengisi variabel `PORT` sendiri dan aplikasi sudah mendengarkan `0.0.0.0:$PORT`. Untuk pendaftaran, Railway memakai verifikasi akun GitHub; tidak meminta kartu, tetapi akun GitHub yang masih sangat baru bisa dibatasi.

## Langkah

1. Masuk ke https://railway.com dengan akun GitHub `Firdho-03`.
2. Klik **New Project** → **Deploy from GitHub repo** → pilih `Firdho-03/guru-ai-workspace`.
   Bila diminta memilih builder, pilih **Dockerfile** (Railway biasanya mendeteksinya otomatis).
3. Buka layanan → tab **Variables** → **Raw Editor**, lalu tempel variabel berikut (ganti nilainya):

   ```env
   STORAGE_DIR=/app/storage
   COOKIE_SECURE=true
   ENABLE_API_DOCS=false
   REGISTRATION_MODE=invite
   REGISTRATION_INVITE_CODE=ganti_dengan_kode_rahasia_panjang
   RATE_LIMIT_ENABLED=true
   AI_CACHE_ENABLED=true
   GROQ_API_KEY=isi_api_key_groq
   OPENROUTER_API_KEY=isi_api_key_openrouter
   GEMINI_API_KEY=isi_api_key_gemini
   ```

   Minimal satu API key AI (`GROQ_API_KEY` / `OPENROUTER_API_KEY` / `GEMINI_API_KEY` / `DEEPSEEK_API_KEY`) harus diisi agar fitur generate berjalan. `RESEND_API_KEY` dan `MAIL_FROM` opsional untuk email reset password. `APP_BASE_URL` boleh kosong: aplikasi otomatis memakai `RAILWAY_PUBLIC_DOMAIN`.

4. Tambahkan volume agar database SQLite dan hasil generate tidak hilang saat redeploy:
   - Klik kanan area proyek (atau tekan `Ctrl+K`) → **Create Volume** (atau **Add Volume**).
   - Hubungkan ke layanan `guru-ai-workspace`.
   - Isi **Mount Path** = `/app/storage`.
5. Buka tab **Settings** → **Networking** → **Generate Domain**. Railway memberi alamat `https://<nama>.up.railway.app`.
6. Buka alamat itu di browser. Halaman utama harus tampil.
7. Daftar akun pertama tanpa kode undangan. Akun berikutnya wajib memakai `REGISTRATION_INVITE_CODE`.

## Catatan paket gratis Railway

- Tidak perlu kartu. Paket gratis memakai kredit penggunaan bulanan; bila kredit habis, layanan berhenti sampai bulan berikutnya.
- Volume gratis dibatasi kecil (sekitar 0,5 GB). Cukup untuk database dan puluhan dokumen; atur `MAX_DOCUMENTS_PER_USER` bila perlu.
- Bila kuota bulanan tidak mencukupi, perkecil pemakaian atau hapus dokumen lama.

## Setelah deploy

- Uji halaman utama, daftar akun, dan login.
- Bila tautan berbagi atau reset password menunjuk alamat yang salah, isi `APP_BASE_URL` dengan domain Railway lalu redeploy.
- Log build dan runtime ada di tab **Deployments** → pilih deploy → **View Logs**.
