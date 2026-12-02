# Kantor Klip 🎬

Kantor AI untuk channel **Momen Streamer Sub Indo**. Tiga agen bekerja, dan kerjanya terlihat sebagai karakter 3D.

| Agen | Tugas | Jalan di |
|---|---|---|
| **Bayu** (Radar) | Cek VOD baru dari `streamer.json` tiap jam, masukkan ke `antrean.json` | GitHub Actions (otomatis) |
| **Rani** (Radar) | Scan video Trending YouTube Indonesia tiap pagi: topik gaming yang naik, dan **otomatis menambah** streamer trending ke `streamer.json` (maks 2/hari, 15 total; tanpa channel esports/resmi/klip, hanya bahasa Indonesia/Inggris; ditandai `"sumber": "rani"`, format layar penuh: gaming916 untuk game, face916 untuk lainnya) | GitHub Actions (otomatis) |
| **Klara** (Ruang Klip) | Pilih momen, potong, caption 9:16 pakai mesin [Klipku](https://github.com/creative273/klipku) | Google Colab (tekan ▶️) |
| **Sinta** (Sub Indo) | Terjemahkan caption & judul ke bahasa Indonesia | Google Colab |
| **Uploader** | Upload klip dari Drive ke YouTube sebagai **privat** (judul, caption, hashtag, sumber) | Google Colab (Langkah 4) |

Semua agen menulis laporan ke `laporan.json`. Kantor 3D membacanya tiap menit.

## Alamat

- **Kantor 3D:** https://mbokku343.github.io/kantor-klip/ (Safari → Bagikan → *Tambahkan ke Layar Utama*)
- **Notebook Colab:** https://colab.research.google.com/github/mbokku343/kantor-klip/blob/main/kantor/Kantor_Klip.ipynb

## Buka kantor (pakai kuota Claude)

Jalankan tugas terjadwal **Buka Kantor Klip** di Claude (atau bilang "buka kantor" ke Claude). Claude akan:
1. membangunkan Bayu untuk cek VOD terbaru,
2. menyiapkan paket upload tiap VOD di antrean (3 opsi judul, caption, hashtag, kategori rasa, dan fokus momen untuk Klipku) → `PAKET.md`,
3. memperbarui laporan sehingga kantor 3D ikut bergerak.

Lalu buka Colab → **Langkah 2** untuk memotong. Klipku otomatis memakai "fokus momen" dari paket.

## Buka Kantor Lembur (riset tren, pakai kuota Claude)

Bilang **"Buka Kantor Lembur"** ke Claude (atau jalankan tugas terjadwal *Buka Kantor Lembur*). Rani riset web lebih dalam: streamer & momen viral, event/rilis game yang akan datang, niche yang belum banyak clipper-nya → `TREN.md` dan Mission Board.

## Pengaturan sekali saja

1. **Nyalakan GitHub Pages:** Settings → Pages → *Source: Deploy from a branch* → Branch `main`, folder `/ (root)` → Save.
2. **Token GitHub untuk Colab:** Settings akun (bukan repo) → Developer settings → Personal access tokens → *Fine-grained tokens* → Generate new token.
   - Repository access: *Only select repositories* → `kantor-klip`
   - Permissions → Repository → **Contents: Read and write**
   - Salin token, simpan di Colab Secrets sebagai `GITHUB_TOKEN`.
3. **Colab Secrets:** `GROQ_API_KEY` dan `GITHUB_TOKEN`, nyalakan *Notebook access*.
4. **API key YouTube untuk Rani:** Google Cloud (proyek yang sama) → APIs & Services → Credentials → Create credentials → API key (batasi ke YouTube Data API v3). Simpan di repo GitHub: Settings → Secrets and variables → Actions → New repository secret, nama `YT_API_KEY`.
5. **Cek Bayu:** tab Actions → *Pemantau (Bayu)* → *Run workflow*. Setelah itu ia jalan sendiri tiap jam.

## Upload YouTube (Langkah 4)

Video yang diupload lewat API oleh proyek yang belum diaudit YouTube selalu **privat**. Ubah klip pilihanmu ke Publik/Terjadwal di YouTube Studio.
Pengaturan sekali: proyek Google Cloud → aktifkan *YouTube Data API v3* → layar persetujuan OAuth (External, lalu Publish app) → buat OAuth client jenis *TVs and Limited Input devices* → simpan Client ID & secret di Colab Secrets sebagai `YT_CLIENT_ID` dan `YT_CLIENT_SECRET`. Login pertama lewat google.com/device; token tersimpan di Drive (`KantorKlip/.yt_token.json`, jangan dibagikan).

## Mengubah daftar streamer

Edit `streamer.json` langsung di GitHub (ikon pensil):

```json
{ "nama": "IShowSpeed", "handle": "IShowSpeed", "format": "face916" }
```

- `handle` = nama setelah `@` di link channel YouTube.
- `format`: `face916` (IRL/ngobrol) atau `gaming916` (main game).
- `prioritas`: `true` supaya VOD streamer ini selalu dipotong & diupload duluan (saat ini: Windah Basudara).
- `bahasa`: `id` kalau streamer-nya ngomong bahasa Indonesia (tidak diterjemahkan), `en` kalau bahasa Inggris (diterjemahkan ke sub Indo).
- Opsional: `"kata_kunci": ["live", "stream"]` supaya hanya video berjudul itu yang diambil; `"aktif": false` untuk menonaktifkan.

Kalau Bayu menulis "channel tidak ditemukan" di Mission Board, berarti `handle`-nya salah.

## Isi repo

- `index.html`, `assets/`, ikon & `manifest.webmanifest`: kantor 3D hasil build (dari `kantor3d/`)
- `laporan.json`: laporan agen (dibaca kantor 3D)
- `antrean.json`: VOD yang ditemukan Bayu
- `pantau/pantau.py` + `.github/workflows/pantau.yml`: agen Bayu
- `kantor/kantor_klip.py`, `kantor/Kantor_Klip.ipynb`: mesin Klara & Sinta untuk Colab
- `kantor3d/`: kode sumber kantor 3D (React + Three.js)

## Kredit & lisensi

Kantor 3D dibuat dari template oleh Maliki Saputra (@malikisaputra) — https://malikisaputra.biz.id, dengan Lisensi Nonkomersial Maliki Studio (lihat `kantor3d/LICENSE`): boleh untuk usaha sendiri, dilarang dijual, kredit wajib dipertahankan.
Mesin pemotong memakai Klipku (creative273/klipku).
