# MyTools

Web app Windows lokal untuk menghapus latar video/foto, membuat transkrip multilingual dari YouTube, dan mengunduh video. Frontend Next.js disajikan oleh API FastAPI, sementara pemrosesan AI tetap berjalan di Python dan GPU lokal. Fitur online dan unduhan model pertama kali memerlukan internet. Penghapusan latar ditargetkan untuk RTX 3050 Laptop 6 GB; input video SDR hingga 1920×1080 / 1080×1920 dan 15 menit.

## Menemukan alat di beranda

Buka `/`, lalu gunakan pencarian pada katalog beranda. Beranda menampilkan 12 studio/alat mandiri; pencarian juga mencakup 25 fitur di dalam studio. Fitur tidak ditampilkan sebagai pintu masuk terpisah dari studionya pada katalog awal.

1. Ketik kebutuhan seperti **foto 500 KB**, **gabung PDF**, **rekam presentasi**, **ambil teks**, atau **ulasan Shopee**. Pencarian memakai nama/deskripsi/kata kunci, tidak membedakan huruf besar atau aksen, dan menyamakan `500 KB` dengan `500kb`. Ini pencarian kata kunci, bukan chatbot; gunakan istilah lain jika belum cocok.
2. Filter **Produksi Media**, **Dokumen**, atau **Riset & Data** bila diperlukan. Kata pencarian dan kategori berlaku bersama. **Hapus pencarian** mempertahankan kategori. Pada halaman kategori, reset pencarian tetap berada di kategori tersebut.
3. Klik studio, lalu pilih halaman fiturnya. Pencarian kebutuhan spesifik langsung menampilkan halaman fitur beserta nama studio; kecocokan judul fitur diutamakan. **Cari alat** atau Ctrl+K membuka pencarian cepat.

Hierarki navigasi: **Beranda → kategori → studio → fitur**. Beranda memiliki sidebar seluruh kategori; halaman kategori dan alat mandiri memiliki sidebar kategori tersebut. Di dalam studio, sidebar hanya menampilkan ringkasan dan fitur-fitur studio itu, dengan tautan **Ganti studio**. Sidebar mobile memakai drawer dengan fokus keyboard dan Escape. Transkripsi serta Unduh media tetap mandiri di Produksi Media; OCR, Scan Dokumen dan Sensor Data Pribadi tetap mandiri di Dokumen.

Sidebar memakai ikon yang sama dengan katalog. Panah kanan pada studio menunjukkan halaman pilihan fitur; panah pada judul kategori/studio membuka atau menutup daftar. Fitur anak ditampilkan menjorok dengan garis hierarki, dan halaman aktif ditandai aksen teal. Tidak ada angka jumlah fitur pada sidebar. Menu panjang dapat digulir pada desktop maupun drawer mobile; Tab tetap berada di menu ketika kelompok ditutup.

Halaman kategori: `/produksi-media/`, `/dokumen/`, `/riset-data/`. Contoh halaman fitur: `/video-studio/potong/`, `/video-studio/hapus-latar/`, `/image-studio/resize/`, `/image-studio/kompres/`, `/audio-studio/potong/`, `/pdf-studio/gabung/`, `/presentation-studio/latihan/`. Ringkasan studio tidak lagi memuat formulir gabungan. Tiap halaman memiliki judul tab, breadcrumb dan menu aktif yang sesuai.

Perpindahan halaman membuka ruang kerja fitur tujuan. Sumber/draf yang belum disimpan memicu peringatan meninggalkan halaman; batalkan untuk mempertahankannya, atau unduh hasil lebih dahulu. Draf tidak otomatis berpindah antarfitur. Memilih ulang menu aktif mempertahankan halaman dan sumber. Saat unggahan/pekerjaan aktif, navigasi dikunci; rekaman tetap memiliki cadangan browser sesuai aturan sebelumnya. Input file baru diaktifkan setelah halaman siap menerima peristiwa input.

URL lama `/?tool=video`, `/?tool=photo`, `/?tool=transcription`, `/?tool=download` dan `?category=...` diteruskan ke halaman baru. `/image-studio/?mode=target` dan `/presentation-studio/?practice=1` tetap bekerja. Riwayat studio `?job=...` dibuka pada fitur sesuai hasilnya; pekerjaan lama yang masih berjalan tanpa informasi operasi tetap ditampilkan sampai hasil siap. Tidak memindahkan atau mengubah data backend.

Verifikasi hierarki: `scripts/test_studio_hierarchy.py` (`test_tool_catalog.py` tetap menjadi pintasan) memeriksa 37 entri studio/fitur, 12 pintu masuk awal, scope sidebar/breadcrumb, formulir terpisah, pencarian, sumber yang bertahan saat navigasi dibatalkan, menu aktif, legacy/job URL, penguncian upload/job, drawer mobile dan lebar 320–1440 px. Regresi browser memakai media sintetis dan memeriksa hasil unduhan. Verifikasi subtitle dan model nyata dijelaskan di bawah.

Untuk memeriksa server development yang sedang berjalan, gunakan `.venv/Scripts/python.exe -B scripts/test_studio_hierarchy.py --base-url http://127.0.0.1:3000`. Ini menguji SSR dan navigasi browser pada Next dev; permintaan API browser tetap ditangani fixture sintetis. Setelah perubahan besar pada ekspor modul, error runtime yang bertahan meski source benar perlu diperiksa pada server dev juga; mulai ulang frontend sebelum menguji lagi. Jangan membersihkan cache build selagi frontend masih berjalan.

## Menjalankan versi lokal setelah redesain

- **`npm start` dari root** atau **`./run.ps1 -Mode Use`**: frontend statis dan backend Python pada alamat lokal yang sama (default `http://127.0.0.1:7860`). Runner membuat `build:local` bila output belum ada atau sumber lebih baru, sehingga build lama tidak diam-diam dipakai setelah redesain. `npm --prefix apps/web run build:local` dapat dijalankan manual.
- **`npm run dev` dari root**: runner menjalankan/memakai API Python 7860, menunggu siap, lalu menjalankan Next dev localhost 3000. API browser diteruskan ke Python melalui rewrite `/api`. `run.ps1 -Mode Development` tetap tersedia.
- **`npm --prefix apps/web run build`**: mempertahankan dukungan standalone. Untuk menjalankannya dengan Next start, aktifkan API Python lokal 7860 terlebih dahulu, lalu `npm --prefix apps/web start`. Perintah start di dalam apps/web hanya menjalankan frontend. API pratinjau palsu/token tetap sudah dihapus; fitur Python memerlukan backend asli.

`scripts/test_local_startup.py` memeriksa startup Use dan Next start, health/token asli, POST unggahan, GET pratinjau dan DELETE lewat proxy, serta klik Hapus latar video pada kedua alamat. Tes memakai salinan API/build, disk sementara dan gambar sintetis; tidak membuat job GPU. Port dipilih otomatis; hanya manifest build sementara yang disesuaikan setelah memeriksa tujuan proxy aslinya. Permintaan mutasi pengujian memakai Origin dev lokal yang diizinkan. Layanan dan data pengguna yang sedang berjalan tidak disentuh.

## Sensor Data Pribadi

Buka **Dokumen → Sensor Data Pribadi** (`/sensor-data-pribadi/`).

1. Pilih PNG, JPG atau WebP statis, maksimal 20 MB, 20 megapiksel dan 8.192 piksel per sisi. PDF/animasi tidak didukung. Orientasi EXIF diterapkan sebelum menandai gambar.
2. Seret kotak pada semua informasi yang perlu ditutup. Perbesaran **100% piksel asli** membantu memeriksa detail. Alternatif keyboard tersedia melalui **Tandai dengan koordinat**. Area dibulatkan ke luar pada piksel sumber; maksimal 200 area, dengan 50 langkah undo/redo. Daftar area menyediakan tombol hapus per area.
3. Tekan **Buat & periksa hasil sensor**. Hasil PNG baru diratakan, bagian transparan diisi putih, dan area sensor hitam pekat. Metadata sumber/nama file asli tidak dibawa ke PNG. Aplikasi membaca ulang PNG dan memeriksa kanal warna/transparansi setiap piksel yang ditandai; hasil yang gagal diverifikasi tidak ditawarkan untuk unduhan.
4. Periksa pratinjau atau buka PNG ukuran penuh. Centang konfirmasi setelah semua data sensitif tertutup, lalu **Unduh PNG tersensor** (`gambar-tersensor.png`). Mengubah sensor membuang hasil lama sehingga unduhan harus dibuat ulang. Sensor tidak bisa dilepas dari PNG hasil; undo/redo hanya tersedia dalam draf editor yang masih memegang sumber asli.

Sensor ini manual: teks, wajah, barcode/QR dan bagian lain di luar area pilihan tetap terlihat. Tidak melakukan deteksi otomatis. Gambar asli tidak diubah, tidak diunggah oleh editor, dan tidak disimpan dalam localStorage/IndexedDB; reload/penutupan menghilangkan draf. Peringatan meninggalkan halaman bukan cadangan permanen.

**Dari Image Studio:** buat hasil, lalu **Sensor data pribadi pada hasil ini**. Gambar diteruskan ke tab baru melalui pesan antar-tab asal yang sama dengan ID sekali pakai, tanpa data gambar di URL, server, atau penyimpanan permanen. **Dari Scan Dokumen:** **Sensor gambar pratinjau halaman aktif** hanya meneruskan gambar pratinjau halaman tersebut. Resolusinya mengikuti pratinjau; tidak menyensor PDF scan, halaman lain atau foto asli. Izinkan pop-up MyTools bila tab diblokir.

Verifikasi 11 Desember 2026: **379 tes backend lulus** (satu warning deprecation Starlette/AnyIO existing), build lokal dan standalone serta TypeScript lulus. `scripts/test_privacy_redactor.py` memeriksa piksel PNG unduhan/alpha, metadata, sumber tak berubah, orientasi, full-mask, pointer/touch/cancel, keyboard/undo/redo, hasil lama, kegagalan encode/PNG transparan, privasi reload, handoff Image Studio/scanner dan viewport 320–1440 px. Browser memakai Chrome, media sintetis dan server sementara; layanan produksi, perangkat fisik dan model GPU nyata tidak dipakai. Tidak ada dependency baru.

## Video Studio

Buka **Produksi Media → Video Studio** (`/video-studio/`). Pilih Potong video, Kompres video, atau Rasio & crop, lalu unggah satu MP4/MOV/MKV/AVI/WebM. Pemutar sumber dapat digunakan untuk menetapkan awal/akhir dalam detik pecahan dan memutar pratinjau potongan. Hasil berupa MP4 H.264/AAC yang dapat diputar dan diunduh. Riwayat pekerjaan tetap tersedia setelah pindah halaman atau reload.

### Subtitle otomatis

Buka **Video Studio → Subtitle otomatis** (`/video-studio/subtitle/`), atau pilih **Buat subtitle otomatis** pada hasil MP4 Studio Presentasi.

1. Pilih video dengan ucapan, maksimal 500 MB/30 menit. Format MP4/MOV/MKV/AVI/WebM mengikuti batas Video Studio: SDR hingga 4K, 1–60 fps. Pilih **Auto** atau bahasa sumber seperti `arabic`, `english`, atau `indonesian`.
2. Tekan **Buat subtitle otomatis**. Whisper large-v3 existing menghasilkan teks/timestamp, kemudian aplikasi menyusunnya menjadi bagian pendek. Model diunduh pada penggunaan pertama; proses berikutnya dapat memakai cache lokal. Ini transkripsi bahasa asli setelah unggah, bukan penerjemahan atau subtitle live. Pemuatan model dapat memerlukan waktu sebelum pembatalan bisa ditangani.
3. Putar video dan pilih bagian yang akan diperbaiki. Edit teks serta awal/akhir, hapus bagian keliru, atau tambahkan bagian pada waktu pemutar yang kosong. Bagian harus berurutan tanpa tumpang tindih, minimal 0,04 detik, maksimal 2.000 bagian/280 karakter dan tiga baris per bagian. **Putar bagian** berhenti pada akhir bagian. Pratinjau mengikuti frame pemutar; daftar editor tidak dirender ulang setiap frame bila bagian aktif sama.
4. Atur ukuran tulisan dan latar hitam. Teks memakai arah otomatis; ekspor Arab memakai pembentuk huruf kompleks libass. **Simpan koreksi** menyimpan teks, waktu dan tampilan lokal. **Unduh SRT** dan **Ekspor MP4 bersubtitle** menyimpan koreksi terlebih dahulu; kegagalan disk mempertahankan draf dan mengembalikan pesan gagal.
5. Periksa MP4 lalu unduh hasil penting. Jika koreksi berubah setelah ekspor, hasil lama ditandai sebagai versi sebelumnya. SRT menyimpan teks/waktu; tampilannya mengikuti pemutar SRT. MP4 menyimpan subtitle permanen, H.264/AAC, trek audio/video pertama, SAR persegi, dimensi genap dan tanpa metadata sumber. Ukuran hasil maksimal 1 GB; proses FFmpeg maksimal 20 menit. Ekspor memerlukan font Arial Windows (atau DejaVu Sans di Linux), libass dan minimal 1,25 GB disk kosong. Preview browser dapat sedikit berbeda dari MP4.

Sumber asli di perangkat tidak diubah. Satu salinan video disimpan bersama pekerjaan agar koreksi/ekspor dapat dibuka kembali selama retensi tujuh hari. Sumber tidak bisa dihapus/kedaluwarsa ketika ekspor yang memakainya masih antre/berjalan; selesai/batal/gagal melepaskan ketergantungan tersebut. Hasil MP4 yang sudah selesai tetap bisa diunduh setelah pekerjaan sumber dihapus. Koreksi/SRT masih dapat dipakai bila salinan video hilang; ekspor ulang membutuhkan sumber. Riwayat mendukung pembuatan dan ekspor subtitle.

Offset audio yang mulai terlambat dipertahankan melalui pengisian hening pada ekstraksi dan ekspor, agar teks tidak maju dari ucapan. Timeline gambar/container yang tidak mulai nol (toleransi 0,05 detik) ditolak dengan petunjuk membuat salinan melalui **Potong video**, bukan menghasilkan subtitle yang salah sinkron. MP4 subtitle memerlukan minimal 64 piksel per sisi; sumber kecil tetap dapat menghasilkan SRT. Dukungan aksara lain pada MP4 mengikuti font/fallback yang terpasang. Tidak ada impor SRT/VTT, terjemahan, atau live caption pada tahap ini.

Verifikasi akhir: **409 tes backend lulus** (satu warning deprecation Starlette/AnyIO existing), build lokal/standalone dan TypeScript lulus.

Pengujian: `apps/api/tests/test_subtitles.py` memeriksa validasi bahasa/waktu, teks Unicode, audio tertunda, timeline nonnol, koreksi disk gagal, retensi/ketergantungan, pemulihan dan MP4 nyata. `scripts/test_subtitles.py` memakai salinan API/output dan fixture ASR deterministik untuk uji browser, unggahan/audio asli, pratinjau RTL, koreksi/SRT, pemutaran/unduhan MP4, ekspor gagal, versi lama, penerusan rekaman, pembatalan dan viewport 320–1540 px. Pengujian browser memakai Chrome dan tidak menyentuh pekerjaan pengguna.

Verifikasi model nyata 12 Desember 2026: Whisper cache lokal/GPU berhasil mentranskripsi suara Inggris sintetis Windows serta satu sampel Arab dari [Google FLEURS](https://huggingface.co/datasets/google/fleurs) (`ar_eg`, CC BY 4.0), lalu menghasilkan SRT dan MP4. Sampel publik disimpan sementara; audio dikonversi untuk pengujian, bukan dataset pelatihan baru. Ini uji alur, bukan benchmark akurasi atau jaminan untuk seluruh bahasa/dialek. Teks dan waktunya tetap perlu diperiksa manusia.

Potongan dienkode ulang dengan kualitas tinggi dan mengikuti presisi frame. Kompresi menyediakan preset Lebih kecil (hingga 720p), Seimbang (hingga 1080p), dan Kualitas lebih tinggi (hingga 1080p), mempertahankan rasio dan tidak memperbesar video kecil. Batas orientasi vertikal mengikuti sisi panjang/pendek yang sama. Ukuran sumber/hasil dan penghematan sebenarnya ditampilkan; file yang sudah terkompresi dapat membesar. File asli tidak ditimpa.

**Rasio & crop:** pilih 9:16 (1080×1920), 16:9 (1920×1080), 1:1 (1080×1080), atau 4:5 (1080×1350). Mode Crop memenuhi bingkai; seret gambar dengan mouse/sentuhan, gunakan tombol panah (Shift untuk langkah lebih besar; Home untuk pusat), atau atur penggeser horizontal/vertikal. Mode Tambahkan latar mempertahankan seluruh gambar dengan warna pilihan. Tombol Putar sumber dan penggeser waktu membantu memeriksa isi sepanjang video. Klik Ekspor rasio video, dengarkan/lihat hasil lalu unduh. Garis bantu tidak ikut diekspor. Posisi crop tetap sepanjang video; video kecil diperbesar ke resolusi ekspor, tanpa meningkatkan kualitas sumber. Pratinjau dan ekspor memakai koordinat piksel genap yang sama.

Batas sumber 500 MB, 30 menit, SDR hingga 8,3 MP/3.840 piksel per sisi dan 1–60 fps. HDR/BT.2020 ditolak agar warna tidak berubah tanpa tone mapping. Rotasi 0/90/180/270° ditangani otomatis, piksel nonpersegi dinormalkan, dan dimensi ganjil disesuaikan genap. Hanya trek video/audio pertama; audio AAC maksimal stereo/48 kHz. Transparansi, subtitle dan metadata sumber tidak dipertahankan. Video tanpa audio tetap tanpa audio. Pratinjau sumber mengikuti dukungan codec browser; rentang masih bisa diisi manual jika sumber tidak dapat diputar.

Pemrosesan lokal tanpa dependensi/model baru, hasil maksimal 1 GB, waktu proses maksimal 20 menit, disk kosong minimal 1,25 GB. Pembatalan menghentikan FFmpeg dan membersihkan hasil sementara; unggahan dilepas setelah selesai/gagal/batal, hasil mengikuti retensi tujuh hari. Rasio bebas di luar empat preset, crop bergerak, latar blur, batch, merge, subtitle dan ekspor transparan belum termasuk. Operasi potong, kompres dan rasio dijalankan terpisah; hasil unduhan dapat dipilih sebagai sumber proses berikutnya.

Tes backend ada di `apps/api/tests/test_video_studio.py` dan `test_video_framing.py`. Uji browser: build web, lalu `.venv/Scripts/python.exe -B scripts/test_video_studio.py`; script menjalankan aplikasi/API asli dalam salinan sementara dengan media sintetis, tanpa menyentuh aplikasi/data pengguna. Ia menguji drag mouse/sentuhan/keyboard, empat rasio, warna latar dan kecocokan piksel pratinjau CSS dengan MP4 hasil. Pengendali FFmpeg bersama juga diuji melalui regresi Audio Studio.

## Audio Studio

Buka **Produksi Media → Audio Studio** (`/audio-studio/`). Pilih Video ke audio, Potong audio, atau Konversi audio, lalu unggah satu file. Dengarkan sumber; untuk memotong, isi awal/akhir dalam detik (pecahan boleh) atau gunakan posisi pemutar. Pilih MP3/WAV/M4A/FLAC dan tekan tombol proses. Dengarkan hasil lalu unduh. Saat pekerjaan aktif, navigasi halaman dikunci. Setelah selesai, hasil bisa dibuka kembali melalui Pekerjaan terbaru.

Pemrosesan menggunakan FFmpeg lokal yang sudah tersedia, tanpa model atau provider tambahan. Sumber maksimal 500 MB/2 jam, 1–8 kanal dan 8–192 kHz; video harus memiliki trek audio. Hasil menggunakan 48 kHz dan maksimal stereo, WAV PCM 16-bit, bitrate MP3 128/192/256/320 kbps atau AAC 128/192/256 kbps. FLAC menyimpan hasil konversi tanpa kompresi lossy tambahan; konversi tidak meningkatkan kualitas sumber. Metadata sumber/cover/chapters tidak disalin. Browser mungkin tidak mendukung pratinjau sebagian format sumber; konversi masih dapat dicoba.

Hasil maksimal 1 GB; WAV yang diperkirakan melebihi batas ditolak sebelum pemrosesan. Disk kosong harus mencukupi perkiraan PCM hasil (maksimal 1 GB) ditambah cadangan 256 MB. Pemrosesan dibatasi 20 menit per pekerjaan. Batalkan melalui panel status; file hasil sementara dibersihkan. File asli di perangkat tidak ditimpa; salinan unggahan dilepas setelah job dan hasil mengikuti retensi tujuh hari. Belum ada batch, gabung, fade, normalisasi volume, atau pengolahan trek audio selain trek pertama.

Tes backend: `apps/api/tests/test_audio_studio.py`. Regresi browser: build web, lalu `.venv/Scripts/python.exe -B scripts/test_audio_studio.py`. Script menjalankan salinan aplikasi/API di port sementara, mengunggah media sintetis, memeriksa isi potongan, empat format, pemutar/unduhan, pemulihan input dan tampilan mobile; aplikasi/data pengguna tidak disentuh.

## Menjalankan

### Cara 1: Terminal Interactive CLI (Paling Cepat & Ringan) — REKOMENDASI
- Cukup klik dua kali file **`mytools.bat`** di folder utama project (atau jalankan `.venv\Scripts\python cli.py` di terminal).
- Menu interaktif langsung terbuka seketika (zero-latency):
  - **[1] Scraping Ulasan Shopee**: Ekstrak ulasan, rating, foto/video, varian ke CSV & JSON akurat.
  - **[2] Video Downloader (Batch Multi-URL)**: Download puluhan link video sekaligus dalam 1 kali jalan (TikTok tanpa watermark, YouTube MP4/MP3, Instagram Reels, FB, Twitter/X).
  - **[3] Hapus Background Foto**: AI InSPyReNet untuk 1 foto atau 1 folder penuh sekaligus (Batch Transparent PNG).
  - **[4] Transkrip Audio / Video**: Whisper AI ke file teks TXT & subtitle SRT.
  - **[5] SPK / Decision Support**: Katalog dan perbandingan produk berdasarkan data CSV.
  - **[6] Buka Web UI**: Membuka dashboard grafis di browser.

### Cara 2: Web App Lokal (Browser UI)
- Klik dua kali **`run.bat`** atau jalankan `./run.ps1`. Browser membuka web app lokal di `http://127.0.0.1:7860`.
- Pilih kategori, lalu studio atau alat mandiri. Di dalam studio, pilih fitur dari sidebar; setiap fitur memiliki halaman sendiri.

### Mode pengembangan Next.js

Untuk mengedit tampilan dengan auto-refresh, jalankan `npm run dev` dari folder utama project. Perintah ini menyalakan API Python dan Next.js dev server bersama-sama; buka http://127.0.0.1:3000. Perubahan tampilan langsung diperbarui. Untuk penggunaan biasa, jalankan run.bat.

Pada **Scraping ulasan Shopee**, pilih **Semua ulasan yang tersedia** untuk menelusuri hingga halaman terakhir dengan jeda 3 detik antarhalaman. Mode ini mencakup seluruh rating, termasuk ulasan tanpa teks atau media. Jika dibatalkan, koneksi gagal, atau layanan membatasi akses setelah data terkumpul, hasil CSV/JSON tersedia dengan status **hasil parsial**. Penelusuran mengikuti halaman yang dapat diakses pada sesi tersebut. Di CLI, gunakan `--limit 0` untuk mode semua.

Model diunduh dari repositori resmi pada pemakaian pertama dan disimpan di folder models. Setelah model tersimpan, penghapusan latar dan transkripsi file lokal bisa dijalankan tanpa internet; mengambil konten dari platform video tetap memerlukan internet. API hanya mendengarkan di 127.0.0.1 dan tidak membuka akses jaringan lokal.

### Studio Presentasi — rekaman dan latihan

Buka **Produksi Media → Studio Presentasi** (`/presentation-studio/`). Pilih halaman **Rekam presentasi** untuk merekam layar/webcam, atau **Latihan presentasi** untuk membaca naskah berjalan dengan timer.

**Latihan presentasi:**

1. Pilih **Latihan presentasi**, lalu tempel naskah (maksimal 50.000 karakter). Naskah boleh kosong untuk latihan berbicara bebas. Atur ukuran tulisan, kecepatan gulir 10–100 px/detik, dan target 0,5–30 menit dengan kelipatan 0,5 menit.
2. Tekan **Mulai latihan** untuk berlatih tanpa izin kamera/mikrofon. Gunakan **Jeda latihan**, **Lanjutkan latihan**, lalu **Selesai latihan** untuk melihat durasi dan selisih target. Target yang terlewati diberi penanda visual; sesi tidak dihentikan otomatis.
3. Roda mouse, sentuhan atau tombol gulir keyboard mematikan gulir otomatis agar kamu bisa mengatur posisi. Centang **Gulir otomatis** untuk melanjutkan; **Ke awal naskah** mengulang posisi bacaan. Saat tab tidak terlihat, gulir dijeda tetapi timer tetap berjalan. Unduh TXT sebelum berpindah halaman; naskah tidak disimpan lintas halaman.
4. Untuk merekam latihan, tekan **Pilih sumber & periksa** lalu **Mulai merekam**. Mode ini memakai webcam dan mikrofon pilihan; naskah tidak masuk ke gambar video. Timer dan posisi naskah mulai dari awal, lalu mengikuti jeda/lanjut rekaman. Selesaikan sesi, buat MP4, lalu unduh seperti rekaman biasa.
5. **Unduh naskah TXT** sebelum memuat ulang/menutup halaman. Naskah hanya berada di memori tab, tidak dikirim bersama rekaman atau disimpan dalam cadangan browser/riwayat pekerjaan. Perubahan yang belum diunduh memicu peringatan saat meninggalkan halaman; peringatan browser bukan jaminan pemulihan.

**Rekam biasa:**

1. Pilih **Layar & presentasi** atau **Webcam saja**. Atur apakah ingin memakai webcam, mikrofon, dan audio layar/tab. Untuk webcam kecil, pilih sudut serta ukuran 20/25/30% lebar video. **Arah webcam → Normal** mempertahankan arah kamera; **Cermin** membalik kiri-kanan. Pilihan arah dapat diubah saat pratinjau, sebelum merekam, dan berlaku pada MP4 hasil. Hanya webcam yang dicerminkan; materi layar tetap normal. Tulisan yang ada dalam gambar webcam ikut terbalik pada mode Cermin. File WebM mentah tetap sesuai sumber kamera.
2. Klik **Pilih sumber & periksa**, lalu pilih sumber melalui dialog browser dan izinkan perangkat yang dipilih. Pratinjau dibisukan agar tidak menimbulkan umpan balik; level suara menunjukkan audio yang masuk. Perangkat yang terdeteksi dapat dipilih setelah izin diberikan: tutup pratinjau terlebih dahulu untuk mengganti pilihan.
3. Klik **Mulai merekam**. Gunakan **Jeda/Lanjutkan**, **Bisukan mikrofon/audio sumber**, dan **Berhenti & simpan**. Pengakhiran berbagi layar atau perangkat yang terputus menghentikan sesi dan menyimpan bagian yang tersedia.
4. Klik **Buat MP4 gabungan** untuk menggabungkan sumber menjadi video 720p/30 fps yang dapat diputar dan dicari waktunya, lalu **Unduh MP4**. Pemrosesan berlangsung di backend PC lokal. Gagal mengirim/menggabungkan atau pembatalan MP4 tidak menghapus cadangan browser.
5. **Potong di Video Studio** membuka hasil otomatis pada halaman Potong video di tab baru (maksimal 500 MB). Untuk fitur lain atau transkripsi, unduh MP4 lalu pilih file tersebut pada halaman tujuan.

Layar/utama dan webcam direkam terpisah dengan MediaRecorder native, lalu disatukan oleh FFmpeg existing; pratinjau bukan sumber rekaman. Posisi webcam pada MP4 mengikuti pratinjau 16:9 dengan jarak 16 piksel pada keluaran 1280×720; webcam dan sumber mempertahankan rasio dengan latar hitam bila perlu. Mikrofon dan audio sumber yang benar-benar diberikan browser dicampur menjadi satu trek, tanpa diputar ke speaker oleh aplikasi. Gunakan headset bila merekam keduanya. Izin sumber diminta dari tombol pengguna; situs tidak memilih layar atau mengambil perangkat secara diam-diam.

Audio layar/tab bergantung pada browser, sistem operasi, sumber yang dipilih, dan pilihan **bagikan audio** pada dialog browser; permintaan audio tidak menjamin trek tersedia ([MDN getDisplayMedia](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getDisplayMedia)). Badge pratinjau menunjukkan sumber audio aktual. Jika browser tidak memberikan audio, halaman menjelaskannya. Gunakan Chrome/Edge desktop dengan localhost/HTTPS; browser tanpa perekaman layar/WebM VP8 menampilkan pesan atau dapat memakai webcam bila didukung. Jangan kunci perangkat atau menutup sumber yang dibagikan. Aktivitas browser/OS tetap dapat menghentikan atau menjeda pengiriman sumber; aplikasi menghentikan sesi bila sumber tetap muted selama 10 detik.

Potongan rekaman dicadangkan bertahap ke IndexedDB pada browser dan alamat MyTools yang sama. **Cadangan di browser ini → Buka cadangan** memulihkan sesi setelah reload/penutupan tab selama potongan masih tersedia. Sesi terbuka/terputus diberi peringatan; bagian terakhir yang belum tersimpan dapat hilang. Cadangan tidak otomatis dihapus setelah MP4 dibuat: gunakan tombol hapus dan konfirmasi setelah hasil penting diunduh. Cadangan yang sedang dipakai rekaman di tab lain tidak dapat dibuka/dihapus; satu sesi merekam aktif per alamat browser. Mode privat, kuota penuh, pembersihan data situs atau penghapusan penyimpanan oleh browser dapat menghilangkan cadangan.

Jika penyimpanan gagal saat merekam, aplikasi berhenti dan mempertahankan potongan di memori tab untuk **Unduh utama mentah/Webcam mentah**; jangan tutup tab sebelum file tersebut diunduh. File mentah berupa WebM terpisah dan durasinya mungkin belum terbaca hingga diproses menjadi MP4. Sesi terlalu singkat/tanpa data utama diberi pesan. Penutupan browser/PC mendadak tidak menjamin seluruh sesi pulih; cadangan bersifat upaya pemulihan, bukan pengganti unduhan. Interval potongan bukan penentu durasi; interval browser dapat tertunda ([MDN dataavailable](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder/dataavailable_event)).

Batas awal: 30 menit waktu merekam, 60 menit termasuk jeda, sekitar 400 MB total per sesi; upload mentah maksimal 500 MB total/1080p, maksimal dua sumber. Hasil MP4 maksimal 1 GB dengan retensi tujuh hari; sediakan minimal 1,25 GB disk kosong untuk konversi. Aktivasi audio yang menggantung memiliki batas waktu delapan detik; pemrosesan audio yang terhenti saat sesi berjalan menghentikan rekaman dengan pemberitahuan. Semua media tetap lokal. Tidak ada dependency baru atau perubahan stack GPU.

Verifikasi terbaru: 379 tes backend lulus, termasuk 31 tes Studio Presentasi (11 kasus tambahan arah webcam); build static export dan TypeScript lulus. Regresi browser memeriksa Normal/Cermin saat pratinjau, arah piksel MP4 untuk webcam kecil dan webcam saja, materi layar tetap normal, penguncian saat merekam serta arah yang bertahan setelah reload/pemulihan cadangan. Tes `scripts/test_presentation_studio.py` memakai Chrome dengan sumber video/audio sintetis, MediaRecorder/AudioContext/IndexedDB nyata dan startup/API/FFmpeg asli di salinan sementara. Mencakup izin/batal, jeda/lanjut, mute, cadangan/reload, kegagalan kuota, sumber terputus, dua tab, penggabungan/unduhan MP4, geometri/audio, riwayat, dan penerusan Video Studio. Tes tidak mengakses layar atau perangkat pribadi. Dialog pemilih OS, perangkat fisik, sesi penuh 30 menit/400 MB, dan browser selain Chrome belum diuji langsung.

Verifikasi mode latihan: pemeriksaan model timer/validasi target/gulir pecahan, regresi browser latihan dan perekaman existing, build static export serta TypeScript lulus. `scripts/test_presentation_practice.py` menguji latihan tanpa perangkat, jeda/lanjut, gulir manual/otomatis, font, target terlewati, pergantian mode, TXT, tampilan 320–1540 px, sinkronisasi rekaman, MP4 sebenarnya tanpa naskah, riwayat dan privasi setelah reload. Semua sumber sintetis dan server sementara terisolasi; tanpa akses perangkat pribadi atau layanan produksi. Backend tidak berubah pada penambahan latihan; suite lengkap backend tidak diulang. Perangkat fisik, sesi panjang penuh dan browser selain Chrome belum diverifikasi untuk mode latihan.

### Image Studio

Buka **Image Studio**, lalu pilih **Resize foto**, **Kompres foto ke batas KB**, **Konversi format foto**, atau **Hapus latar foto**. Tombol **Resize di Image Studio** pada hasil hapus latar meneruskan hasil ke halaman resize. Pilih gambar dan atur parameter fitur tersebut, lalu **Buat hasil** dan **Unduh**. Konversi format mempertahankan dimensi sumber; pengaturan dimensi berada di halaman resize.

Untuk foto yang ditolak formulir karena melebihi **500 KB**, buka **Image Studio → Kompres foto ke batas KB**, pilih foto, lalu **Kecilkan foto → Unduh JPG**. Halaman ini menyediakan preset 100/200/300/500/1.000 KB atau batas bilangan bulat 1–20.000 KB. Ia memakai batas desimal konservatif: 500 KB = 500.000 byte. Kualitas JPEG dicoba pada 65–92%; dimensi dikecilkan dengan rasio tetap hanya bila kualitas belum cukup. Tidak ada crop atau perubahan file asli. Hasil yang melebihi batas tidak ditawarkan untuk diunduh. Periksa detail foto, dimensi dan ketentuan format pada formulir; pencapaian batas byte tidak memverifikasi semua syarat unggahan. Area transparan memakai warna latar JPG pilihan (default putih).

Pratinjau menampilkan dimensi hasil, ukuran aktual, byte dibanding batas, dan parameter kualitas. Perubahan batas/warna/mode membatalkan hasil lama. Reset/penggantian sumber menghentikan percobaan berikutnya dan mengabaikan encode yang sudah berjalan. Kunjungi `/image-studio/?mode=target` untuk langsung membuka mode batas ukuran. File dan hasil hanya ada pada tab hingga diunduh; reload mempertahankan pilihan mode dari URL, bukan foto.

Pemrosesan file dari perangkat berlangsung di browser tanpa upload. Batas input/output: 20 megapiksel, 8.192 piksel per sisi; input maksimal 20 MB. Pemeriksaan isi dan dimensi mendahului decode. PNG/WebP mempertahankan transparansi; ekspor JPG mengisi area transparan dengan warna pilihan. Kualitas hanya berlaku untuk JPG/WebP, dan file hasil tidak selalu lebih kecil. Foto berorientasi EXIF ditampilkan sesuai orientasinya; ekspor membuat gambar baru tanpa menjamin pelestarian metadata/profil sumber.

Gambar animasi, batch, dan crop belum didukung. Pengaturan yang berubah membatalkan preview/unduhan lama. File dan hasil tidak disimpan sebagai job permanen: unduh sebelum menutup atau memuat ulang tab. Ganti gambar atau **Hapus & mulai ulang** untuk melepaskan sumber dan preview dari editor.

Untuk regresi browser dengan gambar sintetis, jalankan `npm run build`, kemudian `.venv/Scripts/python.exe -B scripts/test_image_studio.py`. Script memakai Chrome lokal dan server static sementara, tanpa API produksi atau unggahan data pengguna. Uji target memeriksa ukuran file JPG unduhan nyata (500/200/100/60 KB), resize/rasio, penyesuaian kualitas tanpa resize, orientasi EXIF, transparansi, batas invalid/tidak tercapai, reset saat encode, mobile dan mode URL.

### PDF Studio

Buka **Dokumen → PDF Studio** (`/pdf-studio/`). Nama ini adalah modul di dalam MyTools, bukan domain internet terpisah. Pilih salah satu alat, unggah file, atur pilihan, lalu tekan **Proses**:

- **Gabung PDF:** 2–10 PDF; tombol naik/turun mengatur urutan file.
- **Pisah PDF:** rentang seperti `1-3,4-6` menjadi dua PDF dalam ZIP; kosong berarti satu PDF per halaman.
- **Ambil halaman:** `3,1-2` menghasilkan satu PDF dalam urutan tersebut.
- **Atur urutan:** tuliskan seluruh halaman tepat sekali, misalnya `3,1,2`, atau gunakan tombol balik urutan.
- **Hapus halaman:** tuliskan halaman yang dihapus; minimal satu halaman harus tersisa.
- **Putar halaman:** 90/180/270 derajat pada halaman pilihan; kosong berarti semua halaman.
- **Kompres PDF:** optimasi struktur/stream atau mode seimbang yang menurunkan kualitas gambar tertentu. Teks tidak dirasterisasi. Jika hasil tidak lebih kecil, file asli diberikan dengan penjelasan.
- **Gambar ke PDF:** JPG/PNG/WebP diam, satu gambar per halaman pada 150 DPI, mengikuti urutan file. Orientasi EXIF dikoreksi, transparansi menjadi putih.
- **PDF ke gambar:** halaman pilihan menjadi PNG/JPG dalam ZIP, resolusi 72/120/150/200 DPI.

File diproses oleh backend di PC lokal, tanpa provider eksternal. Batas: 25 MB per file, 100 MB gabungan, 10 file, 200 halaman per pekerjaan, dan hasil maksimal 200 MB termasuk preview. Gambar input maksimal 20 MP/8.192 piksel per sisi. Render PDF ke gambar dibatasi 16 MP per halaman, 8.192 piksel per sisi, dan 80 MP total; kurangi DPI/halaman jika batas terlampaui. Sediakan minimal 512 MB disk kosong.

Preview berupa gambar halaman pertama. Unduh PDF/ZIP hasil, atau buka kembali melalui riwayat pekerjaan. Job dapat dibatalkan; hasil tersimpan mengikuti retensi tujuh hari. File sumber di perangkat tidak ditimpa; salinan unggahan dibersihkan setelah proses. Perubahan dapat memengaruhi bookmark/lampiran/fitur khusus PDF. PDF terenkripsi, formulir interaktif, dan tanda tangan digital bersertifikat belum didukung; tidak ada pembobolan password. Konversi Word/Excel dan perubahan teks asli PDF belum tersedia. Ekstraksi teks scan tersedia terpisah di OCR Studio.

Regresi menyeluruh: `npm run build`, lalu `.venv/Scripts/python.exe -B scripts/test_pdf_studio.py`. Script membuat salinan aplikasi sementara, memakai API asli pada port terpisah dan dokumen sintetis; tidak mematikan atau mengubah aplikasi/data yang sedang digunakan.

Library: [pypdf](https://github.com/py-pdf/pypdf) (BSD-3-Clause) dan [pypdfium2/PDFium](https://github.com/pypdfium2-team/pypdfium2) (ketentuan Apache-2.0/BSD serta lisensi komponen yang dibundel). PDFium dipanggil secara serial sesuai batas thread-safety. Pertahankan pemberitahuan lisensi dependency saat mendistribusikan aplikasi.

#### Isi & tanda tangan PDF

Buka kartu **Isi & tanda tangan** pada PDF Studio, atau `/pdf-studio/editor/`:

1. Pilih PDF biasa. Untuk tanda tangan, pilih gambar PNG atau buka **Buat tanda tangan dengan mouse / jari** untuk menggambarnya langsung.
2. Pilih halaman, klik lokasi di pratinjau, lalu tambahkan **Teks**, **Tanggal**, atau **Tanda tangan**.
3. Isi nama/keterangan, ubah ukuran dan warna teks; seret elemen atau gunakan tombol panah (Shift untuk langkah lebih besar). Atur ukuran tanda tangan melalui sudut gambar atau kontrol ukuran. Zoom membantu penempatan pada layar kecil.
4. Gunakan **Urungkan/Ulangi** bila perlu, lalu **Ekspor PDF baru** dan unduh hasilnya. Garis pilihan tidak ikut diekspor; file asli tidak ditimpa.

Teks tambahan tetap dapat dipilih pada PDF hasil. Halaman asli tetap berupa konten PDF, dengan penanganan rotasi, CropBox, dan UserUnit; transparansi tanda tangan dipertahankan. Ini menambahkan elemen baru, bukan mengganti teks asli atau mengisi formulir interaktif. Tanda tangan berupa gambar tanpa sertifikat digital. Periksa kembali posisi dan isi PDF hasil sebelum digunakan.

Batas editor: satu PDF maksimal 25 MB/200 halaman, satu PNG diam maksimal 5 MB/4 MP/4.096 piksel per sisi, 100 elemen, 500 karakter/10 baris per elemen teks dan 10.000 karakter total. Ukuran teks 6–96 point. Font lokal mendukung Latin/Indonesia dan simbol umum; karakter yang belum didukung, termasuk emoji/CJK, ditolak dengan pesan. Elemen harus berada di dalam halaman. Hasil maksimal 200 MB termasuk preview; sediakan minimal 512 MB disk kosong. Ketentuan PDF terkunci/formulir interaktif/tanda tangan digital mengikuti PDF Studio.

Draf hanya berada di memori tab. Perubahan belum diekspor memunculkan peringatan saat meninggalkan halaman dan menghalangi penggantian sumber. Setelah pekerjaan selesai, gagal, atau dibatalkan, **Buka kembali draf** dapat memulihkan sumber dan posisi selama tab masih terbuka. Muat ulang/menutup tab menghilangkan draf tersebut; PDF hasil tetap tersedia melalui riwayat sesuai retensi tujuh hari. Salinan unggahan PDF/PNG dibersihkan setelah pekerjaan. Jangan menutup tab sebelum hasil diunduh atau draf diekspor.

Editor memakai ReportLab 4.4.9 dan font Vera yang dibundel secara lokal, tanpa pengambilan font eksternal. Dependency baru ini memakai Pillow existing tanpa perubahan dependency GPU. Setelah memperbarui dependency, mulai ulang backend ketika pekerjaan aktif telah selesai.

Regresi: `.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -c apps/api/pyproject.toml apps/api/tests/test_pdf_editor.py`; setelah `npm run build`, jalankan `.venv/Scripts/python.exe -B scripts/test_pdf_editor.py`. Tes memakai dokumen sintetis dan aplikasi/API sementara: unggahan, posisi mouse/sentuh/keyboard, ukuran, undo/redo, halaman berotasi, ekspor nyata, pemulihan draf, error, riwayat dan mobile. Posisi pratinjau dibandingkan dengan PDF hasil; render PDFium dan Poppler diperiksa. Seluruh 314 tes backend, build static, TypeScript, uji browser editor dan sembilan alat PDF existing lulus pada verifikasi tahap ini. Browser selain Chrome dan seluruh variasi PDF kompleks belum diverifikasi.

#### Membuat tanda tangan sendiri

Buka **Dokumen → PDF Studio → Buat tanda tangan** (`/pdf-studio/tanda-tangan/`). Halaman ini menyediakan area gambar tersendiri; tidak perlu memilih PDF untuk menggambar atau mengunduh PNG. Editor PDF juga tetap menyediakan panel gambar tanda tangan.

1. Pilih tinta **Hitam/Biru** dan ketebalan **Tipis/Sedang/Tebal/Sangat tebal**. Pengaturan berlaku pada goresan berikutnya.
2. Gambar dengan mouse, jari atau pena. **Urungkan goresan**, **Ulangi goresan**, dan **Hapus semua** tersedia; penghapusan seluruh gambar dapat diurungkan selama tab masih terbuka.
3. **Unduh PNG transparan** menghasilkan PNG yang dipotong mengikuti goresan dengan sedikit ruang tepi. Latar putih, garis panduan dan kursor pada editor tidak masuk ke berkas. Pratinjau kotak-kotak menunjukkan transparansi.
4. Pada halaman mandiri, unduh PNG lalu buka **Isi & tanda tangan PDF** dan pilih PNG tersebut. Jika menggambar dari panel editor, **Gunakan tanda tangan ini** memasangnya tanpa memilih ulang file. Pilih PDF, klik **Tanda tangan** pada panel elemen, atur posisi/ukuran, lalu **Ekspor PDF baru**. Jika tanda tangan sudah ditempatkan pada PDF, hapus elemen terkait sebelum mengganti PNG agar posisi/gambar yang sedang digunakan tidak berubah diam-diam.

Alternatif keyboard: fokuskan area gambar, gerakkan kursor dengan panah, tekan Spasi untuk mulai/akhiri goresan dan Enter untuk selesai. Shift+panah memakai langkah kecil, Esc membatalkan goresan keyboard yang belum selesai. Ctrl/Cmd+Z dan Ctrl/Cmd+Shift+Z mengurungkan/mengulangi goresan saat fokus di area gambar. Area mengikuti ukuran layar; koordinat gambar dan PNG tidak berubah saat resize.

Pembuatan PNG sepenuhnya di browser tanpa dependency baru. Batas: 200 goresan, 20.000 titik, 50 langkah riwayat; raster maksimal 2.000×800 sebelum dipotong, PNG maksimal 5 MB. Goresan satu titik tetap menjadi titik tinta. Input sekunder saat sebuah goresan aktif diabaikan; goresan yang terputus saat pointer dibatalkan disimpan sejauh yang sudah digambar. Gambar kosong tidak dapat diunduh/dipasang. Kegagalan encode/unggahan mempertahankan gambar untuk dicoba kembali. PNG tetap dapat dibuat ketika backend editor belum tersedia; pemasangan ke PDF memerlukan API lokal yang berjalan.

Draf hanya berada di memori tab, tanpa penyimpanan otomatis di browser atau koleksi tanda tangan. Perubahan yang belum diunduh/dipasang memunculkan peringatan sebelum meninggalkan halaman. Menutup panel tidak membuang draf; menutup/memuat ulang tab menghilangkannya. Unduh PNG untuk dipakai lagi. Setelah **Gunakan**, salinan PNG mengikuti lifecycle unggahan editor PDF existing. Hasil adalah gambar tanda tangan, tanpa sertifikat digital.

Verifikasi: build static export dan TypeScript lulus; pemeriksaan geometri/batas renderer, `scripts/test_signature_maker.py`, regresi browser editor PDF existing, dan 35 tes backend PDF editor lulus. Uji memakai goresan/dokumen sintetis pada startup/API sementara, dengan input mouse/sentuh/keyboard, undo/redo/clear, PNG alpha/warna/crop, resize 320–1540, simulasi encode/unggahan gagal, PNG tanpa backend, penerusan nyata dan PDF unduhan yang dirender dengan Poppler. Berkas sumber tetap utuh; tidak ada layanan eksternal atau data pengguna yang dipakai. Backend tidak diubah pada tahap ini sehingga suite backend lengkap tidak diulang. Pena fisik, ponsel fisik, dan browser selain Chrome belum diuji langsung.

### Scan Dokumen

Buka **Dokumen → Scan Dokumen** (`/scan-dokumen/`). Foto diproses lokal tanpa model AI atau layanan pihak ketiga:

1. Pilih satu atau beberapa foto JPG, PNG, atau WebP diam. Pastikan seluruh tepi dokumen terlihat dan tulisan cukup tajam.
2. Geser titik 1–4 ke sudut **kiri atas, kanan atas, kanan bawah, kiri bawah**. Bisa memakai mouse, sentuhan, tombol panah (Shift memperbesar langkah), atau kolom koordinat. Sudut ditentukan manual; tidak ada deteksi tepi otomatis.
3. Periksa pratinjau pelurusan. Pilih **Warna asli**, **Abu-abu diperjelas**, atau **Hitam putih**. **Putar hasil** memutar halaman keluaran 90° tanpa mengubah posisi sudut pada foto sumber. **Gunakan seluruh foto** mengembalikan area pilihan ke seluruh gambar.
4. Pilih setiap halaman untuk mengatur tampilan/sudutnya. Tombol naik/turun menentukan urutan; hapus halaman yang tidak diperlukan.
5. Tekan **Ekspor PDF**, lalu **Unduh PDF scan**. PDF baru berisi gambar pada 150 DPI, sesuai rasio setiap halaman; bukan ukuran A4 paksa dan belum memiliki lapisan teks OCR. Foto asli tidak ditimpa.

Tombol **Ambil teks di OCR Studio** dan **Tambahkan teks & tanda tangan** membuka alat terkait di tab baru dan memasukkan PDF hasil secara otomatis, maksimal 25 MB. OCR dijalankan setelah pengguna memilih pengaturannya. Untuk kompresi, unduh PDF lalu pilih file tersebut pada **PDF Studio → Kompres PDF**. Hasil yang sudah hilang/kedaluwarsa menampilkan pesan untuk memilih ulang file.

Batas: 10 foto, 25 MB/file, 100 MB total, 20 MP/8.192 piksel per sisi foto, minimal 64 piksel per sisi. Area pilihan minimal 1% foto dan setiap sisi minimal 32 piksel; sudut bersilangan/cekung ditolak. Hasil pelurusan diperkecil bila perlu ke sisi terpanjang 3.000 piksel, maksimal 40 MP total per pekerjaan. PDF/preview maksimal 200 MB dan disk kosong minimal 512 MB. PDF memakai gambar JPEG berkualitas tinggi; hasil bukan salinan piksel tanpa kompresi. Mode hitam putih bisa menghilangkan tulisan tipis/warna; pilih warna atau abu-abu dan periksa hasil sebelum digunakan. Pelurusan tidak memulihkan foto buram atau bagian dokumen yang tidak terfoto. Orientasi EXIF dikoreksi dan transparansi diisi putih.

Pengaturan dan foto sumber untuk **Buka kembali draf scan** hanya berada di memori tab. Gagal mengirim pekerjaan mempertahankan editor; setelah pekerjaan selesai/gagal/dibatalkan, draf dapat dibuka kembali selama tab masih terbuka. **Buang draf scan** membebaskan draf sebelum memilih foto baru. Menutup/memuat ulang tab menghilangkan draf; hasil PDF dan riwayat tetap mengikuti retensi tujuh hari. Salinan unggahan dibersihkan setelah pekerjaan. Ekspor dapat dibatalkan melalui halaman atau pusat pekerjaan.

Tidak ada dependency baru; engine memakai Pillow, NumPy dan ReportLab existing. Regresi: `.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -c apps/api/pyproject.toml apps/api/tests/test_document_scanner.py`; setelah `npm run build`, jalankan `.venv/Scripts/python.exe -B scripts/test_document_scanner.py`. Tes memakai foto sintetis, startup/API asli pada salinan sementara, pemeriksaan PDF unduhan dan perbandingan gambar hasil/pratinjau, render Poppler, alur OCR/editor, pemulihan draf, error, sentuhan/keyboard, dan viewport 320–1540. Tidak memakai berkas pengguna atau layanan produksi. Browser selain Chrome, perangkat mobile fisik dan kesesuaian seluruh persyaratan portal administrasi belum diverifikasi.

### OCR Studio

Buka **Dokumen → OCR Studio** (`/ocr-studio/`). Pilih satu PNG/JPG/WebP diam atau PDF scan biasa, pilih **Indonesia / campuran Inggris** atau **Inggris**, lalu **Mulai OCR**. Untuk PDF, pilih nomor/rentang seperti `1-3,5` dan resolusi 150/200/300 DPI. Opsi putar 0/90/180/270 derajat digunakan jika teks sumber tidak tegak.

Hasil ditampilkan per halaman dengan preview sumber dan editor teks. Gunakan **Simpan koreksi** agar perubahan tersedia setelah reload. **Buang perubahan** kembali ke koreksi tersimpan terakhir; **Pulihkan teks OCR asli** mengembalikan hasil model di editor dan baru diterapkan bila disimpan. Data OCR asli beserta koordinat/skor model tetap terpisah dari koreksi. Jika simpan gagal, teks di editor dipertahankan dan masih bisa diunduh.

**Salin halaman** menyalin teks halaman aktif; **Unduh TXT** mengekspor seluruh halaman hasil beserta perubahan editor saat ini, termasuk yang belum disimpan. **Unduh TXT asli** memberi hasil model awal. Preview diperkecil untuk tampilan; sumber di perangkat tidak ditimpa. Hasil dan koreksi mengikuti retensi pekerjaan tujuh hari. Job dapat dibatalkan; pilih ulang sumber setelah job selesai/gagal karena salinan unggahan sementara dibersihkan.

OCR memakai [EasyOCR](https://github.com/JaidedAI/EasyOCR) 1.7.2 (Apache-2.0), model CRAFT dan recognizer gen2 resmi, dengan `id+en` untuk Indonesia dan `en` untuk Inggris. Bobot diunduh pada pemakaian pertama ke `models/easyocr`, diperiksa integritasnya, lalu digunakan di CPU lokal. Setelah bobot tersedia, OCR tidak memerlukan layanan internet/API berbayar; dokumen tidak dikirim ke penyedia OCR. Unduhan dapat dibatalkan saat chunk diterima; permintaan jaringan yang sedang menunggu data dapat memerlukan waktu sampai timeout.

Batas: 25 MB/file, gambar 20 MP dan 8.192 piksel per sisi, maksimal 20 halaman dipilih per job. PDF input mengikuti validasi PDF Studio (maksimal 200 halaman sumber; file terenkripsi/formulir interaktif belum didukung). Render PDF maksimal 16 MP/halaman dan 80 MP total. Hasil maksimal 100 MB, 200 ribu karakter per halaman dan 2 juta karakter total; sediakan minimal 512 MB disk kosong. Kurangi halaman atau DPI jika batas terlampaui.

Hasil adalah teks biasa; ejaan, urutan kolom, tabel, foto buram/miring, dan tulisan tangan perlu ditinjau. Skor model bukan pengukuran akurasi. Belum ada ekspor PDF searchable, rekonstruksi tabel, atau DOCX pada modul ini.

Tes browser dengan model nyata yang sudah di-cache: `npm run build`, lalu `.venv/Scripts/python.exe -B scripts/test_ocr_studio.py`. Script memakai aplikasi/API dalam salinan sementara pada port terpisah dan gambar/PDF scan sintetis. Ia memeriksa pengenalan nyata, urutan halaman, koreksi/reload, kegagalan simpan, clipboard/TXT, halaman kosong, recovery dan tampilan mobile tanpa menyentuh data pengguna.

### Transkrip dan unduhan YouTube

- Tempel URL satu video YouTube pada tab **Transkrip YouTube**. Audio diambil sementara, dikonversi ke WAV 16 kHz, lalu dianalisis di PC menggunakan Whisper large-v3. Tidak ada file video yang disimpan oleh alur transkrip.
- Model Whisper large-v3 multilingual mendukung 99 bahasa, termasuk Arab, dan bahasa dapat dideteksi otomatis. Cari lalu pilih bahasa di dropdown bila sudah diketahui; decoding memakai beam search untuk membantu mengurangi kesalahan pengenalan, dengan waktu proses lebih lama.
- Transkripsi panjang diproses berurutan agar konteks antarbagiannya tetap terjaga. Ini mengutamakan ketepatan dibanding mode potongan cepat.
- TXT berisi teks, SRT/VTT berisi timestamp kalimat, dan JSON menyimpan timestamp awal/akhir setiap kata serta kelompok kalimat. Timestamp kata merupakan estimasi alignment model; audio bising, ucapan tumpang tindih, aksen, dan kata yang salah dikenali dapat memengaruhi hasil.
- Tab **Downloader** adalah fitur terpisah dari transkrip. Pilih platform, tempel tautan satu video, lalu pilih kualitas Terbaik, 1080p, atau 720p. Hasil ditampilkan di aplikasi dan tetap sementara sampai disimpan melalui tombol unduh.
- Downloader memakai yt-dlp untuk YouTube, video Instagram, Twitter/X, dan tautan umum. Di **Link umum**, tombol **Buka halaman & deteksi video** membuka Chrome/Edge dengan profil sementara tanpa cookie login; putar video lalu pilih sumber MP4/HLS yang terdeteksi untuk mengirimnya ke alur unduh biasa. Deteksi ini tidak memproses DRM atau meminta akses khusus, dan tidak semua website dijamin bekerja. Link umum juga mendukung situs yang punya extractor yt-dlp serta URL file video langsung. Foto slideshow TikTok diambil dengan gallery-dl. Foto publik Instagram diambil tanpa sesi login lewat endpoint web publik; jika data carousel tidak tersedia, aplikasi menampilkan pratinjau foto yang Instagram sediakan dan memberi tahu bahwa kualitas/jumlah foto terbatas. Posting privat, rate limit, dan perubahan endpoint dapat membatasi hasil. Video TikTok memakai API TikWM tanpa cookie browser; tautan TikTok dikirim ke server TikWM untuk memperoleh URL media. Video HD HEVC dikonversi menjadi H.264 MP4 dengan resolusi sumber yang sama agar kompatibel dengan pemutar Windows umum. API eksternal dan extractor dapat berubah sewaktu-waktu.
- Model Whisper large-v3 berukuran beberapa GB dan diunduh saat fitur transkrip pertama kali dipakai. Model ini lebih mengutamakan akurasi daripada kecepatan; waktu proses bergantung pada panjang video dan GPU.

`apps/api/requirements-lock.txt` mengunci versi dependensi. Bobot model di-cache selama aplikasi hidup; recurrent state dan sesi tracking selalu baru untuk setiap file. Pemakaian pertama RVM membutuhkan warm-up TorchScript, sehingga klip pendek pertama dapat terasa jauh lebih lambat.

### Pilihan model

- **Manusia:** RVM MobileNetV3, TorchScript FP16 pada CUDA. Memakai recurrent states antarfame, menghasilkan foreground beserta alpha matte. Mode Detail menaikkan resolusi tahap coarse untuk full-body; bukan jaminan selalu lebih baik daripada Cepat.
- **Objek umum:** SAM 2.1 Hiera Small melalui Transformers, BF16 autocast. Klik titik hijau di objek pada frame pertama, titik merah di latar yang perlu dikecualikan. Semua titik merupakan prompt untuk satu objek. Riwayat tracking dibatasi sesuai jendela memori model, sementara frame referensi pertama dipertahankan.
- Foto memakai model yang sama: otomatis untuk manusia atau pilihan titik untuk objek umum. Output PNG RGBA, maksimal 3840×2160 / 2160×3840.

SAM merupakan segmentasi, bukan matting transparansi fisik: mask dipisahkan pada ambang nol dan hanya tepinya diperhalus 0,6 piksel agar objek solid tetap opak. Ini bukan rekonstruksi rambut/kaca. RVM tidak dijamin mempertahankan benda yang dipegang. Pilih mode sesuai subjek; objek yang keluar frame, tertutup lama, atau scene cut dapat membuat tracking meleset. Gunakan satu shot kontinu per pekerjaan, lalu periksa hasil sebelum dipakai.

### Ekspor

- **MP4 Layar Hijau (Chroma Key):** video H.264/AAC standar dengan latar belakang hijau murni (`#00FF00`). Sangat ringan (~2–5 MB), bisa langsung diputar di semua pemutar Windows/Mac/HP, dan siap pakai di CapCut, Premiere, Canva, dll. dengan 1 klik Chroma Key.
- **MOV ProRes 4444:** alpha transparan asli dengan audio PCM; resolusi sumber. Cocok untuk editor profesional (Premiere, DaVinci, After Effects) yang mendukung ProRes alpha. File berukuran besar (~100 MB per 20 detik).
- **MP4 Layar Hitam:** video H.264/AAC standar dengan latar belakang hitam solid.
- **MKV FFV1 mask:** alpha grayscale lossless dengan audio sumber (PCM). Putih = subjek, hitam = latar. Pasang sebagai luma matte di atas video sumber dalam editor.
- **Preview MP4:** hanya lima detik pertama, resolusi ringan, pola kotak, dengan audio AAC dari 5 detik yang sama.
- **PNG:** hasil foto dengan kanal alpha transparan.

Input tidak pernah ditimpa. Hasil foto, video, transkrip, dan unduhan ditampilkan di web app dan disimpan sementara di folder temp Windows agar bisa dipratinjau atau diunduh. Hasil tidak disalin ke Downloads kecuali pengguna menekan tombol Simpan file. Hasil pekerjaan dan riwayat memiliki retensi tujuh hari. Unggahan yang ditinggalkan kedaluwarsa setelah 24 jam. Saat aplikasi dijalankan kembali, file unggahan sementara dari proses sebelumnya dibersihkan. Log aplikasi ada di data/app.log.

Pipeline membaca frame berurutan, mempertahankan timestamp termasuk VFR, menangani rotasi 90°, dan tidak menampung semua frame di memori. Video HDR ditolak agar tidak terjadi perubahan warna tanpa pemberitahuan. Input/output AI memakai RGB/alpha 8-bit; ekspor ProRes 10-bit tidak menciptakan kembali detail 10-bit yang hilang. Tidak ada klaim hasil identik dengan sumber atau garansi real-time.

Tombol Batalkan berhenti setelah operasi frame/model aktif selesai. Unduhan model awal belum dapat diputus lewat tombol ini. Jika disk hampir penuh atau proses gagal, file parsial pekerjaan tersebut dibersihkan.

## Struktur project

```text
apps/
  api/src/removebg/             # FastAPI dan fitur media yang sudah ada
    api.py                      # Komposisi app, route media, dan static UI
    modules/decision_support/   # API, use case, domain, DB, dan adapter ML fitur baru
  web/                          # Next.js app router dan feature UI
    app/                         # Route/layout tingkat aplikasi
    features/decision-support/  # UI, API client, dan tipe fitur
ml/
  src/decision_support_ml/training/ # Pelatihan model analisis ulasan
  data/                          # Dataset raw/interim/processed (lokal)
  artifacts/                     # Bobot model lokal
  reports/                       # Laporan evaluasi lokal
apps/api/tests/                  # Tes backend yang sudah ada
scripts/                         # Runner pengembangan dan pemeriksaan lokal
```

API media tetap berada di backend bersama. Fitur analisis keputusan dipisahkan dalam `modules/decision_support`; halaman dan klien API-nya berada dalam `apps/web/features/decision-support`. Penyimpanan SQLite fitur ada di `data/decision-support.sqlite3`.

## Analisis & perbandingan

Fitur tersedia melalui menu **Riset & Data → Analisis & perbandingan**, route `/decision-support`, dan API `/api/v1/decision-support`. Fitur mendukung kategori yang ditulis pada kolom wajib `category`, sehingga data TWS, laptop, kamera, dan kategori lain tersimpan dan ditampilkan terpisah. CSV menampung harga, rating, spesifikasi dinamis (`spec_*`), dan ulasan. Impor menampilkan preview serta memvalidasi data sebelum disimpan.

CSV produk dan hasil ekspor scraper Shopee dapat diimpor di halaman Analisis. Untuk CSV Shopee, lengkapi kategori, merek, dan model produk. Tombol **Lanjut ke Analisis** pada hasil Shopee membuka CSV langsung untuk diperiksa sebelum disimpan. Kategori bebas, misalnya laptop, pakaian, atau tempat tidur. Perbandingan menampilkan hingga tiga produk dengan baris spesifikasi yang selaras.

Untuk menganalisis ulasan:

1. Impor CSV, periksa preview, lalu tekan **Simpan data valid**.
2. Pilih kategori dan tekan **Analisis produk** pada produk yang ingin diperiksa.
3. Tekan **Analisis otomatis sekarang**. Model pralatih mengelompokkan komentar menjadi positif, negatif, atau netral, tanpa pelabelan maupun pelatihan manual.
4. Baca jumlah/persentase dan contoh komentar asli, lalu pilih **Unduh hasil CSV** untuk menyimpan prediksi per komentar.

Analisis menggabungkan varian dengan kategori, merek, dan model yang sama. ID ulasan Shopee yang sama dari sumber yang sama dihitung sekali. Penilaian tanpa teks tetap masuk statistik rating, tanpa diberi prediksi sentimen teks. Hasil disimpan setiap batch; tombol **Hentikan** menyelesaikan batch aktif. Tekan **Lanjutkan analisis** untuk memproses komentar tersisa setelah berhenti atau gagal. Menutup detail juga menghentikan pengiriman batch berikutnya.

Model [Indonesian RoBERTa sentiment classifier](https://huggingface.co/w11wo/indonesian-roberta-base-sentiment-classifier), berlisensi MIT, diunduh sekali ke `models/sentiment-roberta` pada pemakaian pertama. Inferensi berjalan di CPU lokal; teks ulasan tidak dikirim ke penyedia model. Model memprediksi sentimen keseluruhan komentar. Akurasi pada dataset pengguna belum diukur tanpa label acuan, dan sentimen saja belum menentukan kecocokan produk dengan kebutuhan pembeli.

### Pelatihan model aspek sendiri (opsional)

Bagian **Pengembangan model sendiri (opsional)** mempertahankan alur anotasi dan pelatihan aspek untuk kebutuhan penelitian lanjutan. Aspek dapat disesuaikan per kategori, dengan profil awal laptop, pakaian, tempat tidur, TWS, serta aspek umum. Alur ini terpisah dari analisis sentimen otomatis di atas.

Siapkan CSV train/eval terpisah dengan kolom `review_text,aspect,sentiment`; labelnya `not_mentioned`, `negative`, `neutral`, atau `positive`. Pisahkan produk eval dari train dan pastikan keempat kelas terwakili.

```powershell
.venv/Scripts/python.exe ml/src/decision_support_ml/training/train_absa.py --train path/to/tws-train.csv --eval path/to/tws-eval.csv
```

Bobot dan evaluasi tersimpan di `ml/artifacts/decision-support-absa`. Gunakan Macro-F1/per kelas dan audit data sebelum mengaktifkan analisis. Training pertama mengunduh IndoBERT, jadi memerlukan internet. Jangan memakai pseudo-label sebagai ground truth evaluasi.

## Verifikasi

```powershell
.venv/Scripts/python.exe -m pytest -q -c apps/api/pyproject.toml apps/api/tests
.venv/Scripts/python.exe -m compileall -q apps/api/src
```

Tes pipeline menggunakan matte sintetis untuk memverifikasi codec alpha, mask lossless, timestamp VFR, audio, batas preview, rotasi, validasi pilihan, dan cleanup. Ini terpisah dari penilaian kualitas AI pada footage asli.

Untuk pemeriksaan GPU nyata, unduh [sampel astronaut scikit-image](https://raw.githubusercontent.com/scikit-image/scikit-image/v0.25.2/skimage/data/astronaut.png) ke `data/samples/astronaut.png`, lalu jalankan `.venv/Scripts/python.exe scripts/smoke_gpu.py`. Script menguji dua model, batas riwayat SAM, dan ekspor klip 1080p sintetis satu detik. Hasil di `data/samples/smoke-report.json`; angka ini bukan benchmark footage bergerak atau uji 15 menit. Contoh astronaut berasal dari NASA melalui scikit-image.

## Sumber dan lisensi model

- [RVM](https://github.com/PeterL1n/RobustVideoMatting), GPL-3.0; [inference](https://github.com/PeterL1n/RobustVideoMatting/blob/master/documentation/inference.md).
- [SAM 2](https://github.com/facebookresearch/sam2), kode/model utama Apache-2.0; [streaming Transformers](https://huggingface.co/docs/transformers/model_doc/sam2_video).
- [FFmpeg codecs](https://ffmpeg.org/ffmpeg-codecs.html); FFmpeg yang disertakan imageio-ffmpeg memiliki ketentuan lisensi build tersendiri.

Model diunduh sebagai dependensi eksternal, bukan kode buatan proyek ini. Periksa kewajiban lisensinya sebelum mendistribusikan aplikasi. MatAnyone/VideoMaMa tidak dibundel karena batasan penggunaan dan kebutuhan integrasi berbeda.

### Meninjau data untuk AI

Pilih kategori pada halaman Analisis, lalu tekan **Tinjau data untuk AI**. Baca komentar dan periksa sentimen pada setiap aspek. Pilihan **Tidak dibahas** berarti komentar tidak membicarakan aspek tersebut. Pilihan **Campuran positif dan negatif** berlaku jika aspek yang sama dipuji sekaligus dikeluhkan. Kutipan bukti harus sama persis dengan bagian komentar asli. Centang konfirmasi, lalu simpan untuk melanjutkan ke komentar berikutnya.

Menu **Sesuaikan aspek kategori** menerima satu aspek per baris dengan format `kunci|Nama aspek`. Perubahan makna aspek meminta peninjauan ulang label terkait. Data ulasan dan label sebelumnya tetap tersimpan. Hasil analisis AI kategori tersebut perlu dihitung ulang.

Tombol **Unduh label terverifikasi** mengekspor label yang sudah dikonfirmasi. Dataset memuat kategori dan kelompok produk agar varian produk yang sama tetap berada dalam bagian dataset yang sama. Pelatihan memakai data train dan eval dari produk berbeda, dengan komentar duplikat dibersihkan antarbagian. Draf berstatus `reviewed=false` harus ditinjau sebelum dipakai untuk pelatihan. Model dan evaluasi terlatih belum termasuk dalam checkout awal.
