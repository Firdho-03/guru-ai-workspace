# Panduan Pengguna — Guru AI Workspace

Panduan singkat untuk guru yang memakai aplikasi web Guru AI Workspace.

## 1. Masuk atau Daftar

1. Buka alamat aplikasi di browser.
2. Klik **Masuk** atau **Daftar**.
3. Saat mendaftar, isi nama lengkap, email, password (minimal 6 karakter), dan kode undangan dari pengelola aplikasi.
4. Setelah masuk, Anda akan melihat Dashboard.

## 2. Lengkapi Profil & Kop Surat

Lengkapi profil sebelum generate dokumen.

1. Buka menu **Profil** (atau klik banner peringatan di atas).
2. Isi nama penyusun, NIP, sekolah, alamat, kontak, kepala sekolah, kota, dan tahun pelajaran.
3. Pilih **Gaya Kop Surat**: Formal atau Ringkas.
4. Unggah logo kiri/kanan (PNG atau JPG, maksimal 3 MB) bila perlu.
5. Klik **Simpan Profil & Kop Surat**.

Di halaman Profil juga ada tabel **Aktivitas Akun Terbaru** dan tombol **Keluar dari semua perangkat**.

## 3. Unggah Modul Referensi

1. Buka tab **Pustaka Modul**.
2. Pilih file PDF, DOCX, atau TXT (maksimal 25 MB).
3. Untuk PDF, isi rentang halaman bila hanya butuh sebagian.
4. Klik **Unggah**. File PDF hasil scan diproses dengan OCR, jadi tunggu sampai selesai.
5. File yang sama tidak diproses ulang; teksnya diambil dari cache.

## 4. Generate Dokumen

### RPP
1. Buka tab **RPP**, pilih modul, isi identitas (mapel/topik boleh kosong agar dideteksi AI).
2. Klik **Generate RPP**. Tunggu proses selesai.
3. Unduh file Word (`.docx`) atau PDF (`.pdf`).

### Bank Soal
1. Buka tab **Bank Soal**, pilih modul, atur jumlah pilihan ganda (maks 30) dan uraian (maks 15).
2. Pilih jenis asesmen dan profil kesulitan.
3. Klik **Generate**. Hasil berisi naskah soal (`.docx`) dan kisi-kisi + kunci (`.xlsx`).

### Presentasi PPT
1. Buka tab **PPT**, pilih modul, atur jumlah slide (5–16) dan tema warna.
2. Klik **Generate**. Hasil berisi `.pptx` dan `.pdf`.

### Paket Ajar 1-Klik
1. Buka tab **Paket**, pilih modul, atur jumlah soal dan slide.
2. Klik **Generate Paket**. Semua file dikemas dalam satu `.zip`.
3. Bila proses gagal di tengah, dokumen yang sudah dibuat dibatalkan otomatis.

## 5. Riwayat & Editor

1. Buka tab **Riwayat & Editor**.
2. Filter jenis dokumen atau cari judul.
3. Klik **Sunting** untuk mengubah isi, lalu simpan. File dirender ulang tanpa memanggil AI.
4. Untuk RPP, tersedia **Generate ulang bagian** tertentu (misalnya ringkasan materi) dengan AI.
5. Tombol **Hapus** menghapus data dan semua file dokumen.

## 6. Tips

- Generate berulang dari modul dan parameter yang sama memakai cache AI, jadi lebih cepat dan hemat kuota.
- Dokumen terlama dihapus otomatis bila jumlah dokumen mencapai batas akun (default 100).
- Pasang aplikasi sebagai PWA lewat tombol **Install** di browser.
- Bila sesi berakhir, Anda akan diminta masuk kembali.

## 7. Fitur Tambahan

### Lupa Password
1. Di jendela **Masuk**, klik **Lupa password?**.
2. Masukkan email akun. Jika email terdaftar, tautan reset dikirim (atau tertulis di log server bila email belum diatur).
3. Buka tautan, masukkan password baru (minimal 6 karakter). Semua perangkat lama otomatis keluar.

### Batas Pemakaian
Setiap akun punya batas generate harian (default 100). Lihat pemakaian hari ini di tab **Profil** bagian Aktivitas Akun.

### Riwayat Versi
Saat Anda menyunting dokumen, isi lama otomatis disimpan sebagai versi. Buka dokumen di **Riwayat & Editor**, lalu pilih **Pulihkan** pada panel Riwayat Versi Dokumen.

### Bagikan Dokumen
Di tabel **Riwayat & Editor**, klik **Bagikan**. Tautan publik berlaku 7 hari dan bisa dicabut lewat permintaan hapus berbagi. Guru lain bisa membuka tautan tanpa login untuk mengunduh file.

### Impor Modul dari URL
Di tab **Pustaka Modul**, tempel tautan PDF/DOCX/TXT/halaman web publik lalu klik **Ambil & Simpan Modul**. Alamat internal sekolah (mis. 127.0.0.1) ditolak.

### Impor Soal Lama
Di **Editor Bank Soal**, unggah file soal lama atau tempel teks soal dengan format bernomor dan opsi A–E, lalu klik **Impor ke Bank Soal Ini**. Periksa hasilnya, lalu simpan dan render ulang.

## 8. Satu Semester (ATP → Rapor)

Tab **Semester (ATP–Rapor)** menggabungkan alur satu semester.

1. **Kalender Pendidikan** — isi tahun pelajaran, semester, tanggal mulai/selesai, dan hari libur (satu per baris `YYYY-MM-DD, Keterangan`). Klik **Simpan Kalender**. Tabel minggu menampilkan hari efektif dan libur.
2. **Perencanaan Semester** — pilih modul (opsional), isi mapel, fase/kelas, semester, daftar topik, dan CP. Klik **Susun ATP, Prota & Promes**. Tiga dokumen tersedia dalam DOCX dan XLSX. Promes otomatis memakai minggu efektif dari kalender dan menyisipkan minggu STS/SAS.
3. **Paket Satu Semester** — satu klik untuk ATP, Prota, Promes, RPP, Bank Soal, dan PPT dalam satu ZIP.
4. **Data Siswa** — impor cepat `NIS,Nama,Kelas,JK` per baris, impor file `.xlsx`/`.csv`/`.txt` (unduh template XLSX bila perlu), atau tambah satu per satu.
5. **Absensi** — pilih tanggal, klik **Tampilkan Siswa**, atur status (Hadir/Sakit/Izin/Alfa), lalu **Simpan Absensi**. Rekap kehadiran tampil di tabel bawah.
6. **Nilai & Analisis** — isi mapel, jenis penilaian, KKTP, klik **Tampilkan Nilai**, isi nilai siswa, lalu **Simpan Nilai**. Klik **Analisis Nilai** untuk melihat rata-rata, predikat, dan ketuntasan.
7. **Rapor** — isi kelas (kosong = semua), semester, KKTP, wali kelas, mapel (kosong = semua mapel), dan catatan, lalu **Susun Rapor**. Unduh ZIP (DOCX + PDF per siswa) atau XLSX rekap.

Data siswa, absensi, dan nilai hanya terlihat oleh akun pemiliknya.

### Mode Luring
Bila internet putus, aplikasi tetap menampilkan halaman dan data terakhir yang pernah dibuka. Generate dan simpan data tetap membutuhkan internet.
