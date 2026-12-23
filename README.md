# GSMaP Daily Rainfall Crawler

Alat ini mengunduh data curah hujan harian untuk sejumlah stasiun hujan dari data satelit JAXA GSMaP v8, menggunakan Google Earth Engine. Hasilnya disimpan dalam file CSV dengan satu baris untuk setiap pengambilan data dan satu kolom untuk setiap stasiun. Alat ini bisa dibiarkan menyala dan akan mengambil data baru sesuai jadwal.

## Persiapan

1. Pasang Python 3.12 atau yang lebih baru (versi 3.12 sudah diuji).
2. Pasang paket yang dibutuhkan:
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
2. Alat mencari data satelit terbaru yang tersedia dan memakai tanggal gambar itu (dalam waktu UTC). Jika `days_to_fetch` lebih dari 1, hari-hari sebelumnya juga ikut diambil. Kamu bisa memakai tanggal hari ini dengan mengubah `date_mode` menjadi `today`.
3. Alat menjumlahkan curah hujan per jam untuk setiap hari agar mendapat total dalam mm, lalu membaca nilainya untuk semua stasiun sekaligus.
4. Hasilnya ditambahkan ke bagian paling bawah file CSV sebagai baris baru. Baris lama tidak pernah diubah atau dihapus, jadi setiap pengambilan data menambah baris baru, walaupun angkanya sama dengan sebelumnya.
5. Alat menunggu sesuai `interval_hours`, lalu mengulang. Jika pengambilan data gagal, alat mencoba lagi beberapa kali sebelum menunggu giliran berikutnya.

## Koreksi hujan

Hujan dari satelit sering jauh berbeda dari yang diukur pos hujan. Alat ini memakai persamaan yang sudah dibuat untuk mengkoreksi setiap data satelit.

Untuk setiap stasiun dan tanggal:

1. Jika nilai satelit lebih kecil dari `no_rain_below_mm` (bawaan 0,1 mm), nilai koreksinya 0.
2. Alat mencari kategori memakai **nilai satelit** dan batas di `categories.yaml`.
3. Nilai satelit dimasukkan ke persamaan stasiun untuk kategori tersebut. Hasil negatif menjadi 0.
4. Jika tidak ada persamaan untuk kategori itu ("Tidak ada" di file Excel), atau hasilnya lebih besar dari `max_corrected_mm` (bawaan 300), nilai satelit dipertahankan. 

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

Jika koreksi aktif, file kedua disimpan di sebelahnya, misalnya `output/gsmap_daily_corrected_20261208_114711.csv`. Kolom dan barisnya sama (termasuk `crawled_at`), tetapi nilai stasiunnya sudah dikoreksi. Ada satu kolom tambahan di paling kanan, `uncorrected_stations`, yang berisi daftar stasiun yang nilai satelitnya dipertahankan.