# Ledger Lokality: Workspace Rekapitulasi Keuangan dan Tanya Data AI

Workspace rekapitulasi keuangan internal dan asisten analitik data untuk **PT Lokal Komoditi Indonesia (Lokality)**, produsen olahan mie sehat bebas gluten (berbasis tepung mocaf, beras, dan jagung dengan fortifikasi tempe).

Sistem ini mengintegrasikan dua kapabilitas utama dalam satu arsitektur terpadu:
1. **Tutup Buku dan Draf Laba Rugi Berbantuan AI**: Penyerapan laporan kas (*Cash Report* Excel), rekening koran (*bank mutation* PDF), dan nota fisik; normalisasi sesuai SOP internal; rekonsiliasi mutasi; serta penyusunan draf Laporan Laba Rugi (*PnL*) bulanan.
2. **Tanya Data (Chatbot Analitik Finansial)**: Asisten interaktif berbasis bahasa alami (Bahasa Indonesia) yang menjawab pertanyaan seputar angka finansial, kepatuhan SOP, serta pencatatan kas harian dengan rujukan data yang dapat ditelusuri (*traceable numbers*).

Arsitektur sistem dibangun di atas prinsip **Close-the-Books**: tiga antarmuka visual (*Capture*, *Workflow*, *Dashboard*) di atas satu mesin orkestrasi (*Engine Graph*), satu buku besar transaksi (*Single Ledger*), dan pencatatan jejak audit per putaran (*Traceability Run*).

---

## Daftar Isi

1. [Gambaran Umum Proyek](#1-gambaran-umum-proyek)
2. [Konteks Bisnis dan Rumusan Masalah](#2-konteks-bisnis-dan-rumusan-masalah)
3. [Arsitektur dan Tumpukan Teknologi](#3-arsitektur-dan-tumpukan-teknologi)
4. [Prasyarat dan Dependensi](#4-prasyarat-dan-dependensi)
5. [Panduan Instalasi dan Pengaturan](#5-panduan-instalasi-dan-pengaturan)
6. [Cara Menjalankan dan Memverifikasi](#6-cara-menjalankan-dan-memverifikasi)
7. [Evaluasi dan Guardrails AI](#7-evaluasi-dan-guardrails-ai)
8. [Panduan Deployment](#8-panduan-deployment)
9. [CLI, Skrip, dan Otomasi](#9-cli-skrip-dan-otomasi)
10. [Penghargaan dan Batasan](#10-penghargaan-dan-batasan)

---

## 1. Gambaran Umum Proyek

### Ringkasan Eksekutif
Pengelolaan rekapitulasi keuangan pada UMKM manufaktur pangan sering kali terkendala format pencatatan kas internal yang tidak standar, dokumen bukti transaksi yang tercecer, serta lambatnya proses rekonsiliasi manual terhadap rekening koran bank. Ledger Lokality memangkas waktu tutup buku bulanan dari beberapa hari menjadi hitungan menit dengan alur penyerapan multi-dokumen otomatis, kategorisasi transaksi berbasis kecerdasan buatan dengan gerbang keyakinan (*confidence gate*), serta chatbot analitik finansial yang dijamin bebas halusinasi angka melalui sistem *Number Gate* deterministik.

### Persona Pengguna dan Proposisi Nilai

| Persona | Peran dan Tanggung Jawab | Manfaat Utama Ledger Lokality |
|---|---|---|
| **Data Steward** (Staf Administrasi & Kasir) | Mengunggah dokumen harian (Cash Report, mutasi PDF, foto nota), mencatat transaksi tunai cepat via chat, dan melengkapi dokumen bukti yang kurang. | Deteksi duplikasi otomatis, forward-fill tanggal cerdas, dan pelacak nota hilang (*missing-receipt tracker*) secara otomatis. |
| **Reviewer / Manajer Keuangan** (Pemilik / Finance Lead) | Memeriksa draf Laba Rugi bulanan, menyetujui transaksi dengan keyakinan rendah di antrean reviu, dan menelaah kesehatan arus kas. | Draf Laba Rugi instan, verifikasi selisih rekonsiliasi 6 tipe SOP, dan penelusuran setiap nominal hingga baris sumber dokumen aslinya. |

### Diagram Arsitektur dan Alur Kerja

```mermaid
flowchart TD
    subgraph Input ["Dokumen Masukan"]
        CR["Cash Report (.xlsx)"]
        BM["Mutasi Bank (.pdf)"]
        RC["Bukti Nota / Kuitansi (Foto/Scan)"]
        SOP["Dokumen SOP (.pdf / .docx)"]
    end

    subgraph Engine ["Close-the-Books Engine (9-Node Graph)"]
        N1["1. Intake & Deduplication"]
        N2["2. Parsers (Excel, PyMuPDF, Vision)"]
        N3["3. SOP RAG & Wiki Compiler"]
        N4["4. Rule-Based Categorization"]
        N5["5. Jev Typed Judgment / DeepSeek Fallback"]
        N6["6. Confidence Gate & Review Queue"]
        N7["7. Single Ledger Writer & Invariants Check"]
        N8["8. PnL Generator (PnL vs Non-PnL Split)"]
        N9["9. Verification & Packet Audit Generator"]
    end

    subgraph Storage ["Penyimpanan Data"]
        PG[("PostgreSQL 16 + pgvector")]
        FS[("Audit Packets & Checkpoints")]
    end

    subgraph Surfaces ["Permukaan Aplikasi"]
        DASH["Dashboard & Rekonsiliasi"]
        QUEUE["Review Queue (Human-in-the-Loop)"]
        CHAT["Tanya Data Chatbot (Docked & Full Page)"]
        TRACE["Traceability & Audit Drawer"]
    end

    CR --> N1
    BM --> N1
    RC --> N1
    SOP --> N1

    N1 --> N2
    N2 --> N3
    N3 --> N4
    N4 --> N5
    N5 --> N6
    N6 --> N7
    N7 --> N8
    N8 --> N9

    N7 <--> PG
    N9 --> FS

    PG --> DASH
    N6 --> QUEUE
    PG --> CHAT
    FS --> TRACE
```

### Keunggulan Utama
- **Angka Lahir dari Kode, Bukan LLM**: Model bahasa tidak pernah menghitung nominal rupiah. Semua kalkulasi matematika, agregasi laba rugi, dan saldo dijalankan secara deterministik oleh kode Python. LLM hanya memformulasikan narasi penjelasan.
- **Tiga Lapisan Pembagian Tugas**:
  1. *DeepSeek V4.1 Flash*: Menangani ekstraksi bahasa alami, visual struk belanja, dan pembentukan narasi ramah pengguna.
  2. *Jev Runtime (Clef Fallback)*: Menghasilkan penilaian terstruktur (*typed judgments*) dengan probabilitas eksplisit untuk routing niat dan kategorisasi.
  3. *Deterministik Engine*: Melakukan eksekusi kueri SQL berparameter, validasi invarian matematis, dan pembukuan ledger.
- **Pemisahan Tegas PnL vs Non-PnL**: Belanja modal (*capex* seperti mesin continuous sealer), transfer antar rekening sendiri, dan prive pemilik secara ketat diisolasi dari perhitungan beban operasional sehingga tidak merusak nilai laba bersih.
- **Auditabilitas Penuh (*Traceability*)**: Setiap angka yang ditampilkan pada dashboard atau dijawab oleh chatbot dapat diklik untuk membuka laci rujukan yang memuat baris transaksi penyusun beserta berkas sumbernya.

---

## 2. Konteks Bisnis dan Rumusan Masalah

### Latar Belakang Perusahaan
PT Lokal Komoditi Indonesia (Lokality) memproduksi produk makanan sehat berbahan baku lokal nusantara, khususnya mie instan sehat bebas gluten berbahan dasar tepung mocaf, tepung beras, dan tepung jagung yang difortifikasi dengan tempe. Operasional keuangan perusahaan mencakup transaksi bahan baku dari berbagai petani lokal, penjualan grosir ke reseller, penjualan ritel melalui lokapasar daring (Tokopedia, Shopee), serta operasional harian pabrik dan kantor.

### Titik Masalah (*Pain Points*)
1. **Konvensi Debet dan Kredit yang Terbalik**: Laporan kas internal perusahaan menggunakan konvensi: kolom `DEBET` mencatat uang masuk (*cash in*) dan kolom `KREDIT` mencatat uang keluar (*cash out*). Hal ini berlawanan dengan konvensi rekening koran perbankan, sehingga staf sering salah paham saat rekonsiliasi manual.
2. **Spreadsheet Mentah yang Kotor**: Berkas Cash Report bulanan memuat baris non-transaksi (seperti `Saldo Awal`, `SUB TOTAL`, `SISA SALDO`), penggabungan baris tanggal (*forward-fill*), serta variasi format penulisan tanggal (`2026-01-01`, `1-Maret -26`, `1 Juni 2026`).
3. **Bukti Transaksi Fisik yang Hilang**: Rata-rata 26 hingga 86 baris transaksi per bulan tidak memiliki nota fisik pendukung, menyulitkan validasi kepatuhan pajak dan audit internal.
4. **Rekonsiliasi Antar Rekening yang Rumit**: Perusahaan menggunakan beberapa rekening bank (misalnya Bank Nusantara, Bank Swadaya) dan Kas Operasional tunai. Pemindahan dana internal sering kali keliru dihitung sebagai pemasukan atau pengeluaran ganda.
5. **Kebutuhan Akses Data yang Cepat dan Terpercaya**: Pihak manajemen membutuhkan jawaban cepat terkait posisi kas dan biaya operasional tanpa risiko kesalahan hitung dari asisten kecerdasan buatan konvensional.

### Solusi yang Diberikan
Ledger Lokality menyelesaikan masalah di atas melalui:
- Mesin parser berbasis aturan yang menormalisasi format tanggal dan membersihkan baris agregat spreadsheet secara otomatis.
- Deteksi duplikasi transaksi cerdas berbasis perpaduan rekening, tanggal, uraian, dan nominal.
- Rekonsiliasi otomatis dengan pengelompokan 6 jenis selisih resmi sesuai SOP (belum tercatat, nominal salah, tanggal salah, transfer antar rekening, biaya administrasi bank, transaksi lain).
- Chatbot Tanya Data dengan gerbang keamanan berlapis (*confidence gate*, *number gate*, dan *tool gate*).

---

## 3. Arsitektur dan Tumpukan Teknologi

### Tumpukan Teknologi Utama

| Komponen | Teknologi | Versi | Peran dalam Sistem |
|---|---|---|---|
| **Frontend Framework** | Next.js (App Router) | 16.4.6 | Antarmuka pengguna responsif, perutean halaman, server-side rendering |
| **UI Library & Styling** | React, Tailwind CSS | 19.3.1 / 4.3.5 | Komponen interaktif modern, utilitas styling desain monokrom hangat |
| **Komponen Tabel** | TanStack Table | 9.3.1 | Penampil tabel buku besar, riwayat penyerapan, dan jejak audit run |
| **Ikonografi** | Lucide React | 1.77.0 | Ikon fungsional minimalis |
| **Backend Framework** | FastAPI | 0.165 | API backend asinkron berkinerja tinggi, dokumentasi OpenAPI |
| **Validasi Data** | Pydantic | 2.14 | Validasi skema permintaan dan respons API strictly-typed |
| **Basis Data** | PostgreSQL + pgvector | 16 | Penyimpanan relasional transaksi, antrean reviu, vektor embeddings SOP |
| **ORM & Migrasi** | SQLAlchemy (async) + Alembic | 2.1 / 1.20 | Pemetaan objek relasional dan versioning skema basis data |
| **Parsing Dokumen** | PyMuPDF, openpyxl | 1.25+ / 3.1.5 | Pembacaan layer teks PDF mutasi bank dan pembacaan berkas Excel |
| **Penilaian AI (Judgment)** | Jev Runtime (Clef Fallback) | 1.14 | Klasifikasi terstruktur dengan skor probabilitas untuk routing niat |
| **Model Bahasa & Visi** | DeepSeek V4.1 Flash | V4.1 Flash | Ekstraksi teks struk nota fisik dan formulasi jawaban percakapan |
| **Vektor & RAG** | bge-m3 / HashingEmbedder | 1024-dim | Pencarian semantik potongan SOP dan kebijakan internal |
| **Observabilitas** | Phoenix OpenTelemetry | OTel Semantics | Pelacakan jejak run (*tracing*), evaluasi run, dan metrik latensi |
| **Pengujian & Evaluasi** | Pytest, Golden Suite | 9.2.0 | Pengujian unit, integrasi, dan harness evaluasi 4 metrik RAG |

### Struktur Direktori Proyek

```text
g6-project/
├── backend/
│   ├── app/
│   │   ├── api/            # Router endpoint FastAPI (auth, closing, chat, health)
│   │   ├── auth/           # Otentikasi session cookie, password hashing Argon2
│   │   ├── chatbot/        # Graph chatbot Tanya Data (classify, hitung, cari, catat)
│   │   ├── closing/        # Engine tutup buku, runner, dan pelaporan laba rugi
│   │   ├── eval/           # Fixtures sintetis, data xlsx, golden dataset, runner eval
│   │   ├── ingestion/      # Pipeline penyerapan 9-node (intake, parsers, validator)
│   │   ├── judgment/       # Klien Jev dan Clef fallback untuk klasifikasi typed
│   │   ├── ledger/         # Repository buku besar, komputasi PnL, 23 kategori enum
│   │   ├── llm/            # Klien DeepSeek (tools, vision, narrative generator)
│   │   ├── observability/  # OpenTelemetry spans, audit packet generator, Phoenix
│   │   ├── rag/            # Vektor embeddings bge-m3 dan pencarian potongan SOP
│   │   └── wiki/           # Mesin kompilasi SOP markdown incremental dan linter
│   ├── scripts/            # Script CLI (run_closing, run_eval, run_ingest, wiki, user)
│   ├── tests/              # Test suite pytest (unit, integrasi, eval xlsx, chatbot)
│   ├── Dockerfile          # Kontainerisasi backend FastAPI
│   └── requirements.txt    # Dependensi pustaka Python
├── frontend/
│   ├── src/
│   │   ├── app/            # Rute antarmuka (dashboard, capture, workflow, trace, chat)
│   │   ├── components/     # Komponen UI (reconciliation strip, ledger table, drawer)
│   │   └── lib/            # Klien API HTTP dan utilitas format mata uang
│   ├── Dockerfile          # Kontainerisasi frontend Next.js
│   └── package.json        # Dependensi npm Next.js dan React
├── docker-compose.yml      # Orkestrasi multi-kontainer (Postgres, Backend, Frontend)
└── README.md               # Dokumentasi utama repositori ini
```

### Keputusan Desain Utama
1. **Daftar Tertutup 23 Kategori Pembukuan**: Sistem menerapkan enum tertutup yang terdiri dari 23 kategori baku dengan kelompok akuntansi yang jelas:
   - *Pendapatan (revenue)*: Pendapatan Usaha (Penjualan Produk), Pendapatan Usaha (Penjualan Lainnya), Pendapatan Usaha (Workshop).
   - *Harga Pokok Penjualan (cogs)*: Bahan Baku.
   - *Beban Operasional (opex)*: Biaya-Gaji Karyawan, Biaya-Konsumsi, Biaya-Perlengkapan Kantor dan Administrasi, Biaya-Transportasi, Biaya-Ongkir, Biaya-Perbaikan Bangunan, Biaya-Operasional, Biaya-Marketing, Biaya-Pelatihan, Biaya-R&D, Biaya-Sosial.
   - *Pendapatan & Biaya Lain (other_income / other_expense)*: Pendapatan Bunga, Biaya Admin Bank, Biaya Admin Flip.
   - *Pajak (tax)*: Pajak.
   - *Non-PnL (di luar laba rugi)*: Pembelian Aset (*capex*), Modal dan Prive (*equity*), Transfer Antar Rekening (*transfer*), Lain-lain (*unknown*).
2. **Invarian Saldo sebagai Pintu Gerbang Keras**: Rumus `saldo_awal +/- mutasi = saldo_akhir` diverifikasi pada setiap baris. Jika terdeteksi selisih matematis, sistem langsung menghentikan proses (*stop the run*) dan mencatat temuan anomali, alih-alih melakukan koreksi sepihak.
3. **Penyimpanan Tunggal**: Seluruh entitas data (buku besar, antrean reviu, jejak tracing, dan vektor embeddings) disimpan dalam satu basis data PostgreSQL 16 dengan ekstensi `pgvector`.

---

## 4. Prasyarat dan Dependensi

### Kebutuhan Perangkat Keras dan Sistem Operasi
- **Sistem Operasi**: Linux (Ubuntu 22.04+ direkomendasikan), macOS (Apple Silicon atau Intel), atau Windows 11 dengan WSL2 / PowerShell.
- **CPU & RAM**: Minimal 4 Cores CPU, RAM 8 GB (disarankan 16 GB jika menjalankan model embeddings Ollama lokal secara bersamaan).
- **Ruang Disk**: Minimal 10 GB ruang kosong untuk citra Docker, volume basis data, dan berkas data evaluasi.

### Kebutuhan Perangkat Lunak
- **Docker Engine**: Versi 24.0.0 atau lebih baru.
- **Docker Compose**: Versi 2.20.0 atau lebih baru.
- **Python** (untuk instalasi manual tanpa Docker): Versi 3.11 atau 3.12.
- **Node.js & npm** (untuk instalasi manual tanpa Docker): Node.js v20.x atau v22.x LTS dan npm v10.x.

### Layanan Eksternal dan Kunci API
Untuk mengaktifkan seluruh fitur penalaran AI dan observabilitas, siapkan kunci API berikut:
1. **DeepSeek API Key**: Digunakan untuk ekstraksi penglihatan struk nota fisik dan pembentukan narasi ramah pengguna.
2. **Jev / Typesafe API Key** (Opsional, fallback otomatis tersedia): Digunakan untuk klasifikasi maksud (*intent*) berprobabilitas tinggi.
3. **Ollama / OpenAI Embeddings API Key**: Untuk embedding teks SOP akuntansi. Jika tidak tersedia, sistem otomatis menggunakan `HashingEmbedder` deterministik lokal.
4. **Phoenix / Arize Tracing** (Opsional): Untuk observabilitas jejak eksekusi run.

### Variabel Lingkungan (.env)
Buat berkas `.env` di folder root repositori atau sesuaikan pada lingkungan kerja:

```bash
# Basis Data
DATABASE_URL=postgresql+asyncpg://lokality:lokality@127.0.0.1:5433/lokality
SECRET_KEY=ganti_dengan_kunci_rahasia_acak_minimal_32_karakter_produksi

# Konfigurasi Lingkungan
ENVIRONMENT=development
HOST=0.0.0.0
PORT=8000

# Layanan AI Utama (DeepSeek)
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
DEEPSEEK_MODEL=deepseek-v4.1-flash

# Layanan Penilaian (Jev Runtime / Clef)
JEV_API_KEY=
JEV_URL=https://api.typesafe.ai/v1/systemone
JEV_MODEL=jev-1.14.0

# Model Embeddings (Ollama Lokal / API Eksternal)
OLLAMA_BASE_URL=http://127.0.0.1:11434
EMBED_MODEL=bge-m3
EMBED_DIM=1024

# Otentikasi & Batasan Token Chatbot
CTB_AUTH_DISABLED=0
CTB_CHAT_DAILY_TOKENS=100000
CTB_CHAT_WEEKLY_TOKENS=600000

# Observabilitas Phoenix (Opsional)
PHOENIX_ENDPOINT=
PHOENIX_PROJECT=close-the-books
```

---

## 5. Panduan Instalasi dan Pengaturan

### Metode A: Menggunakan Docker Compose (Direkomendasikan)

Metode tercepat dan paling bersih untuk menjalankan seluruh sistem secara terisolasi.

1. **Klon Repositori**:
   ```bash
   git clone https://github.com/your-org/g6-project.git
   cd g6-project
   ```

2. **Siapkan Berkas Lingkungan**:
   Salin contoh konfigurasi lingkungan:
   ```bash
   cp .env.example .env
   # Edit variabel penting seperti DEEPSEEK_API_KEY jika ingin fitur AI aktif
   ```

3. **Jalankan Kontainer**:
   ```bash
   docker compose up --build -d
   ```
   Layanan yang akan aktif:
   - Basis data PostgreSQL + pgvector: `127.0.0.1:5433`
   - Backend FastAPI API: `127.0.0.1:8000`
   - Frontend Next.js: `127.0.0.1:3000`

4. **Inisialisasi Akun Pengguna Awal**:
   Masuk ke dalam kontainer backend untuk membuat akun reviewer:
   ```bash
   docker compose exec backend python scripts/create_user.py --email admin@lokality.id --role reviewer
   ```
   Masukkan kata sandi minimal 8 karakter saat diminta.

---

### Metode B: Pengaturan Manual Lingkungan Pengembangan (*Local Dev*)

Gunakan metode ini jika Anda ingin melakukan *debugging* aktif pada kode sumber Python atau Next.js.

#### 1. Persiapan Basis Data PostgreSQL
Pastikan layanan PostgreSQL 16 dengan ekstensi `pgvector` aktif secara lokal, atau jalankan hanya layanan basis data dari Docker:
```bash
docker compose up -d db
```

#### 2. Pengaturan Backend (Python FastAPI)
Buka terminal dan navigasikan ke direktori backend:
```bash
cd backend

# Buat virtual environment
python -m venv .venv

# Aktifkan virtual environment
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

# Pasang dependensi
pip install -r requirements.txt

# Jalankan migrasi basis data
alembic upgrade head

# Buat pengguna awal
python scripts/create_user.py --email reviewer@lokality.id --role reviewer

# Jalankan generator data sintetis evaluasi Excel
python -m app.eval.xlsx_fixtures

# Jalankan server backend FastAPI
uvicorn app.main:app --reload --port 8000
```

#### 3. Pengaturan Frontend (Next.js)
Buka terminal baru dan navigasikan ke direktori frontend:
```bash
cd frontend

# Pasang paket dependensi
npm install

# Verifikasi typecheck dan build
npm run typecheck
npm run build

# Jalankan server pengembangan
npm run dev
```
Aplikasi frontend akan dapat diakses melalui peramban di `http://localhost:3000`.

---

## 6. Cara Menjalankan dan Memverifikasi

### Verifikasi Titik Akhir API (*Health Check*)
Setelah backend berjalan, periksa kesehatan sistem:

- **Health Check Umum**:
  ```bash
  curl -X GET http://127.0.0.1:8000/api/health
  ```
  Respons yang diharapkan:
  ```json
  {"status": "ok", "environment": "development"}
  ```

- **Verifikasi Sesi Pengguna**:
  ```bash
  curl -X GET http://127.0.0.1:8000/api/auth/me
  ```

### Menjalankan Seluruh Rangkaian Pengujian (*Test Suite*)

Untuk memastikan tidak ada regresi logika pada modul penyerapan, buku besar, dan chatbot, jalankan perintah pengujian berikut:

1. **Pengujian Parser & Unit Backend**:
   ```bash
   cd backend
   pytest tests/test_parsing.py tests/test_pnl.py -v
   ```

2. **Pengujian Khusus Evaluasi Excel Sintetis**:
   ```bash
   pytest tests/eval/test_eval_xlsx.py tests/eval/test_eval_suite.py -v
   ```

3. **Verifikasi Linter dan Pemeriksaan Tipe Data Backend**:
   ```bash
   ruff check .
   mypy app
   ```

4. **Verifikasi Tipe Data dan Build Frontend**:
   ```bash
   cd frontend
   npm run typecheck && npm run build
   ```

---

## 7. Evaluasi dan Guardrails AI

### Metodologi Evaluasi
Untuk memastikan sistem asisten keuangan aman digunakan pada lingkungan riil, sistem evaluasi menguji 4 metrik kuantitatif:
1. **Faithfulness (Kejujuran Fakta)**: Mengukur apakah seluruh klaim faktual dalam respons model didukung penuh oleh konteks dokumen SOP atau data kueri basis data (skala 0.0 hingga 1.0).
2. **Answer Relevancy (Relevansi Jawaban)**: Mengukur ketepatan jawaban terhadap pertanyaan spesifik yang diajukan pengguna tanpa memberikan informasi yang melenceng.
3. **Hallucination (Tingkat Halusinasi)**: Mengukur rasio klaim yang tidak berdasar atau angka liar yang dimunculkan model. Target skor: mendekati 0.0 (bersih).
4. **Completeness (Kelengkapan)**: Mengukur apakah poin-poin kunci (*key points*) yang diharapkan pada skenario berhasil disampaikan secara lengkap.
5. **Intent Accuracy (Akurasi Niat)**: Persentase ketepatan sistem dalam memilah niat pesan (`hitung`, `cari`, `catat`, atau `honest_refusal`).

### Dataset Emas (*Golden Dataset*)
Berkas evaluasi baku tersimpan di `backend/app/eval/golden_dataset.json` memuat 16 skenario komprehensif:
- Skenario **Hitung**: Kueri laba rugi bulanan, total biaya bahan baku, daftar pengeluaran terbesar, kueri rekening Bank Nusantara, dan pencarian transaksi uraian spesifik.
- Skenario **Cari**: Aturan kategori biaya administrasi bank, 6 jenis selisih rekonsiliasi SOP, konvensi pembalikan DEBET/KREDIT, dan perlakuan transfer internal non-PnL.
- Skenario **Catat**: Pencatatan pengeluaran valid baru, deteksi transaksi duplikat terhadap rekaman yang telah ada, dan penanganan permintaan catat tanpa nominal.
- Skenario **Honest Refusal (Penolakan Jujur)**: Penolakan sopan dan terukur atas pertanyaan di luar jangkauan data pembukuan, seperti jumlah stok fisik mie di gudang, margin keuntungan per bungkus (no per-SKU promise), periode masa depan yang belum tutup buku, serta kebijakan HR/cuti yang tidak tercantum dalam SOP keuangan.

### Menjalankan Runner Evaluasi
Eksekusi evaluasi baseline deterministik tanpa dependensi API eksternal (*offline mode*):
```bash
cd backend
python scripts/run_eval.py --no-llm
```
Laporan evaluasi dalam format JSON dan Markdown akan digenerasi secara otomatis di folder `data/eval/`.

### Guardrails dan Batasan Keamanan AI (*Safety Gates*)

```text
[ Pertanyaan Pengguna ]
           │
           ▼
┌──────────────────────────────────────────────┐
│ 1. Tool Gate & Parameter Whitelist           │
│ Hanya kueri SQL terdaftar yang dapat dipanggil│
└──────────────────────┬───────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────┐
│ 2. Confidence Gate (Jev & DeepSeek)          │
│ Probabilitas < 0.8 dialihkan ke Review Queue │
└──────────────────────┬───────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────┐
│ 3. Number Gate (Koreksi Otomatis Angka)      │
│ Angka pada respons diverifikasi ke JSON kueri│
│ Jika ditemukan angka liar -> Fallback template│
└──────────────────────┬───────────────────────┘
                       │
                       ▼
[ Jawaban Terverifikasi & Rujukan Dokumen ]
```

1. **Number Gate (Gerbang Angka Deterministik)**:
   Setiap nominal yang tertulis pada teks jawaban diverifikasi silang terhadap angka yang ada pada hasil kueri database. Jika model bahasa menyebutkan angka yang tidak ada di fakta kueri, sistem menolak jawaban tersebut dan secara otomatis beralih ke *template answer* deterministik yang dihasilkan dari kode Python.
2. **Confidence Gate (Gerbang Keyakinan)**:
   Setiap transaksi yang diklasifikasikan oleh modul AI memiliki skor keyakinan (*confidence*). Transaksi dengan skor di bawah ambang batas (default: 0.80) secara otomatis dimasukkan ke dalam antrean reviu manusia (*Review Queue*) dan tidak langsung dimasukkan ke buku besar resmi.
3. **Tool Gate & Query Whitelist**:
   Model bahasa tidak memiliki akses bebas untuk mengeksekusi sembarang perintah SQL. Model hanya dapat memilih `query_id` yang telah terdaftar (`laba_rugi`, `total_per_kategori`, `pengeluaran_terbesar`, `total_per_rekening`, `cari_transaksi`) dengan parameter yang divalidasi ketat.
4. **Pembatasan Kuota Penggunaan (Rate & Token Limits)**:
   Sistem membatasi konsumsi token obrolan harian (`CTB_CHAT_DAILY_TOKENS=100000`) dan mingguan (`CTB_CHAT_WEEKLY_TOKENS=600000`) untuk mencegah lonjakan biaya komputasi yang tidak terkendali.

---

## 8. Panduan Deployment

### Rekomendasi Deployment Produksi

Arsitektur produksi yang direkomendasikan mengandalkan kontainer Docker pada server virtual (*Virtual Private Server*) yang dipadukan dengan Cloudflare Tunnel untuk keamanan optimal tanpa membuka port terbuka ke internet publik.

```text
[ Peramban Pengguna ]
          │
          │ (HTTPS Terenkripsi)
          ▼
┌──────────────────────────────────────────────────────────┐
│ Cloudflare Edge Network (WAF, DDoS Protection, SSL)     │
└─────────────────────────┬────────────────────────────────┘
                          │
                          │ (Teredo/Zero-Trust Tunnel)
                          ▼
┌──────────────────────────────────────────────────────────┐
│ Server Produksi (Port 80/443 Tidak Dibuka ke Publik)     │
│                                                          │
│  ┌──────────────────────┐      ┌──────────────────────┐  │
│  │   Frontend Next.js   │◄────►│  Backend API FastAPI │  │
│  │   (127.0.0.1:3000)   │      │   (127.0.0.1:8000)   │  │
│  └──────────────────────┘      └──────────┬───────────┘  │
│                                           │              │
│                                           ▼              │
│                                ┌──────────────────────┐  │
│                                │ PostgreSQL 16 + pgv  │  │
│                                │   (127.0.0.1:5433)   │  │
│                                └──────────────────────┘  │
└──────────────────────────────────────────────────────────┘
```

1. **Docker Compose Production**:
   Jalankan kontainer dengan variabel `ENVIRONMENT=production` dan pastikan `SECRET_KEY` telah diperbarui dengan kunci acak yang aman. Seluruh port layanan (`5433`, `8000`, `3000`) diikat secara lokal ke `127.0.0.1` (*localhost binding*).
2. **Cloudflare Tunnel (cloudflared)**:
   Pasang agen `cloudflared` pada server:
   ```bash
   cloudflared tunnel create lokality-production
   ```
   Arahkan rute domain aplikasi ke `http://127.0.0.1:3000` (Frontend) dan `/api/*` ke `http://127.0.0.1:8000` (Backend). Hal ini meniadakan perlunya membuka port firewall publik pada VPS.

### Catatan Deployment Google Cloud Platform (GCP)
Bila ingin menerapkan solusi ini pada infrastruktur cloud Google Cloud Platform:
- **Cloud Run (Serverless)**: Backend FastAPI dan Frontend Next.js dapat dikemas sebagai dua layanan Cloud Run terpisah. Tentukan variabel koneksi Cloud SQL melalui konektor Unix Socket (`/cloudsql/PROJECT-ID:REGION:INSTANCE-NAME`).
- **Cloud SQL for PostgreSQL**: Gunakan instance Cloud SQL PostgreSQL versi 16 dengan ekstensi `pgvector` diaktifkan (`CREATE EXTENSION vector;`).
- **Secret Manager**: Simpan seluruh kredensial API dan kunci rahasia pada GCP Secret Manager dan injeksikan ke dalam layanan Cloud Run sebagai variabel lingkungan saat runtime.

---

## 9. CLI, Skrip, dan Otomasi

Seluruh skrip otomasi dan CLI pembantu terletak di direktori `backend/scripts/`:

### 1. Ingestion Dokumen (`run_ingest.py`)
Memproses penyerapan berkas spreadsheet atau mutasi secara langsung:
```bash
python scripts/run_ingest.py path/ke/folder_dokumen/ --period 2026-01
```
Opsi pendukung:
- `--ocr`: Mengaktifkan pembacaan teks nota dan mutasi pindaian.
- `--resume RUN_ID`: Melanjutkan proses yang terhenti dari checkpoint terakhir.

### 2. Tutup Buku Bulanan (`run_closing.py`)
Menjalankan alur rekonsiliasi dan pembukuan laba rugi:
```bash
python scripts/run_closing.py --period 2026-01
```
Opsi pendukung:
- `--auto-accept`: Menyetujui transaksi berkategori keyakinan rendah secara otomatis (tanpa menunggu reviu manual).
- `--answers FILE.json`: Melanjutkan run yang tertunda dengan memasukkan jawaban kategori hasil reviu manusia.

### 3. Evaluasi Model AI (`run_eval.py`)
Menjalankan evaluasi terhadap skenario uji golden dataset:
```bash
python scripts/run_eval.py --no-llm
```

### 4. Manajemen SOP Wiki (`wiki.py`)
Mengelola kompilasi SOP akuntansi dalam format Markdown:
```bash
# Kompilasi dokumen SOP PDF/Word menjadi wiki markdown terindeks
python scripts/wiki.py compile

# Memeriksa tautan mati atau struktur wiki yang rusak
python scripts/wiki.py lint

# Mengekspor berkas wiki ke folder tujuan
python scripts/wiki.py export --out-dir data/wiki_export
```

### 5. Pengelolaan Akun Pengguna (`create_user.py`)
Membuat akun baru atau menyetel ulang kata sandi pengguna:
```bash
python scripts/create_user.py --email steward@lokality.id --role data_steward
```

### 6. Generator Data Evaluasi Excel (`xlsx_fixtures.py`)
Menghasilkan 3 berkas Cash Report Excel sintetis dengan data deterministik:
```bash
python -m app.eval.xlsx_fixtures
```

---

## 10. Penghargaan dan Batasan

### Kerahasiaan Data (*Data Privacy & Boundaries*)
- **Data Rahasia dan Terbatas**: Seluruh data riil keuangan operasional PT Lokal Komoditi Indonesia bersifat rahasia dan hanya digunakan dalam batasan program pembelajaran internal.
- **Data Sintetis Fiktif**: Berkas uji dan data yang disertakan pada repositori ini (seperti `Cash Report Bank Nusantara`, `Cash Report Bank Swadaya`, dan entri evaluasi) merupakan data sintetis fiktif yang dirancang menyerupai struktur aslinya tanpa memuat nama orang, nomor rekening riil, atau data rahasia perusahaan.
- **Keamanan Privasi LLM**: Teks mentah rekening koran dan identitas rahasia tidak pernah dikirim ke penyedia model pihak ketiga. Hanya teks pertanyaan pengguna dan agregat angka terfilter yang diproses oleh API model bahasa.

### Atribusi Model dan Kerangka Kerja
- **DeepSeek**: Model bahasa dan visi penalaran ringkas berkinerja tinggi.
- **Jev Runtime / Clef**: Sistem evaluasi dan penilaian terstruktur strictly-typed.
- **LangGraph**: Kerangka orkestrasi alur kerja multi-node berstatus (*stateful graph*).
- **Phoenix (Arize AI)**: Platform penelusuran dan observabilitas AI generatif sesuai standar semantic conventions OpenTelemetry.

---

*Dikembangkan oleh Group 6 (Solusi Close-the-Books) untuk PT Lokal Komoditi Indonesia.*
