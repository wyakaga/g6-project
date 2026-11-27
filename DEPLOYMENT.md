# Panduan Deployment Cloud: Ledger Lokality (Full Vercel + Neon.tech)

Dokumen ini adalah panduan resmi deployment untuk **Ledger Lokality** (`g6-project`) menggunakan kombinasi **100% Gratis Selamanya ($0, tanpa kartu kredit)**:
- **Full Vercel**: Frontend (Next.js 15+) dan Backend (FastAPI Python 3.12 Serverless) disajikan dalam satu project Vercel terpadu.
- **Neon.tech**: Serverless PostgreSQL 16 + ekstensi `pgvector` di Region Singapore.

---

## 1. Arsitektur Deployment (Unified Vercel Monorepo)

Dengan menyatukan Frontend dan Backend di dalam satu project Vercel (`vercel.json`), sistem berjalan di bawah **satu domain yang sama**:

```mermaid
flowchart LR
    Client([User Web Browser])
    
    subgraph VercelApp["Vercel Project (100% Gratis Selamanya)"]
        Router{"vercel.json Rewrites"}
        Frontend["Next.js 15 Frontend\n(Pages: /dasbor, /login, /review, /chat)\n⚡ Global Edge CDN (0s Cold Start)"]
        Backend["FastAPI Python 3.12 Serverless\n(api/index.py -> backend/app/main.py)\n/api/* & /health"]
    end
    
    subgraph CloudDB["Neon.tech (AWS Singapore ap-southeast-1)"]
        NeonDB[("neondb (PostgreSQL 16)\n+ Extension: pgvector\nSchema: public (25 Tables)")]
    end

    subgraph AIServices["External AI & Models"]
        DeepSeek["DeepSeek V4.1 Flash\n(Language & Vision)"]
        Jev["Jev 1.14 / Clef\n(Typed Judgment)"]
    end

    Client -->|HTTPS Satu Domain| Router
    Router -->|Path / atau halaman| Frontend
    Router -->|Path /api/* atau /health| Backend
    Frontend -.->|Relative Fetch /api/... (Bebas CORS)| Backend
    Backend -->|TLS / SSL Encrypted| NeonDB
    Backend -->|HTTPS Bearer| DeepSeek
    Backend -->|HTTPS API| Jev
```

### Keunggulan Arsitektur Full Vercel:
1. **100% Gratis Selamanya**: Bebas tagihan, tidak membutuhkan kartu kredit.
2. **Nol Masalah CORS**: Frontend memanggil API secara relatif (`/api/v1/...`). Karena domain sama, tidak ada pemblokiran *cross-origin*.
3. **Session Cookies Alami**: Cookie login `ctb_session` diperlakukan sebagai *first-party cookie*, aman dari pemblokiran browser.
4. **Instan & Tanpa Cold Start UI**: Halaman web dimuat dari Edge CDN Vercel dalam hitungan milidetik.

---

## 2. Parameter Infrastruktur

| Komponen | Provider | Rincian | Biaya |
|---|---|---|---|
| **Frontend & Backend** | Vercel | Next.js 15 + FastAPI Serverless (`vercel.json`) | **Gratis ($0)** |
| **Database** | Neon.tech | PostgreSQL 16 + pgvector (AWS Singapore) | **Gratis ($0)** |
| **Blueprint IaC** | `vercel.json` | Konfigurasi routing monorepo & serverless Python | - |

---

## 3. Langkah Demi Langkah Deployment

### Tahap 1: Setup & Migrasi Database di Neon.tech

1. Buka [Neon Console](https://console.neon.tech/) dan buat database baru:
   - **Database Name**: `neondb`
   - **Region**: `ap-southeast-1` (Singapore)
   - **Postgres Version**: `16`
2. Salin connection string dari Neon Dashboard:
   ```text
   postgresql://neondb_owner:PASSWORD@ep-xyz-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require
   ```
3. Eksekusi skrip migrasi terpadu dari terminal lokal Anda:
   ```bash
   python backend/scripts/migrate_neon.py "postgresql://neondb_owner:PASSWORD@ep-xyz-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"
   ```
4. Output skrip akan memverifikasi:
   - `[OK] Ekstensi pgvector aktif`
   - `[OK] Seluruh migrasi Alembic (0001 -> 0004) selesai dieksekusi`
   - `[OK] 25 tabel schema public terverifikasi lengkap`

---

### Tahap 2: Deployment ke Vercel (Hanya 2 Menit)

1. Buka [Vercel Dashboard](https://vercel.com/new).
2. Hubungkan akun GitHub Anda dan pilih repository **`g6-project`**.
3. Pada halaman **Configure Project**:
   - **Project Name**: `ledger-lokality` (atau nama pilihan Anda)
   - **Framework Preset**: Biarkan default (Vercel otomatis membaca `vercel.json`)
   - **Root Directory**: Biarkan `.` (Root repository)
4. Buka accordion **Environment Variables** dan masukkan variabel produksi berikut:

| Environment Variable | Nilai | Keterangan |
|---|---|---|
| `DATABASE_URL` | `postgresql://neondb_owner:...@ep-xyz.neon.tech/neondb?sslmode=require` | Connection string dari Neon |
| `CTB_UI_PASSWORD` | `PasswordReviewerAnda123!` | Password login ke antarmuka web |
| `SECRET_KEY` | *(String acak 32 karakter)* | Kunci penandatangan session token |
| `ENVIRONMENT` | `production` | Menandai runtime produksi |
| `DEEPSEEK_API_KEY` | *(Opsional)* | API Key DeepSeek jika menggunakan LLM |
| `JEV_API_KEY` | *(Opsional)* | API Key Jev jika menggunakan model judgment |

*(Catatan: Anda **TIDAK PERLU** mengisi `NEXT_PUBLIC_API_URL` atau `CORS_ORIGINS`, karena frontend dan backend berjalan di domain yang sama).*

5. Klik tombol **Deploy**. Vercel akan otomatis meng-compile Next.js dan mempersiapkan serverless function Python.

---

## 4. Checklist Verifikasi Pasca-Deploy

Setelah deployment selesai di Vercel:

1. **Uji Health Check API**:
   Buka URL aplikasi Anda di endpoint `/health`:
   ```bash
   curl -i https://your-project.vercel.app/health
   ```
   Ekspektasi: HTTP 200 OK
   ```json
   {"status":"ok","environment":"production"}
   ```

2. **Uji Frontend & Login**:
   - Buka `https://your-project.vercel.app/login`
   - Masukkan password reviewer yang Anda set di `CTB_UI_PASSWORD`.
   - Pastikan berhasil masuk ke halaman Dashboard (`/dasbor` atau `/dashboard`).

3. **Uji Fitur End-to-End**:
   - **Capture / Upload**: Coba unggah file transaksi.
   - **Workflow / Review Queue**: Buka antrean review transaksi dan periksa keterhubungan ke database Neon.
   - **Tanya Data**: Ajukan pertanyaan di chat analitis dan pastikan respons berbasis database Neon muncul dengan presisi.

---

## 5. Lampiran: Opsi Alternatif (Render Docker)
Jika di masa depan Anda membutuhkan container yang berjalan terus-menerus (*long-running background worker*) tanpa batasan durasi serverless, konfigurasi `render.yaml` dan `backend/Dockerfile` tetap tersedia dan siap digunakan di Render.com.
