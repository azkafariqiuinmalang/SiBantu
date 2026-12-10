<p align="center">
  <img src="static/img/logo/sibantu-logo-1600.png" alt="Logo SiBantu: dua tangan yang membentuk atap di atas sebuah keluarga" width="440">
</p>

<p align="center">
  <strong>Sistem Pendukung Keputusan Kelompok untuk Prioritas Bantuan Pascagempa</strong><br>
  Malang Raya: Kabupaten Malang, Kota Malang, dan Kota Batu
</p>

<p align="center">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-0b151f?logo=python&logoColor=white">
  <img alt="Flask 3" src="https://img.shields.io/badge/Flask-3.x-0b151f?logo=flask&logoColor=white">
  <img alt="PostgreSQL Supabase" src="https://img.shields.io/badge/PostgreSQL-Supabase-006065?logo=supabase&logoColor=white">
  <img alt="Deploy Vercel" src="https://img.shields.io/badge/Deploy-Vercel-0b151f?logo=vercel&logoColor=white">
  <img alt="Status prototipe UAS" src="https://img.shields.io/badge/Status-Prototipe%20UAS-a92321">
</p>

---

## Daftar isi

- [Tentang SiBantu](#tentang-sibantu)
- [Fitur utama](#fitur-utama)
- [Alur keputusan](#alur-keputusan)
- [Aktor dan kriteria](#aktor-dan-kriteria)
- [Teknologi](#teknologi)
- [Menjalankan secara lokal](#menjalankan-secara-lokal)
- [Simulasi untuk demo](#simulasi-untuk-demo)
- [Deploy ke Vercel](#deploy-ke-vercel)
- [Pengujian](#pengujian)
- [Keamanan dan privasi](#keamanan-dan-privasi)
- [Dokumentasi proyek](#dokumentasi-proyek)
- [Atribusi](#atribusi)

## Tentang SiBantu

Setelah gempa bumi, kebutuhan logistik setiap kecamatan berbeda, sementara bantuan terbatas. **SiBantu** (Sistem Informasi Bantuan) membantu tiga pengambil keputusan menentukan **urutan prioritas kecamatan penerima bantuan logistik dasar** secara terukur dan transparan.

Data kondisi wilayah dicatat Koordinator Lapangan dan diverifikasi Kepala BPBD. Setiap pengambil keputusan menilai **kepentingan kriteria** dengan AHP, lalu hasilnya diolah dengan TOPSIS dan digabungkan dengan Borda menjadi rekomendasi kelompok.

> [!IMPORTANT]
> Keluaran SiBantu adalah **rekomendasi prioritas**, bukan perintah penyaluran otomatis. Sistem tidak memprediksi gempa, tidak menghitung jumlah barang, dan tidak mengatur rute. Seluruh data contoh berlabel **SIMULASI**.

## Fitur utama

| Area | Kemampuan |
|---|---|
| **Akses** | Login tiga peran, hash password scrypt, CSRF, pembatasan percobaan login, pencabutan sesi saat password atau status akun berubah |
| **Pendataan** | Pendaftaran kejadian (waktu WIB), usulan dan persetujuan kecamatan, penugasan, *Tugas saya* untuk koordinator, laporan berversi dengan validasi server |
| **Verifikasi** | Setujui atau tolak laporan dengan alasan; perbaikan disimpan sebagai versi baru |
| **Ronde terkunci** | Snapshot data terverifikasi per ronde; ronde lama menjadi arsip baca-saja |
| **Penilaian AHP** | 15 perbandingan bertahap, langkah urutkan kriteria, perkiraan dari jawaban sebelumnya, dan saran pasangan penyebab CR tinggi; ditolak bila CR > 0,10 |
| **Hasil kelompok** | TOPSIS per pengambil keputusan, tombol Hitung Borda untuk Kepala BPBD, tabel perhitungan Borda terbobot, kartu prioritas 1, pengesahan oleh Kepala BPBD |
| **Dashboard** | Stepper alur keputusan, peta 41 kecamatan (terdampak, status pendataan, prioritas kelompok), progres tiga penilai |
| **Audit** | Riwayat akun, aktivitas pendataan, dan input penilaian tersimpan sehingga hasil dapat dihitung ulang |

## Alur keputusan

```mermaid
flowchart LR
    A[Kejadian gempa<br>didaftarkan] --> B[Pendataan<br>per kecamatan]
    B --> C[Verifikasi<br>Kepala BPBD]
    C --> D[Snapshot ronde<br>dikunci]
    D --> E1[AHP<br>Kepala BPBD]
    D --> E2[AHP<br>Koordinator]
    D --> E3[AHP<br>Dinas Sosial]
    E1 --> F1[TOPSIS]
    E2 --> F2[TOPSIS]
    E3 --> F3[TOPSIS]
    F1 --> G[Borda<br>kelompok]
    F2 --> G
    F3 --> G
    G --> H[Pengesahan<br>rekomendasi]
```

1. **AHP**: setiap pengambil keputusan membandingkan 15 pasangan kriteria dengan skala Saaty. Bobot berasal dari eigenvector; penilaian diterima bila `CR = CI / RI ≤ 0,10` (RI = 1,24 untuk n = 6).
2. **TOPSIS**: snapshot yang sama dinormalisasi, diberi bobot milik masing-masing penilai, lalu diurutkan dengan nilai preferensi `V = D⁻ / (D⁺ + D⁻)`.
3. **Borda terbobot**: kecamatan pada peringkat k dari N mendapat `(N − k + 1) × V` dari setiap penilai. Poin Borda adalah jumlahnya, dan Nilai Borda = poin ÷ total poin. Bila seri, peringkat Kepala BPBD menjadi pemecah seri. Borda dihitung saat Kepala BPBD menekan **Hitung Borda**, lalu tabel rinciannya (Ranking 1 sampai N, Poin Borda, Nilai Borda, Rank) tampil di Hasil kelompok.

Rincian rumus dan kasus khusus: [`docs/DECISION_ENGINE.md`](docs/DECISION_ENGINE.md).

## Aktor dan kriteria

| Aktor (peran login) | Tugas | Pengambil keputusan |
|---|---|---|
| Kepala BPBD (`bpbd`) | Mendaftarkan kejadian, menyetujui kecamatan, menugaskan, memverifikasi laporan, mengelola akun, mengesahkan rekomendasi | DM1, pemecah seri |
| Koordinator Lapangan (`lapangan`) | Mengusulkan kecamatan, mengisi dan memperbaiki laporan kondisi wilayah | DM2 |
| Perwakilan Dinas Sosial (`sosial`) | Membaca kondisi dan kebutuhan wilayah | DM3 |

| Kode | Kriteria | Sifat | Satuan |
|---|---|---|---|
| C1 | Jumlah pengungsi yang membutuhkan bantuan | Benefit | orang |
| C2 | Tingkat kerusakan hunian | Benefit | skor 1–5 |
| C3 | Proporsi pengungsi kelompok rentan | Benefit | % |
| C4 | Tingkat gangguan fasilitas kebutuhan dasar | Benefit | skor 1–5 |
| C5 | Kecukupan logistik lokal | Cost | % |
| C6 | Jarak posko induk ke titik gempa | Benefit | km |

Kriteria versi 2.0 berlaku untuk laporan dan ronde baru. Ronde versi 1.0 (C6 dalam jam) disimpan sebagai arsip dan tidak dikonversi.

## Teknologi

| Lapisan | Pilihan |
|---|---|
| Backend | Python 3.10+, Flask 3, templat Jinja |
| Basis data | PostgreSQL Supabase (schema privat `sibantu`, 14 tabel, migrasi versi 6); SQLite untuk pengembangan dan pengujian |
| Antarmuka | HTML, CSS, dan JavaScript tanpa framework; tema terang "Lembar Survei"; peta canvas dari GeoJSON lokal |
| Hosting | Vercel (Python Serverless Function) |

<details>
<summary><strong>Struktur folder</strong></summary>

```text
UAS/
├── app.py              # factory create_app, rute penilaian dan hasil
├── auth.py             # login, sesi, CLI akun
├── accounts.py         # pengelolaan pengguna dan password
├── fieldwork.py        # kejadian, kecamatan, penugasan, laporan, verifikasi
├── rounds.py           # pembukaan ronde dan snapshot
├── dashboard.py        # dashboard dan API peta
├── decision_engine.py  # AHP, TOPSIS, Borda (fungsi murni)
├── simulation.py       # data simulasi dan penilaian contoh
├── database.py         # koneksi SQLite/PostgreSQL dan migrasi
├── api/index.py        # entry point Vercel
├── migrations/         # migrasi skema bernomor
├── templates/          # halaman Jinja
├── static/             # CSS, JavaScript, logo, foto
├── data/               # batas 41 kecamatan Malang Raya
├── examples/           # data fiktif dan fixture AHP
├── tests/              # pengujian Python dan JavaScript
└── docs/               # dokumen produk dan teknis
```
</details>

## Menjalankan secara lokal

**Prasyarat:** Python 3.10 atau lebih baru.

```powershell
python -m pip install -r requirements.txt
$env:GDSS_PORT = '5050'
python app.py
```

Buka <http://127.0.0.1:5050/login>, atau jalankan `JALANKAN_SIBANTU.bat` di Windows.

### Basis data

- **Tanpa konfigurasi**, aplikasi memakai SQLite `instance/assessment.sqlite3`.
- **Dengan Supabase**, salin `.env.example` menjadi `.env`, lalu isi:
  - `SUPABASE_DB_URL`: URI **Session pooler** (port 5432) dari panel *Connect* Supabase, dengan password yang sudah di-URL-encode.
  - `SECRET_KEY` (opsional di lokal): teks acak panjang. Bila kosong, kunci sesi dibuat di `instance/session.key`.

Migrasi berjalan otomatis saat aplikasi dibuka. Bila Supabase gagal dihubungi, aplikasi berhenti dengan pesan galat dan tidak beralih diam-diam ke SQLite.

### Akun

Akun dibuat Kepala BPBD; tidak ada pendaftaran mandiri. Untuk instalasi baru:

```powershell
python -m flask --app app create-user --role bpbd
```

Setelah itu, pengguna lain ditambahkan lewat menu **Pengguna**. Setiap aktor dapat mengganti password lewat **Akun saya** (minimal 12 karakter). Kredensial awal proyek ini tersimpan lokal di `instance/AKUN_AWAL_SIBANTU.txt` dan tidak pernah masuk Git.

### Perintah CLI

| Perintah | Fungsi |
|---|---|
| `python -m flask --app app database-status` | Memeriksa backend aktif dan koneksi baca |
| `python -m flask --app app create-user --role <peran>` | Membuat akun `bpbd`, `lapangan`, atau `sosial` |
| `python -m flask --app app init-demo-users` | Tiga akun demo acak (khusus SQLite lokal) |
| `python -m flask --app app seed-malang-simulation` | Membuat kasus SIMULASI empat kecamatan (idempoten) |
| `python -m flask --app app seed-demo-assessments` | Mengisi penilaian **contoh** tiga aktor untuk kasus SIMULASI |

## Simulasi untuk demo

Kasus **`GB-SIM-MLG-001`** memuat empat kecamatan di Malang Selatan dengan data fiktif dari [`examples/malang_raya_simulation.json`](examples/malang_raya_simulation.json):

| Kecamatan | C1 pengungsi | C2 | C3 rentan (%) | C4 | C5 kecukupan (%) | C6 jarak (km) |
|---|---:|---:|---:|---:|---:|---:|
| Gedangan | 1.600 | 4 | 20 | 4 | 16,67 | 38 |
| Sumbermanjing Wetan | 1.850 | 5 | 30 | 4 | 28,57 | 52 |
| Dampit | 2.100 | 3 | 40 | 3 | 43,75 | 44 |
| Tirtoyudo | 1.200 | 4 | 45 | 5 | 16,00 | 61 |

Perintah `seed-demo-assessments` mengisi penilaian **contoh** dengan tiga persona: Kepala BPBD menekankan jumlah pengungsi, Koordinator menekankan kerusakan hunian dan layanan dasar, Dinas Sosial menekankan kelompok rentan. Seluruh CR ≤ 0,10. Perintah ini hanya berlaku untuk kasus SIMULASI, menolak menimpa draf atau penilaian yang sudah ada, dan tidak mengesahkan rekomendasi ([ADR-029](DECISIONS.md)).

Perintah ini tidak menghitung Borda. Setelah ketiga penilaian terkirim, Kepala BPBD menekan **Hitung Borda**. Dengan penilaian contoh, hasilnya: **1. Sumbermanjing Wetan** (Nilai Borda 0,34583), 2. Tirtoyudo (0,34383), 3. Dampit (0,20525), 4. Gedangan (0,10509).

**Skenario demo singkat**

1. Masuk sebagai Kepala BPBD dan buka **Ringkasan operasi**. Stepper menunjukkan tahap *Menunggu hitung Borda*.
2. Buka **Hasil kelompok**, periksa rincian TOPSIS setiap penilai, lalu klik **Hitung Borda**. Tabel perhitungan Borda dan kartu prioritas 1 muncul.
3. Kembali ke peta dan pilih tampilan **Prioritas bantuan kelompok** untuk melihat urutan di peta.
4. Klik **Sahkan sebagai Kepala BPBD**.

## Deploy ke Vercel

SiBantu berjalan sebagai Python Serverless Function (`api/index.py`, `vercel.json`).

1. Import repositori ini di Vercel dan pilih **Application Preset: Other**. Peringatan *"We detected Flask"* boleh diabaikan karena konfigurasi memakai `vercel.json`.
2. Isi **Environment Variables** untuk Production dan Preview:

   | Variabel | Nilai |
   |---|---|
   | `SUPABASE_DB_URL` | URI Supabase, sama seperti `.env` lokal |
   | `SECRET_KEY` | 64 karakter acak: `python -c "import secrets; print(secrets.token_hex(32))"` |
   | `COOKIE_SECURE` | `1` (opsional; aktif otomatis di Vercel) |

3. Klik **Deploy**. Setiap push ke `main` akan dideploy ulang.

Sistem file Vercel bersifat read-only, sehingga aplikasi tidak menulis berkas apa pun. Bila `SECRET_KEY` atau `SUPABASE_DB_URL` kosong, aplikasi berhenti dengan pesan yang menyebut variabel tersebut. Folder `laporan/`, `tests/`, dan dokumen tidak diunggah (`.vercelignore`). Akses pertama setelah lama tidak dipakai bisa memerlukan beberapa detik (*cold start*).

## Pengujian

```powershell
python -m unittest discover -s tests -v
node --test tests/ahp_form.test.cjs
```

Cakupan pengujian meliputi autentikasi dan pencabutan sesi, pengelolaan akun, migrasi dan preservasi ronde arsip, pendataan dan verifikasi, validasi C6, AHP pada seluruh skala Saaty beserta saran konsistensi, TOPSIS dengan kriteria cost, Borda terbobot dengan tombol Hitung Borda dan aturan seri, penilaian contoh simulasi, persyaratan lingkungan Vercel, serta logo dan favicon. Pengujian memakai SQLite sementara dan tidak menyentuh Supabase. Tampilan diperiksa di browser pada lebar 1440 dan 375 piksel.

## Keamanan dan privasi

- Seluruh halaman internal memerlukan login; peran diperiksa di server, bukan hanya disembunyikan di antarmuka.
- Password disimpan sebagai hash scrypt; riwayat akun tidak menyimpan password asli.
- Schema `sibantu` tidak dibuka ke Data API Supabase; hanya backend yang terhubung melalui role `sibantu_app`. Autentikasi memakai sesi Flask, belum Supabase Auth.
- `.env`, `instance/`, dan kredensial tidak pernah di-commit.
- Data pengungsi disimpan sebagai agregat per kecamatan, tanpa data pribadi.

Lihat [`docs/SECURITY_PRIVACY.md`](docs/SECURITY_PRIVACY.md).

## Dokumentasi proyek

| Dokumen | Isi |
|---|---|
| [`PROJECT_CONTEXT.md`](PROJECT_CONTEXT.md) | Tujuan, konteks, cakupan, dan istilah |
| [`PRD.md`](PRD.md) | Kebutuhan produk dan kriteria penerimaan |
| [`DECISIONS.md`](DECISIONS.md) | Keputusan arsitektur (ADR) dan hal yang belum final |
| [`PROGRES_SIBANTU.md`](PROGRES_SIBANTU.md) | Catatan progres pengembangan |
| [`docs/WORKFLOWS.md`](docs/WORKFLOWS.md) | Use case dan transisi status |
| [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) | Model data dan integritas |
| [`docs/DECISION_ENGINE.md`](docs/DECISION_ENGINE.md) | AHP, TOPSIS, Borda, dan kasus khusus |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Arsitektur modular |
| [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) | Kontrak endpoint |
| [`docs/SECURITY_PRIVACY.md`](docs/SECURITY_PRIVACY.md) | Autentikasi, RBAC, audit, privasi |
| [`docs/TEST_PLAN.md`](docs/TEST_PLAN.md) | Rencana pengujian |
| [`docs/UX_SCREENS.md`](docs/UX_SCREENS.md) | Rute dan elemen antarmuka |
| [`design-system/sibantu/MASTER.md`](design-system/sibantu/MASTER.md) | Sistem desain "Lembar Survei" |
| [`static/img/logo/FILOSOFI_LOGO.md`](static/img/logo/FILOSOFI_LOGO.md) | Filosofi dan aturan pakai logo |

**Untuk AI coding agent:** baca [`AGENTS.md`](AGENTS.md) terlebih dahulu. Jangan mengganti stack, menghapus data, atau mengubah spesifikasi metode tanpa konfirmasi; data contoh harus tetap berlabel SIMULASI.

## Atribusi

- **Batas kecamatan:** [cahyadsn/wilayah_boundaries](https://github.com/cahyadsn/wilayah_boundaries) melalui [aaronsanger/idn-geojson](https://github.com/aaronsanger/idn-geojson); hanya untuk visualisasi prototipe, bukan batas administrasi resmi ([`data/README.md`](data/README.md)).
- **Foto halaman masuk:** *Tugu Kota Malang* oleh Ulumarifah, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), melalui [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Tugu_Kota_Malang_(3).jpg).
- **Logo:** "Tangan yang Menjadi Atap", dibuat untuk proyek ini ([filosofi](static/img/logo/FILOSOFI_LOGO.md)).

---

<p align="center">
  <img src="static/img/logo/sibantu-mark-512.png" alt="" width="56"><br>
  <sub>SiBantu: prototipe Proyek UAS Praktikum Sistem Informasi. Bukan sistem resmi BPBD atau BNPB.</sub>
</p>
