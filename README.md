# GSMaP Daily Rainfall Crawler

Alat ini mengunduh data curah hujan harian untuk sejumlah stasiun hujan dari data satelit JAXA GSMaP v8, menggunakan Google Earth Engine. Hasilnya disimpan dalam file CSV dengan satu baris untuk setiap pengambilan data dan satu kolom untuk setiap stasiun. Alat ini bisa dibiarkan menyala dan akan mengambil data baru sesuai jadwal.

## Persiapan

1. Install Python 3.9 atau yang lebih baru (versi 3.12 sudah diuji).
2. Install paket yang dibutuhkan:
   ```bash
   pip install -r requirements.txt
   ```
3. Pastikan project Google Cloud kamu (yang ditulis di `settings.yaml`) sudah mengaktifkan Earth Engine API dan kamu punya akses ke project itu.
4. Saat pertama kali dijalankan, browser akan terbuka agar kamu bisa login ke Earth Engine. Setelah itu, login tersimpan di komputer kamu.

## Cara menjalankan

```bash
python crawler.py --once     # ambil data satu kali, lalu berhenti (cocok untuk mencoba)
python crawler.py            # terus berjalan dan ambil data setiap beberapa jam
```

Untuk menghentikan alat saat sedang berjalan, tekan `Ctrl+C`.

## Apa yang terjadi di setiap pengambilan data

1. Alat membaca `settings.yaml` dan `location.yaml` lagi, jadi kamu bisa mengubahnya tanpa perlu menjalankan ulang.
2. Alat mencari gambar satelit terbaru yang tersedia dan memakai tanggal gambar itu (dalam waktu UTC). Jika `days_to_fetch` lebih dari 1, hari-hari sebelumnya juga ikut diambil. Kamu bisa memakai tanggal hari ini dengan mengubah `date_mode` menjadi `today`.
3. Alat menjumlahkan curah hujan per jam untuk setiap hari agar mendapat total dalam mm, lalu membaca nilainya untuk semua stasiun sekaligus.
4. Hasilnya ditambahkan ke bagian paling bawah file CSV sebagai baris baru. Baris lama tidak pernah diubah atau dihapus, jadi setiap pengambilan data menambah baris baru, walaupun angkanya sama dengan sebelumnya.
5. Alat menunggu sesuai `interval_hours`, lalu mengulang. Jika pengambilan data gagal, alat mencoba lagi beberapa kali sebelum menunggu giliran berikutnya.

## File

| File | Fungsi |
|------|--------|
| `crawler.py` | Alat utamanya. Ini file yang dijalankan. |
| `settings.yaml` | Pengaturan yang bisa diubah: project, jenis curah hujan, waktu, percobaan ulang, lokasi file. |
| `location.yaml` | Daftar stasiun hujan beserta koordinatnya. |
| `requirements.txt` | Daftar paket Python yang dibutuhkan. |

## Pengaturan (`settings.yaml`)

| Pengaturan | Fungsi |
|------------|--------|
| `earth_engine.project` | ID project Google Cloud kamu. Jalankan ulang alat setelah mengubahnya. |
| `dataset.collection` | Data satelit yang dipakai. Bawaan: `JAXA/GPM_L3/GSMaP/v8/operational`. |
| `dataset.band` | Jenis curah hujan yang dipakai: `hourlyPrecipRateGC` (sudah disesuaikan dengan data pos hujan) atau `hourlyPrecipRate` (belum disesuaikan). |
| `dataset.scale_m` | Ukuran area yang dibaca di setiap stasiun, dalam meter. Bawaan: `11132`, yaitu ukuran asli data satelit. |
| `crawl.interval_hours` | Jeda antar pengambilan data, dalam jam. Boleh desimal, misalnya `0.5`. |
| `crawl.date_mode` | `latest_available` memakai tanggal gambar terbaru. `today` memakai tanggal UTC hari ini. |
| `crawl.latest_search_days` | Berapa hari ke belakang untuk mencari gambar terbaru. Bawaan: `14`. |
| `crawl.days_to_fetch` | Berapa hari yang diambil setiap kali. `1` hanya tanggal yang dipilih, `2` ditambah satu hari sebelumnya, dan seterusnya. |
| `crawl.nodata` | Angka yang ditulis jika stasiun tidak punya data. Bawaan: `-9999`. |
| `crawl.retry_attempts` | Berapa kali mencoba lagi setelah pengambilan data gagal. |
| `crawl.retry_wait_seconds` | Berapa detik menunggu di antara percobaan itu. |
| `paths.locations_file` | File daftar stasiun. Bawaan: `location.yaml`. |
| `paths.output_csv` | Tempat menyimpan hasil. Nama bawaannya memuat tanggal dan jam saat alat dijalankan, jadi setiap kali dijalankan dibuat file baru. |
| `paths.log_file` | Tempat menyimpan log. Bawaan: `output/crawler.log`. |

## Stasiun (`location.yaml`)

```yaml
stations:
  Bagong: {lon: 111.707, lat: -8.040}
  Bendo: {lon: 111.756, lat: -8.099}
```

- Nama setiap stasiun harus berbeda. Nama itu menjadi nama kolom di CSV, jadi pakai garis bawah (`_`) sebagai pengganti spasi.
- Koordinat memakai derajat desimal. Tulis bujur sebagai `lon` dan lintang sebagai `lat`.
- Untuk menambah stasiun, tambahkan satu baris baru. Untuk menghapus, hapus barisnya. Kolom lamanya tetap ada di CSV, jadi riwayatnya tidak hilang.

## Hasil (output)

Setiap kali alat dijalankan, dibuat file CSV baru dengan nama berisi tanggal dan jam mulai, misalnya `output/gsmap_daily_20261208_114711.csv`. Setiap pengambilan data selama proses itu menambah baris di file yang sama. Jika alat dijalankan lagi, file baru dibuat.

| crawled_at | date | hours_available | Bagong | Bendo | ... |
|------------|------|-----------------|--------|-------|-----|
| 2026-12-08 11:51:54 | 2026-12-07 | 4 | 0 | 0 | ... |
| 2026-12-08 11:52:30 | 2026-12-07 | 4 | 0 | 0 | ... |

- `crawled_at` adalah waktu pengambilan data, menurut jam lokal komputer kamu.
- `date` adalah hari yang dimiliki curah hujan itu, dalam waktu UTC.
- Nilai curah hujan dalam mm per hari.
- `hours_available` adalah jumlah jam data satelit yang ditemukan untuk tanggal itu. Hari terbaru biasanya belum lengkap, dan data yang sudah disesuaikan dengan pos hujan bisa datang lebih lambat daripada data yang belum disesuaikan. Periksa angka ini sebelum menganggap total hari terbaru sudah final.
- `-9999` berarti tidak ada data untuk stasiun itu.