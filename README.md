# Aji Screener Saham BEI

Dashboard riset saham Indonesia berbasis multi-factor scoring. Sistem menggabungkan data harga harian, indikator teknikal, ringkasan fundamental, estimasi valuasi, dan beberapa flag risiko.

## Fitur

### Analisis teknikal
- EMA 20, 50, 200
- RSI 14 dengan smoothing Wilder
- MACD 12/26/9
- Bollinger Bands 20, 2
- ADX, +DI, -DI
- Stochastic 14
- Chaikin Money Flow (CMF)
- OBV trend sederhana
- ATR, ATR%, volatilitas tahunan
- Return 1 hari, 1 bulan, 3 bulan dan relative strength 1 bulan terhadap IHSG
- Support/resistance 20 dan 60 sesi, target TP1/TP2, stop-loss berbasis ATR dan swing support, serta risk/reward
- Deteksi indikasi akumulasi/distribusi memakai CMF, OBV, Accumulation/Distribution Line, perubahan aliran volume, dan konfirmasi harga
- Skor aliran dana dan label AKUMULASI / DISTRIBUSI / NETRAL; ini proksi volume-harga, bukan data transaksi bandar atau institusi
- Candlestick historis untuk chart

### Fundamental dan valuasi
- PER, forward PER, PBV, EPS, BVPS
- ROE, ROA, margin laba, margin operasi
- Pertumbuhan pendapatan dan laba (bila provider menyediakan)
- Debt/equity, current ratio, dividend yield
- Estimasi nilai wajar Graham, PER 15x, dan PBV berbasis ROE
- Harga wajar gabungan menggunakan median metode yang tersedia
- Margin of Safety (MoS)

### Skoring dan risiko
- Skor teknikal, fundamental, valuasi dan risiko terpisah
- Skor akhir berbobot: teknikal 35%, fundamental 30%, valuasi 25%, risiko 10%
- Flag risiko volatilitas, ATR, utang, likuiditas, margin laba, dan risk/reward
- Kategori STRONG BUY, BUY, HOLD / WATCH, AVOID

### Dashboard
- Pencarian ticker/nama, filter sinyal dan sektor
- Filter diskon, oversold, tren EMA, CMF positif dan growth
- Batas skor minimum dan batas risiko
- Filter indikasi akumulasi dan distribusi
- Detail level support/resistance, TP1/TP2, stop-loss, serta metrik OBV/A-D
- Urutkan skor, MoS, perubahan harian, RSI, risiko, dan rasio volume
- Detail fundamental/teknikal, chart candlestick, watchlist browser lokal
- Ekspor hasil filter ke CSV

## Menjalankan secara lokal

Python 3.11 direkomendasikan.

```bash
python -m pip install -r requirements.txt
python screener_ai.py
```

File `data_screener.json` akan dibuat/ditimpa. Sajikan folder ini melalui static web server, misalnya:

```bash
python -m http.server 8000
```

Lalu buka `http://localhost:8000`.

## Pembaruan otomatis

GitHub Actions menjalankan pembaruan data pada hari kerja pukul **08.55, 09.30, 14.00, dan 16.30 WIB**. Jadwal dikonversi ke UTC pada workflow. Saat halaman aplikasi dibuka, browser langsung mengambil file data terbaru yang tersedia tanpa perlu mengunduh ulang aplikasi; halaman juga memeriksa pembaruan berkala selama tetap terbuka. Jadwal GitHub Actions dapat sedikit terlambat karena antrean layanan GitHub, dan hari libur bursa tidak otomatis dikenali oleh jadwal cron.

## Batasan penting

- Label “AI” adalah skor kuantitatif berbasis aturan, bukan model machine learning yang dilatih atau sistem prediksi harga.
- Data yfinance/Yahoo Finance dapat terlambat, tidak lengkap, salah klasifikasi, atau tidak tersedia untuk sebagian emiten BEI. Jangan menganggap data kosong sebagai nilai fundamental nol yang benar.
- Rumus Graham, PER 15x dan PBV berbasis ROE adalah pendekatan kasar. Tidak cocok diterapkan seragam pada bank, asuransi, komoditas siklikal, emiten rugi, holding, dan perusahaan dengan laba tidak berulang.
- Target/stop ATR bersifat indikatif, bukan order otomatis atau jaminan eksekusi. Harga saham BEI memiliki fraksi harga, auto-rejection, suspensi, likuiditas dan biaya transaksi.
- Data harian yang telah disesuaikan dapat berbeda dari harga perdagangan real-time. Screener ini bukan feed real-time.
- Cakupan ticker berasal dari daftar kandidat statis dan Yahoo Finance; emiten yang ticker-nya berubah, disuspensi, baru IPO, atau tidak didukung provider dapat tidak muncul. Perlu pembaruan daftar ticker berkala.
- TP/SL dihitung dari ATR dan rentang harga historis. Gap, auto-rejection, suspensi, dan likuiditas dapat menyebabkan harga eksekusi berbeda atau stop tidak terisi.
- Sebelum keputusan, periksa laporan keuangan, arus kas, utang jatuh tempo, aksi korporasi, keterbukaan informasi, likuiditas, dan kondisi industri secara manual.

## Keamanan dan kontribusi

Aplikasi ini tidak memerlukan API key atau credential pribadi untuk menjalankan data publik Yahoo Finance. Jangan menaruh token, password, atau secret di file yang dipublikasikan. Perubahan data dan formula sebaiknya diuji pada sampel beberapa sektor sebelum dipakai untuk riset rutin.

## Disclaimer

Informasi hanya untuk edukasi dan alat bantu riset. Bukan rekomendasi beli/jual, bukan nasihat investasi, dan tidak menjamin hasil investasi.


<!-- Screener workflow trigger: repaired Python syntax and bounded flow scores. -->
