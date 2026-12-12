# MyTools — Feature Blueprint & Product Specification

> **Dokumen:** Rancangan pengembangan fitur MyTools  
> **Jenis:** Product Specification / Feature Blueprint  
> **Status:** Roadmap berjalan — Image/PDF/OCR/Audio Studio, Scan Dokumen, Studio Presentasi rekaman/latihan serta Video Studio potong/kompres/rasio/subtitle otomatis tersedia; modul lain mengikuti backlog<br>
> **Versi:** 2.7<br>
> **Tanggal:** 12 Desember 2026 (rancangan awal: 17 November 2026)<br>
> **Bahasa:** Indonesia

---

## 0. Hasil Audit dan Penyesuaian Repository

Bagian ini memetakan rancangan ke checkout MyTools pada 6 Desember 2026. Daftar fitur inti di bagian 4 adalah cakupan produk yang diusulkan, bukan klaim bahwa semuanya sudah tersedia atau harus dibangun sekaligus. Status di bagian ini dan backlog bagian 15 menjadi acuan implementasi. Audit mengasumsikan satu pengguna di PC Windows lokal, bukan layanan publik multiakun.

### 0.1 Fondasi yang dipertahankan

- Frontend: Next.js App Router, React, TypeScript, CSS yang sudah ada; hasil build berupa static export. Route tambahan mengikuti `apps/web/app`, dengan komponen fitur di `apps/web/features`. Jangan menambahkan Next.js API routes untuk fitur backend; API tetap FastAPI.
- Backend: FastAPI/Python di `apps/api/src/removebg`, dengan `api.py` sebagai titik komposisi. Gunakan modul seperlunya; tidak perlu membuat seluruh lapisan untuk utility kecil.
- Model: PyTorch/Transformers lokal. RVM/SAM untuk penghapus latar, Whisper untuk transkripsi, dan RoBERTa pralatih untuk sentimen keseluruhan komentar. Pelatihan model aspek sendiri tetap opsional dan terpisah.
- Penyimpanan: SQLite lokal untuk katalog/ulasan/prediksi; job media dan file hasil memakai mekanisme yang sudah ada. Tidak menambah PostgreSQL, TensorFlow, Redis, microservices, atau Docker untuk roadmap ini.
- Akses: aplikasi pribadi di loopback, dengan pemeriksaan host/origin dan token mutasi lokal. Token ini bukan akun pengguna. Fitur akun, sinkronisasi cloud, dan akses jaringan tidak masuk scope awal.
- Job berat: gunakan status, pembatalan, registrasi file hasil, penghapusan, dan pengaturan beban kerja yang sudah ada. Utility browser tidak perlu dimasukkan ke antrean GPU.
- Dokumen `docs/ARCHITECTURE_DAN_STRUKTUR_FOLDER.md` adalah referensi struktur dari proyek klasifikasi katarak, bukan spesifikasi stack MyTools. Acuan aktual adalah kode, manifest, README utama, dan integration plan MyTools.

### 0.2 Status fitur nyata

| Area | Sudah tersedia pada checkout | Tambahan yang masih diperlukan |
|---|---|---|
| Transkripsi | YouTube dan file audio/video; Whisper multilingual; timestamp; pencarian; koreksi tersimpan; TXT/SRT/VTT/JSON | DOCX, ringkasan, action items, diarization; batas resource untuk rekaman panjang |
| Penghapus latar | Foto PNG transparan dan video; deteksi manusia/pilihan objek | Hubungkan hasil ke editor gambar, tanpa membuat penghapus latar kedua |
| Image Studio | Resize manual, JPG otomatis di bawah target KB (termasuk 500 KB), compress JPG/WebP, convert PNG/JPG/WebP, preview/unduhan, penerusan hasil hapus latar | Crop dan batch foto; upscaling/object removal ditunda |
| Sensor Data Pribadi | Kotak manual pada foto/screenshot, PNG diratakan dan diverifikasi per piksel, undo/redo, koordinat dan penerusan gambar lokal | Sensor PDF dan deteksi otomatis belum tersedia; bagian di luar pilihan tidak ditutup |
| PDF & Documents | PDF Studio: gabung, pisah/ambil, atur/hapus/putar halaman, kompres, gambar-ke-PDF, PDF-ke-gambar; editor teks/tanggal/gambar tanda tangan; Scan Dokumen dari foto | Konversi Word/Excel, DOCX transkrip, perubahan teks asli, formulir dan tanda tangan digital bersertifikat; OCR tersedia terpisah |
| Research / Teaching | Belum ada engine generatif atau alur paper/materi ajar | Ekstraksi sumber, engine, evaluasi Bahasa Indonesia, editor, dan ekspor |
| Developer Toolbox | Belum ada toolbox tersebut | Utility browser sederhana dahulu; isolasi Regex dan preview Markdown wajib |
| Video & Subtitle | Video Studio potong/kompres MP4, crop/rasio, hapus latar, subtitle otomatis multilingual, edit teks/waktu, SRT dan MP4 subtitle permanen | Rasio bebas/crop bergerak, impor SRT/VTT, terjemahan dan live caption |
| Studio Presentasi | Perekaman layar/webcam/mikrofon, jeda/lanjut, cadangan browser, MP4 lokal, latihan dengan naskah berjalan dan target durasi | Evaluasi otomatis isi/suara presentasi belum tersedia |
| OCR & Extraction | OCR Studio gambar/PDF scan, bahasa Indonesia/Inggris, preview/editor per halaman, koreksi tersimpan, salin/TXT | Ekstraksi tabel terstruktur, OCR tulisan tangan, searchable PDF dan ekspor DOCX belum termasuk |
| Utilities | Impor/preview CSV khusus produk sudah ada | Analyzer CSV umum dan utility lainnya adalah fitur baru; jangan menganggap importer produk sebagai parser CSV umum |
| Alur riset produk | Scraping Shopee, impor CSV ke katalog, perbandingan dan sentimen pralatih | Pertahankan route, data, dan navigasinya saat kategori tools diperluas |
| Riwayat pekerjaan | Daftar job, status, pembatalan, hapus hasil, retensi tujuh hari | Favorites dan recently used adalah preferensi tambahan, bukan alasan membuat riwayat job kedua |

### 0.3 Temuan audit sebelum implementasi

1. **Acuan arsitektur lama dapat mengarahkan ke proyek lain.** `docs/ARCHITECTURE_DAN_STRUKTUR_FOLDER.md:7` dan `:68` menyebut stack serta direktori klasifikasi katarak; manifest aktual memakai PyTorch dan SQLite. Perlakukan dokumen itu sebagai referensi historis; jangan memigrasikan stack berdasarkan contoh tersebut.
2. **Backlog awal menduplikasi kemampuan yang sudah ada.** Bukti: `apps/api/src/removebg/application/transcription.py:80`, `apps/web/components/transcript-workspace.tsx:274`, dan `apps/web/components/job-activity-center.tsx:25`. Penghapus latar, transkrip, ekspor subtitle, serta job history diperluas, bukan dibuat ulang. Status backlog telah dipisahkan antara tersedia, sebagian, dan baru.
3. **Upload media tidak langsung mendukung dokumen.** `apps/api/src/removebg/api.py:37` hanya mengizinkan video/foto/transkripsi; `:601` membatasi jenis job. PDF memerlukan validasi dan operasi yang sesuai. Jangan mengirim PDF sebagai jenis foto/video, atau menerapkan batas upload media 20 GB pada tool dokumen.
4. **Alur PNG transparan dapat kehilangan alpha jika helper foto dipakai ulang.** `apps/api/src/removebg/infrastructure/media.py:50` mengubah input menjadi RGB; perilaku ini sesuai untuk input model yang ada. Editor baru harus mempertahankan RGBA pada PNG/WebP, dan meminta warna latar saat mengubah ke JPEG. Jangan mengubah kontrak input model hanya untuk menambahkan converter.
5. **Rekaman panjang belum mempunyai batas resource yang cukup tegas.** `apps/api/src/removebg/application/transcription.py:27` membaca semua frame WAV; `apps/api/src/removebg/infrastructure/youtube_transcription.py:60` mengonversi sumber tanpa batas durasi eksplisit. Tetapkan/validasi durasi sebelum decode dan ukur RAM, disk, pembatalan, serta perilaku file panjang sebelum menjanjikan transkripsi rekaman panjang. Risiko kehabisan resource ditinjau dari kode; crash besar sengaja tidak dipicu.
6. **Model yang ada belum menyediakan ringkasan generatif.** Whisper menghasilkan transkrip, sedangkan `apps/api/src/removebg/modules/decision_support/integrations/ml/sentiment_predictor.py:23` memakai sequence classifier. Keduanya tidak menyediakan ringkasan/action items. Fitur generatif menunggu pilihan engine, uji Bahasa Indonesia, batas panjang konteks, dan kebijakan pengiriman data. Hasil harus merujuk versi koreksi transkrip; koreksi baru membuat ringkasan lama ditandai perlu diperbarui.
7. **Utility browser tetap memerlukan pembatasan dan isolasi.** Regex perlu worker yang bisa dihentikan dan batas waktu/input; Markdown perlu penanganan HTML/URL tak aman; UUID/password memakai keacakan kriptografis; API Request Builder mengikuti batas CORS dan tidak boleh menambahkan proxy backend bebas. Ini persyaratan desain fitur baru, bukan klaim ada celah yang sudah dieksploitasi.
8. **Status, navigasi, dan privasi harus mempertahankan kontrak MyTools.** Status `partial` sudah dipakai job media/scraping (`apps/web/components/job-activity-center.tsx:9`); jangan diganti menjadi gagal tanpa hasil. Navigasi harus tetap menyertakan downloader, scraping dan analisis produk. HTTP loopback lokal tidak disamakan dengan layanan publik; persetujuan eksplisit tetap diperlukan sebelum konten dikirim ke provider eksternal.

### 0.4 Kriteria penerimaan tambahan

- Sebelum mengaktifkan tool baru, dokumentasikan batas byte, dimensi/halaman/durasi, jumlah file batch, dan batas total output. Angka final ditentukan dengan uji sintetis pada perangkat target; tidak mewarisi batas 20 GB secara otomatis.
- Image Studio: uji rasio aspek, orientasi foto, alpha PNG/WebP, JPEG tanpa alpha, ukuran output, input rusak, pembatalan batch, dan pembersihan object URL. Kualitas kompresi bukan janji ukuran selalu mengecil.
- PDF: uji jumlah/urutan halaman, file kosong/rusak/terenkripsi, batas total halaman, karakter/font, serta pembukaan output. Merge/split/rotate tidak diam-diam melakukan OCR atau rasterisasi semua halaman.
- Ekspor DOCX harus menghasilkan paket DOCX valid; mengganti ekstensi file teks tidak memenuhi kriteria. Ekspor CSV tetap memakai proteksi formula spreadsheet yang sudah ada.
- Ringkasan tidak menimpa transkrip; sumber transkrip dan hasil generatif disimpan terpisah. Konten dokumen/rekaman diperlakukan sebagai data, bukan instruksi untuk menjalankan tool atau mengirim informasi.
- Pertahankan pembatalan, hasil parsial, penghapusan yang menolak job aktif, kebijakan unggahan sementara, dan retensi hasil. Keputusan menyimpan paper/catatan permanen memerlukan kebijakan terpisah dari job sementara.

### 0.5 Pemeriksaan dan batas audit awal (sebelum implementasi Image/PDF/OCR Studio)

- Ditinjau statis: seluruh blueprint, dokumentasi terkait, manifest, static export, navigasi, upload/job API, koreksi transkrip, pipeline transkripsi/foto, penyimpanan katalog dan adapter model terkait.
- Dijalankan pada audit ini: seluruh **136 tes backend lulus** dengan data/adapter pengujian; pemeriksaan **TypeScript tanpa emit lulus**. Ada satu warning deprecation dari Starlette/AnyIO.
- Tidak dijalankan: build ulang, scraping/live request produksi, pengiriman konten ke provider, instalasi library baru, uji GPU/rekaman panjang, serta uji runtime fitur PDF/OCR/generatif yang belum diimplementasikan.
- Putusan: layak sebagai roadmap setelah penyesuaian ini; **mulai dari Image Studio dasar**, kemudian PDF Toolbox dasar. Hasil tes existing tidak membuktikan fitur baru sudah siap.

### 0.6 Implementasi Image Studio dasar

Tersedia melalui `/image-studio/` dan navigasi semua halaman. File lokal diproses di browser, tanpa library atau layanan AI tambahan. Hasil hapus latar foto dapat diteruskan melalui tombol **Lanjut ke Image Studio**; file dibaca dari job API lokal yang sama.

- Satu gambar diam per proses, PNG/JPG/WebP, maksimal 20 MB, 20 megapiksel dan 8.192 piksel per sisi. Isi file dan dimensi diperiksa sebelum decode.
- Resize dengan rasio terkunci atau bebas, preset persentase, konversi, serta kualitas JPG/WebP. PNG tidak menampilkan pengaturan kualitas lossy.
- Orientasi EXIF ditangani saat decode; alpha dipertahankan untuk PNG/WebP. JPG memakai warna latar yang dipilih.
- Preview sebelum/sesudah menampilkan dimensi, ukuran, dan perubahan ukuran aktual. Format unduhan diperiksa agar fallback encoder tidak diberi ekstensi yang keliru.
- Perubahan pengaturan membatalkan hasil lama; reset/pergantian gambar mengabaikan operasi yang sudah usang dan melepas bitmap/object URL.
- Hasil hanya ada di tab sampai diunduh. Gambar asli tidak ditimpa. Animasi, batch, crop, dan pelestarian penuh metadata/profil warna belum termasuk.
- Regresi browser tersimpan di `scripts/test_image_studio.py`: unduhan nyata, alpha, warna latar, rasio, kualitas, orientasi EXIF, tiga varian WebP, 20 MP, input rusak/batas resource, kegagalan encoder/preview, race/reset, mobile, dan penerusan hasil foto. Tes memakai gambar sintetis dan API fixture lokal; tidak menjalankan model penghapus latar.

### 0.7 Implementasi PDF Studio

Modul **PDF Studio** tersedia di `/pdf-studio/`. Sembilan alat mencakup merge, split per halaman/rentang (ZIP), extract, reorder, delete, rotate, compress lossless/seimbang, images-to-PDF, dan PDF-to-PNG/JPG (ZIP). Tombol hanya ditampilkan untuk operasi yang benar-benar tersambung ke engine.

Backend memakai pypdf 7.2.0 dan pypdfium2 5.15.2. Gunakan upload kind/job kind `pdf`, validasi khusus PDF, registrasi file, pembatalan, penghapusan dan retensi existing. PDFium diakses dengan mutex karena tidak thread-safe. Preview halaman pertama berupa gambar, bukan penyisipan PDF aktif.

Batas awal: 25 MB/file, 100 MB total input, 10 file, 200 halaman/job, 200 MB hasil termasuk preview, disk kosong minimal 512 MB. Input gambar maksimal 20 MP/8.192 piksel per sisi. Render maksimal 16 MP/halaman dan 80 MP total, dengan pilihan resolusi terbatas. Nomor/rentang divalidasi sebelum job disimpan; file terkunci, formulir interaktif, tanda tangan digital, file rusak/kosong ditolak. File asli tidak ditimpa.

Mode kompresi tanpa penurunan kualitas mengoptimalkan stream/objek. Mode seimbang dapat mengubah kualitas gambar tertentu; tidak merasterisasi seluruh halaman. Jika hasil lebih besar, berikan salinan sumber dengan pesan yang jujur. DOCX/Word/Excel, OCR, edit teks dan tanda tangan belum termasuk. Bookmark/lampiran/fitur khusus tidak dijamin tetap sama setelah perubahan halaman.

Tes backend `apps/api/tests/test_pdf_studio.py` memakai PDF/gambar sintetis untuk memeriksa isi/urutan, alpha, rotasi, ZIP, render, kompresi, batas input/output, penolakan dokumen, pembatalan, cleanup dan alur API. `scripts/test_pdf_studio.py` menjalankan UI dengan startup/API asli dalam salinan sementara dan port terpisah.

Verifikasi setelah implementasi: 163 tes backend lulus (satu warning deprecation Starlette/AnyIO), build static export dan TypeScript lulus, seluruh sembilan operasi lulus uji browser dengan unduhan nyata/API lokal asli, serta regresi Image Studio tetap lulus. Preview PDF sintetis dan tampilan desktop/mobile diperiksa; tidak ada koneksi eksternal atau perubahan file sumber selama uji browser. Kompatibilitas seluruh variasi PDF kompleks dan browser selain Chrome belum diverifikasi.

### 0.8 Implementasi OCR Studio

Tersedia di `/ocr-studio/` melalui **Dokumen → OCR Studio**. Input satu gambar PNG/JPG/WebP diam atau PDF scan biasa. Bahasa Indonesia memakai model `id+en`, Inggris memakai `en`; engine EasyOCR 1.7.2 dengan CRAFT/gen2 berjalan di CPU, menggunakan PyTorch existing. Model resmi disimpan di `models/easyocr`, diperiksa integritas/tensor-only sebelum dimuat, dan unduhan memakai timeout, pembatalan, serta penggantian file atomik. Hanya aset model yang diunduh; dokumen tetap lokal.

Gunakan upload/job kind `ocr` serta validasi/preview PDF Studio. Pilihan halaman mempertahankan urutan masukan, maksimal 20 halaman per pekerjaan; PDF dirender per halaman pada 150/200/300 DPI dengan mutex PDFium. Rotasi manual tersedia bila teks tidak tegak. Gambar diproses dengan orientasi EXIF dan latar putih untuk alpha.

Hasil per halaman memuat teks, koordinat/skor model dan preview diperkecil. JSON/TXT asli tetap terpisah dari koreksi. Editor memiliki penyimpanan eksplisit, rollback bila disk gagal, pemulihan teks asli, buang perubahan, clipboard halaman aktif dan ekspor TXT seluruh isi editor. Koreksi bertahan setelah reload; perubahan belum tersimpan menghalangi penggantian sumber dan memicu peringatan saat meninggalkan halaman. Penggantian sumber tidak boleh merender hasil lama dengan referensi job kosong.

Batas: 25 MB/file, input gambar 20 MP/8.192 px per sisi, render PDF 16 MP/halaman dan 80 MP total, 20 halaman dipilih, 200 ribu karakter/halaman, 2 juta karakter total, 10 ribu blok, hasil 100 MB; disk kosong minimal 512 MB. PDF input mengikuti validasi PDF Studio. Hasil mengikuti retensi tujuh hari, salinan upload dibersihkan setelah job, dan file sumber perangkat tidak ditimpa. Tabel/kolom/tulisan tangan/ejaan memerlukan pemeriksaan; skor model tidak menyatakan akurasi. Searchable PDF, DOCX dan rekonstruksi tabel belum termasuk.

Tes modul ada di `apps/api/tests/test_ocr_studio.py`; regresi browser dengan model nyata dan PDF scan tanpa lapisan teks ada di `scripts/test_ocr_studio.py`. Script memakai salinan aplikasi/API pada port sementara, cache model resmi, dan data sintetis. Semua 177 tes backend lulus setelah penambahan OCR, termasuk regresi koreksi transkrip.

---

### 0.9 Implementasi Audio Studio dasar

Tersedia di `/audio-studio/` melalui Produksi Media. Tiga alat: video ke audio, potong audio dengan detik pecahan/posisi pemutar, dan konversi MP3/WAV/M4A/FLAC. Gunakan upload/job kind `audio`, worker serial serta retensi/pembatalan existing. FFmpeg dari imageio-ffmpeg dan PyAV existing; tidak ada dependensi/model baru. Pemrosesan dan pratinjau tetap lokal. Hanya trek audio pertama yang diproses; playlist dan protokol jaringan dikecualikan pada probe serta konversi.

Batas: satu sumber 500 MB, durasi terbaca maksimal dua jam, 1–8 kanal dan sample rate 8–192 kHz. Hasil 48 kHz/maksimal stereo, WAV PCM 16-bit, MP3/AAC dengan bitrate pilihan dan FLAC. Potongan minimal 0,1 detik dienkode ulang agar akurat, tanpa mengubah sumber. Hasil maksimal 1 GB dan proses maksimal 20 menit; disk harus menyediakan perkiraan ukuran PCM hasil (maksimal 1 GB) plus 256 MB. Estimasi WAV berlebih ditolak di awal. Metadata sumber tidak disalin. Kualitas yang sudah hilang pada sumber tidak dapat dipulihkan dengan konversi.

Unggahan dipratinjau melalui media native dengan dukungan HTTP Range; format yang tidak didukung browser diberi petunjuk konversi. Hasil diputar dan diunduh dari job API yang sama. Pergantian sumber mengabaikan respons usang; job menerima kepemilikan salinan unggahan setelah diterima, dan worker melepasnya setelah selesai/gagal/batal. Pembatalan menghentikan subprocess serta membersihkan direktori hasil milik proses tersebut. Hasil/riwayat mengikuti retensi tujuh hari, dan dapat dibuka setelah reload.

AAC mentah/MP3 VBR dapat memiliki estimasi durasi header yang meleset jauh. Saat unggah, jumlahkan durasi paket secara streaming tanpa memuat semua sampel ke RAM. Pemotongan dilakukan setelah decoder membaca sumber, agar seek berdasarkan perkiraan bitrate tidak memilih bagian yang salah. Uji sintetis AAC 30 detik dengan header terbaca 123 detik menjadi regresi khusus durasi dan isi potongan.

Tes modul: `apps/api/tests/test_audio_studio.py`; regresi lintas UI/API/startup: `scripts/test_audio_studio.py` memakai aplikasi terisolasi dan media sintetis. Batch, merge, fade, normalisasi volume, pemilihan trek, dan downloader musik belum termasuk. Batas maksimum adalah pengaman, bukan bukti seluruh file berukuran/durasi maksimum telah diuji.

Verifikasi akhir: seluruh **216 tes backend lulus**, termasuk 39 kasus Audio Studio; satu warning deprecation Starlette/AnyIO existing. Build static export dan TypeScript tanpa emit lulus. Browser Chrome dengan API asli menguji tiga operasi, empat format/unduhan/pemutar, isi potongan pecahan detik, pembatalan FFmpeg, reload/riwayat, pemulihan file rusak/job atau hasil hilang, dan viewport 320–1440 piksel. Uji memakai data sintetis; tidak ada koneksi eksternal, perubahan file sumber, atau intervensi pada aplikasi pengguna selama uji browser. AAC, MP3 VBR tanpa Xing, OGG, OPUS, WMA serta resampling/downmix diuji melalui FFmpeg nyata. File penuh 500 MB/dua jam dan browser selain Chrome belum diuji.

### 0.10 Implementasi Video Studio dasar

Tersedia di `/video-studio/`, melalui Produksi Media, memakai upload/job kind `video-studio`. Potong dengan detik pecahan/posisi pemutar serta pratinjau rentang; kompres dengan preset Lebih kecil (CRF 28, hingga 720p), Seimbang (CRF 23, hingga 1080p), Kualitas lebih tinggi (CRF 20, hingga 1080p). Output MP4 H.264/AAC, audio maksimal stereo 48 kHz, bitrate 128/160/192 kbps menurut preset. Potong memakai CRF 18/192 kbps. Video tanpa audio tetap tanpa audio. Ukuran dan penghematan aktual ditampilkan; kompresi tidak menjanjikan selalu lebih kecil.

FFmpeg/PyAV existing, tanpa paket/model baru. Pengendali subprocess dibagi dengan Audio Studio di `infrastructure/local_media_process.py`, mempertahankan pembatalan, progress, timeout, batas output, dan pembersihan log. Pemotongan setelah decoder berjalan memastikan waktu akurat hingga presisi frame. Rasio dipertahankan saat mengecilkan, tanpa upscale; normalisasi SAR, autorotasi ponsel dan dimensi genap ditangani sebelum enkode. Output 8-bit SDR; transparansi/subtitle/metadata sumber tidak dipertahankan. HDR/BT.2020 dan rotasi nonkelipatan 90° ditolak.

Batas sumber satu MP4/MOV/MKV/AVI/WebM, 500 MB, durasi 0,1 detik–30 menit, 1–60 fps, 8,3 MP dan 3.840 piksel per sisi. SAR 0,25–4 diperbolehkan bila tampilan tidak melebihi batas. Rentang potong minimal 0,1 detik atau satu frame, mana yang lebih panjang. Hasil maksimal 1 GB, proses maksimal 20 menit; sediakan 1,25 GB disk kosong. Probe dan FFmpeg hanya mengizinkan demuxer video mandiri serta protokol file/pipe, tanpa playlist/jaringan.

Pemutar sumber/hasil, unduhan, pembatalan, reload/riwayat, hilangnya job/hasil, pergantian sumber dan error input ditangani. Pemutar dihentikan serta sumber media dilepas saat diganti/ditinggalkan. Worker serial dan kepemilikan unggahan mengikuti kontrak existing; job aktif tidak boleh dihapus/dipakai ulang. Hasil mengikuti retensi tujuh hari, file asli tetap utuh.

Tes: `apps/api/tests/test_video_studio.py`, regresi Audio Studio untuk pengendali bersama, dan `scripts/test_video_studio.py` dengan aplikasi/API asli terisolasi. Crop/rasio khusus, batch/merge, deinterlace khusus, subtitle/burn-in dan ekspor transparan belum termasuk. File penuh 500 MB/30 menit/4K dan browser selain Chrome belum diuji.

Verifikasi akhir: **247 tes backend lulus**, termasuk 31 kasus Video Studio dan 39 kasus Audio Studio; satu warning deprecation Starlette/AnyIO existing. Build static export dan TypeScript tanpa emit lulus, 91 dependensi terpasang kompatibel tanpa penambahan paket. Uji browser Video Studio dan regresi Audio Studio lulus dengan API asli serta unduhan file nyata. Potongan berisi tepat 13 frame biru/0,65 detik dan audio 880 Hz dari segmen yang dipilih. Pratinjau rentang, pelepasan pemutar lama, tiga preset, ukuran aktual, video tanpa audio, pembatalan FFmpeg, reload/riwayat, input rusak, job/hasil hilang, viewport 320–1440 dan tampilan desktop/mobile diperiksa. Tidak ada perubahan sumber sintetis, error JavaScript atau koneksi eksternal pada uji browser; aplikasi/data pengguna tidak disentuh.

### 0.11 Video Studio: rasio, crop dan latar

Tab Rasio & crop memakai operasi `reframe` pada upload/job Video Studio yang sama. Rasio tetap: 9:16 = 1080×1920, 16:9 = 1920×1080, 1:1 = 1080×1080, 4:5 = 1080×1350. Crop memenuhi bingkai dengan posisi horizontal/vertikal 0–100%; mode pad menjaga seluruh gambar dan menerima warna RGB enam digit. Crop tetap sepanjang video. Video kecil diperbesar; enkode ulang tidak memulihkan detail sumber. Tombol ekspor membuat MP4 baru, dengan audio/retensi/batas/pembatalan existing.

Pratinjau dapat digeser dengan mouse/sentuhan, tombol panah (Shift 10 langkah, Home pusat) atau penggeser posisi. Pemutar/seek terpisah dari gambar yang di-crop agar kontrol tidak ikut terpotong. Garis sepertiga hanya petunjuk pratinjau. Posisi baru dibatasi pada tepi sumber; sumbu tanpa ruang crop dinonaktifkan. Penggantian sumber memusatkan ulang posisi, pengaturan hasil tersimpan dalam metadata job dan dipulihkan setelah reload.

Normalisasi SAR memakai ukuran piksel genap, kemudian rotasi eksplisit 0/90/180/270° dan penghapusan rotasi metadata agar tidak diputar dua kali. Crop dilakukan sebelum pembesaran sehingga sumber sangat lebar/tinggi tidak menghasilkan intermediate skala raksasa. Pad dirender pada kanvas target dengan koordinat genap. Algoritma geometry dipakai oleh FFmpeg dan dicerminkan di `features/video-studio/framing.ts`; metadata `framing_geometry` memungkinkan verifikasi lintas UI/API. Validasi rasio/mode, angka posisi finite 0–100 dan warna dilakukan sebelum sumber dipesan oleh job.

Verifikasi: **279 tes backend lulus**, termasuk 32 kasus framing baru serta 31 regresi Video Studio dasar; satu warning deprecation Starlette/AnyIO existing. Build static export dan TypeScript tanpa emit lulus. Uji browser/API asli dalam salinan terisolasi lulus untuk tiga operasi Video Studio, drag mouse, input sentuh nyata, keyboard, pemutar, seluruh rasio, warna pad, reload/riwayat, pembatalan, input rusak dan hasil/job hilang. Piksel pratinjau CSS aktual dibandingkan dengan frame MP4 unduhan pada empat rasio crop dan pad berwarna, dalam toleransi enkode video; geometry server/browser sama. Uji backend juga membandingkan isi gambar pada delapan kombinasi rasio/mode, posisi tepi, serta rotasi 90/180/270° dengan SAR nonstandar. Desktop/mobile 320–1440 diperiksa; tidak ada perubahan sumber sintetis, error JavaScript atau koneksi eksternal pada uji browser.

Belum termasuk rasio bebas, crop animasi/pelacakan objek, blur latar, subtitle, ekspor transparan, atau gabungan beberapa operasi sekaligus. Hasil dapat diunduh lalu dipilih sebagai sumber langkah berikutnya. File penuh 500 MB/30 menit/4K dan browser selain Chrome belum diuji.

### 0.12 Image Studio: foto di bawah batas KB

Tambahkan mode Batas ukuran file pada Image Studio existing, dengan tombol langsung Foto maksimal 500 KB dan URL `/image-studio/?mode=target`. Preset 100/200/300/500/1.000 KB serta batas bilangan bulat 1–20.000 KB. Batas memakai 1 KB = 1.000 byte supaya hasil 500 KB juga berada di bawah validator yang memakai 512.000 byte. Ini target ukuran berkas dari kebutuhan pengguna, bukan klaim preset persyaratan resmi CPNS.

Pemrosesan sepenuhnya di browser, tanpa dependensi/API baru. Ekspor JPG dengan warna latar untuk alpha. Coba kualitas 92%, lalu 65%; bila kualitas rendah memenuhi batas, cari kualitas 66–91% secara terbatas. Jika belum memenuhi, perkecil dimensi secara proporsional dari bitmap asli, kemudian ulangi. Maksimal 12 percobaan dimensi; pencarian hanya mengembalikan blob yang benar-benar berada di bawah batas. Pesan gagal diberikan bila batas belum tercapai, tanpa tautan unduhan yang keliru. Input/dimensi mengikuti batas existing 20 MB/20 MP/8.192 piksel.

Hasil memuat byte aktual/batas, dimensi aktual dan parameter kualitas, dengan pratinjau sebelum/sesudah. Tidak ada crop/ubah rasio otomatis. Mode manual tetap tersedia. File asli tetap utuh; foto kecil bisa tetap pada dimensi semula bila penyesuaian kualitas cukup. Ini tidak memverifikasi dimensi, jenis foto, dan seluruh persyaratan formulir. Hasil target dan sumber tetap hanya pada tab sampai diunduh; URL mempertahankan mode tanpa menyimpan gambar. Penggantian sumber/reset membatalkan percobaan berikutnya dan mengabaikan hasil encode usang, serta melepas bitmap/object URL.

Verifikasi frontend: build static export dan TypeScript tanpa emit lulus. `scripts/test_image_studio.py` menjalankan seluruh regresi lama dan tambahan target dengan Chrome serta media sintetis. JPG hasil diunduh dan dibuka dengan Pillow; ukuran aktual 500/200/100/60 KB dibuktikan memenuhi batas desimal, termasuk pengurangan dimensi, rasio, pencarian kualitas tanpa resize, EXIF, alpha menjadi latar putih, batas invalid/tidak tercapai, pembatalan saat encode, sumber tidak berubah, cleanup, reload mode dan viewport 320–1440. Tidak ada unggahan/koneksi eksternal atau error JavaScript pada uji browser. Backend tidak diubah pada tahap ini; suite backend tidak dijalankan ulang. Browser selain Chrome dan kelulusan formulir produksi tidak diuji.

### 0.13 PDF Studio: isi teks, tanggal, dan gambar tanda tangan

Editor tersedia di `/pdf-studio/editor/` melalui kartu **Isi & tanda tangan**. Pilih PDF biasa dan opsional satu PNG tanda tangan, pilih halaman/lokasi, tambahkan teks atau tanggal, lalu tempatkan elemen dengan mouse, sentuhan, tombol panah atau koordinat persentase. Ukuran/warna teks dan ukuran gambar dapat diubah; tersedia zoom 100–200%, undo/redo, daftar elemen lintas halaman dan ekspor PDF baru. PNG mempertahankan rasio dan transparansi. Teks tambahan dapat dipilih pada hasil; konten asli tidak dirasterisasi dan sumber tidak ditimpa.

Backend/job/upload kind `pdf-editor` memakai pypdf/PDFium existing serta ReportLab 4.4.9 dengan font Vera yang dibundel. Satu tambahan dependency kompatibel dengan Pillow dan stack GPU existing. Pratinjau dan ekspor berbagi metrik font; posisi dihitung dari halaman tampak dengan rotasi 0/90/180/270°, CropBox dan UserUnit. Satu canvas bersama menghindari duplikasi gambar tanda tangan pada setiap halaman. Validasi dilakukan sebelum menerima job dan saat memproses; kegagalan/cancel membersihkan hasil tidak lengkap, reservation dan salinan unggahan. Proteksi host/origin/mutasi API existing tetap berlaku.

Batas: PDF 25 MB/200 halaman, PNG diam 5 MB/4 MP/4.096 piksel per sisi, 100 elemen, teks 500 karakter/10 baris per elemen dan 10.000 karakter total, ukuran 6–96 pt. Semua elemen harus muat di halaman. Font Latin/Indonesia/simbol umum; karakter tanpa glyph ditolak, bukan diekspor kosong. Hasil 200 MB termasuk preview dan disk kosong minimal 512 MB. PDF terkunci, formulir interaktif dan PDF bertanda tangan digital ditolak mengikuti validasi existing. Penambahan gambar tanda tangan tidak menyediakan sertifikat digital atau mengubah teks asli PDF.

Draf privat berada di memori tab; perubahan menghalangi penggantian sumber dan memicu peringatan sebelum meninggalkan halaman. Setelah job diterima, snapshot sumber/elemen memungkinkan **Buka kembali draf** pada status terminal selama tab tetap terbuka, termasuk untuk memperbaiki kegagalan. Reload/penutupan tab menghilangkan draf; hasil job dan riwayat mengikuti retensi tujuh hari. Tidak ada penyimpanan PNG tanda tangan pada localStorage.

Verifikasi: **314 tes backend lulus**, termasuk **35 tes editor baru**, dengan satu warning deprecation Starlette/AnyIO existing. Build static export, TypeScript tanpa emit, dan pemeriksaan kompatibilitas 92 package lulus. Uji browser dengan API/startup asli pada salinan sementara lulus untuk editor serta seluruh sembilan alat PDF existing. Kasus editor mencakup teks Unicode, input ukuran bertahap, tanggal, gambar transparan, mouse/sentuh/keyboard, resize, undo/redo, multipage, zoom, penolakan glyph, kegagalan submit, pemulihan dan ekspor ulang draf, reload/riwayat, job hilang serta viewport 320–1540. PDF unduhan diverifikasi untuk teks selectable, posisi/piksel dibandingkan dengan pratinjau, dan dirender dengan PDFium serta Poppler. Kedua halaman hasil serta UI desktop/mobile diperiksa. Tes memakai data sintetis, tanpa mengubah sumber atau data pengguna, tanpa error JavaScript/koneksi eksternal pada uji browser. Kompatibilitas semua PDF kompleks, pembaca PDF lain dan browser selain Chrome belum diuji.

### 0.14 Scan Dokumen dari foto

Tersedia di `/scan-dokumen/` melalui navigasi **Dokumen → Scan Dokumen**, dengan upload/job kind `document-scan`. Alur: tambahkan foto JPG/PNG/WebP diam, pilih halaman, geser empat sudut manual, periksa pelurusan perspektif, pilih warna/abu-abu diperjelas/hitam putih, putar hasil bila perlu, susun urutan dan ekspor PDF baru. Input mouse, sentuhan, keyboard dan koordinat persentase tersedia. Pratinjau usang disembunyikan saat pengaturan berubah; respons usang diabaikan dan object URL dibebaskan. Sudut cekung/bersilangan/terlalu kecil menghalangi ekspor.

Engine memakai Pillow, NumPy dan ReportLab existing tanpa dependency/model baru. Homografi invers memetakan bidang dokumen ke persegi panjang; resolusi mengikuti sisi berlawanan terpanjang dengan batas 3.000 piksel. EXIF dikoreksi sebelum menentukan koordinat, alpha diisi putih. Mode abu-abu memakai autocontrast; mode hitam putih memakai ambang lokal dengan penjagaan area gelap. Gambar diproses per halaman dan diekspor JPEG kualitas tinggi pada 150 DPI dalam PDF; rasio mengikuti dokumen, tanpa pemaksaan A4 atau lapisan teks OCR.

Batas: 1–10 foto, 25 MB/file/100 MB total, 20 MP dan 8.192 piksel per sisi sumber, minimal sisi 64 piksel. Area minimal 1% dan panjang setiap sisi pilihan minimal 32 piksel. Hasil maksimal 40 MP total dan 200 MB termasuk preview; disk kosong minimal 512 MB. Validasi diulang di worker. Preview diproses serial, tidak disimpan sebagai file hasil permanen; sumber dibaca aman sebelum cleanup unggahan. Job memakai antrean, reservation, cancellation, registrasi file, proteksi API lokal dan retensi tujuh hari existing. Hasil sebagian dibersihkan bila proses gagal/dibatalkan; sumber perangkat tidak ditimpa.

Draf hanya di memori tab, memicu peringatan sebelum meninggalkan halaman. Gagal submit mempertahankan halaman/sudut; snapshot memungkinkan pemulihan setelah status terminal selama tab terbuka. Mulai foto baru saat snapshot masih tersedia mengharuskan membuka kembali atau membuang draf secara eksplisit. Reload hanya memulihkan hasil pekerjaan. Hasil dapat diteruskan di tab baru ke OCR atau editor PDF melalui ID job lokal yang divalidasi, tanpa menerima URL berkas arbitrer; PDF maksimal 25 MB. Kompresi memakai alur unduh lalu pilih file pada PDF Studio existing.

Regresi khusus ada di `apps/api/tests/test_document_scanner.py` dan `scripts/test_document_scanner.py`. Backend mencakup skew/warna/rotasi, mode tulisan, format, EXIF/alpha, input rusak/animasi/batas, disk/write failure, pembatalan sebelum/saat kerja, cap output, reservation, restore dan cleanup. Browser memakai startup/API asli di salinan sementara dan foto sintetis; mencakup mouse/sentuh/keyboard, koordinat invalid, mode/rotasi, urutan, failed-submit, preview dibandingkan dengan gambar dalam PDF, render Poppler, pemulihan/ekspor ulang draf, reload/riwayat/job hilang, penerusan ke OCR/editor serta viewport 320–1540. Dua halaman PDF dan tampilan desktop/mobile diperiksa secara visual.

Verifikasi tahap ini: **348 tes backend lulus**, termasuk **34 tes Scan Dokumen**, dengan satu warning deprecation Starlette/AnyIO existing. Build static export dan TypeScript tanpa emit lulus. Regresi browser Scan Dokumen, editor PDF existing, dan OCR dengan model lokal Indonesia/Inggris lulus setelah integrasi penerusan sumber scan; tidak ada dependency baru. Uji OCR memeriksa koreksi/reload, TXT/clipboard, kegagalan simpan, urutan PDF scan, halaman kosong dan recovery sumber.

Belum termasuk deteksi sudut otomatis, kamera langsung, penghilangan bayangan penuh, pemulihan blur, OCR otomatis atau searchable PDF. Kualitas bergantung pada foto dan posisi sudut; mode hitam putih dapat menghilangkan detail tipis/berwarna. Browser selain Chrome, ponsel fisik dan validasi portal administrasi produksi belum diuji.

### 0.15 Studio Presentasi: tahap perekaman dasar

Penyempurnaan arah webcam: pilihan Normal/Cermin dapat diubah saat pratinjau dan dikunci selama merekam. CSS hanya mencerminkan video webcam; worker memakai hflip pada sumber webcam yang sesuai, termasuk webcam saja, tanpa mencerminkan materi layar. Flag disimpan pada metadata cadangan dan dipakai kembali setelah reload/pemulihan. Field baru opsional untuk cadangan lama; default Normal menjaga perilaku lama. File mentah tidak ditransformasi. Uji tambahan memakai sumber dua warna yang tidak simetris untuk memastikan arah piksel keluaran, kedua mode, materi layar utuh, dan penolakan flag invalid. Verifikasi terbaru: 379 tes backend lulus (31 tes presentasi), build/TypeScript dan regresi browser nyata dengan sumber sintetis lulus, termasuk pemulihan arah dari cadangan. Kamera fisik tetap belum diuji langsung.

Route `/presentation-studio/`, job/upload kind `presentation`. Pilihan sumber layar/jendela/tab melalui dialog browser, opsional webcam/mikrofon/audio sumber, webcam saja, pratinjau, pemilihan perangkat setelah izin, empat sudut webcam dan ukuran 20/25/30%, level suara, mute, jeda/lanjut, stop dan unduh. Audio layar bergantung pada dukungan browser/OS dan izin sumber aktual; UI menampilkan audio yang benar-benar tersedia. Tidak ada kamera/layar yang diakses sebelum tombol pengguna ditekan. Pratinjau tidak diputar ke speaker.

MediaRecorder native merekam sumber utama dan webcam secara terpisah, sehingga proses merekam tidak bergantung pada rendering canvas/pratinjau saat tab berada di belakang. Web Audio mencampur mikrofon/audio sumber pada trek utama. Sumber yang ended menghentikan semua recorder; mute sumber selama 10 detik menghentikan sesi dengan pemberitahuan. Pause/resume diterapkan pada kedua recorder; durasi aktif memakai jam monotonic, bukan hitungan chunk. Aktivasi audio memiliki timeout; sesi terlalu singkat tanpa data utama diberi pesan. Streaming sumber tetap dapat terganggu oleh browser/OS dan penutupan/lock perangkat.

IndexedDB menyimpan metadata dan chunk secara atomik per chunk, tanpa localStorage atau pengiriman otomatis ke backend. Rekaman selesai/open dapat dibaca kembali; hasil tersimpan mengikuti browser/origin yang sama sampai dihapus eksplisit. Web Locks mencegah dua sesi merekam bersamaan dan melindungi cadangan dari penghapusan/pembukaan saat sesi lain aktif. Jika penyimpanan gagal, recorder berhenti dan mempertahankan blob di memori tab beserta peringatan sebelum meninggalkan halaman; pengguna dapat mengunduh WebM mentah terpisah. Cadangan tidak menjamin pemulihan potongan terakhir atau bertahan dari pembersihan/eviction data browser.

Tombol buat MP4 mengunggah salinan WebM VP8/VP9 ke aplikasi lokal. Upload memeriksa ukuran, format, dimensi dan frame pertama, sambil menerima durasi streaming yang belum tersedia. Worker FFmpeg existing menormalkan sumber ke 1280×720, menyusun webcam dengan posisi/rasio yang sama dengan pratinjau, mempertahankan audio utama, lalu mengekspor H.264/AAC MP4 30 fps/faststart. Hasil diperiksa ulang dengan inspector Video Studio. Batas protokol/format input, ukuran, durasi, timeout proses, cancel, reservation, cleanup dan proteksi API existing tetap berlaku. Tidak ada dependency/GPU baru.

Batas: 30 menit aktif/60 menit termasuk jeda dan sekitar 400 MB per sesi browser, 500 MB total sumber WebM maksimal 1080p/dua sumber, keluaran 1 GB dan disk kosong minimal 1,25 GB. Hasil API/riwayat bertahan tujuh hari; cadangan browser tetap terpisah. Kegagalan konversi, pembatalan dan penghapusan hasil API tidak menghapus cadangan browser. Hasil dapat diteruskan otomatis ke Video Studio melalui ID job lokal yang divalidasi (maks. 500 MB); transkripsi memakai unduh lalu pilih file agar tidak menjalankan model otomatis.

Verifikasi tahap ini: 368 tes backend lulus, termasuk 20 tes presentasi (geometri empat sudut/ukuran, offset kamera, codec, audio, durasi seekable, input/opsi invalid, disk failure, cancellation, reservation, restore dan cleanup). Build static export dan TypeScript lulus. Regresi browser menggunakan sumber sintetis tanpa mengakses perangkat pengguna, MediaRecorder/AudioContext/IndexedDB nyata, startup/API lokal asli dan unduhan MP4; memeriksa jeda, mute, sumber putus, kuota, dua tab, recovery, geometri/audio dan penerusan Video Studio. Durasi MP4 dibandingkan dengan jam rekaman yang mengecualikan jeda; pemutaran dan seek pada Chrome lulus. Rekaman tanpa audio, perlindungan hapus cadangan lintas tab, peringatan sebelum menutup cadangan memori, serta penghentian akibat AudioContext suspended lulus. Seluruh regresi browser Video Studio existing juga lulus. Desktop dan viewport mobile diperiksa. Dialog OS/perangkat fisik, rekaman penuh 30 menit/400 MB, browser selain Chrome serta akurasi sinkronisasi pada semua hardware belum diverifikasi. Naskah berjalan dan target durasi merupakan tahap latihan berikutnya, tidak dijanjikan pada tahap dasar ini.

### 0.16 Pembuat tanda tangan manual

Pintasan **Dokumen → Buat tanda tangan** dan kartu PDF Studio membuka `/pdf-studio/editor/?draw_signature=1#buat-tanda-tangan`. Pembuat berada langsung di editor PDF; menggambar/mengunduh PNG tidak memerlukan PDF. Tidak menambah route backend, storage, dependency atau koleksi tanda tangan. SVG memakai koordinat tetap 1000×400, goresan round-cap/round-join dan interpolasi kurva yang sama dengan rasterisasi Path2D. Mouse, sentuhan, pena dan keyboard tersedia; stroke menyimpan warna/ketebalannya sendiri.

PNG dirasterisasi 2×, alpha dipindai untuk crop dengan padding, maksimal 2000×800 sebelum dipotong. Garis panduan/kursor tidak diekspor. PNG diteruskan lewat callback ke upload editor existing; tidak melalui sessionStorage/IndexedDB, URL berisi gambar, atau layanan eksternal. Sumber PNG baru tidak mengganti tanda tangan yang sudah ditempatkan; pengguna menghapus elemen terkait terlebih dahulu. Gagal encode/upload mempertahankan goresan, dan versi/lifecycle editor mencegah hasil upload usang mengganti sumber.

Batas: 200 goresan, 20.000 titik, 50 snapshot undo/redo, PNG 5 MB. Area kosong tidak bisa diproses; titik tunggal dirender. Pointer capture menjaga goresan di luar area, input sekunder diabaikan dan cancellation mempertahankan bagian yang sudah dibuat. Resize tidak merasterisasi/mengubah koordinat sumber. Keyboard: panah, Shift+panah, Spasi, Enter, Esc dan shortcut undo/redo. Panel boleh ditutup tanpa membuang draf; reload/penutupan tab menghilangkan draf. Peringatan sebelum meninggalkan halaman berlaku untuk perubahan yang belum diunduh/dipasang.

Verifikasi: build static, TypeScript, pemeriksaan model/geometri/batas, regresi browser pembuat tanda tangan dan editor PDF existing, serta 35 tes backend PDF editor lulus. Browser memakai goresan sintetis, startup/API lokal asli dan PDF unduhan; alpha/warna/crop PNG serta pixel transparan pada hasil PDF diperiksa. Termasuk input mouse/sentuh/keyboard, undo/redo/clear, encode/upload failure, PNG ketika backend tidak tersedia, dot, resize dan integrasi PNG→PDF. Kedua halaman PDF serta UI desktop/mobile diperiksa secara visual. Tidak mengubah sumber atau memakai data pengguna. Backend tidak diubah dan suite lengkap tidak diulang. Pena/ponsel fisik, browser selain Chrome, tipe tanda tangan selain gambar manual dan sertifikat digital belum termasuk.

### 0.17 Studio Presentasi: latihan dengan naskah berjalan

Mode **Latihan presentasi** di `/presentation-studio/?practice=1` menggunakan panel yang sama dengan perekaman existing. Latihan mandiri tidak meminta izin perangkat. Naskah teks biasa maksimal 50.000 karakter, ukuran 20–48 px, gulir 10–100 px/detik, target 0,5–30 menit dengan kelipatan 0,5 menit. Timer memakai waktu monoton dan mengecualikan jeda; target sesi dibekukan sampai selesai, dengan penanda visual saat terlewati tanpa bunyi atau penghentian otomatis. Ringkasan menampilkan durasi serta selisih target.

Gulir mempertahankan pecahan piksel pada kecepatan rendah dan membatasi lonjakan setelah frame tertunda. Mouse/touch/keyboard beralih ke manual; pengguna dapat melanjutkan otomatis atau kembali ke awal. Font berubah sambil mempertahankan progres relatif. Akhir naskah menghentikan gulir, bukan timer. Tab tersembunyi menjeda gulir, bukan jam latihan. Berpindah mode menjeda latihan dan mempertahankan draf di tab.

Mulai merekam mengulang timer/posisi bacaan dan menghubungkan jeda/lanjut ke recorder existing. Mode latihan hanya meminta webcam/mikrofon pilihan; naskah tidak dikomposisikan ke MP4. Penggabungan, cadangan, batas dan retensi rekaman memakai alur existing. Naskah disimpan hanya di memori tab, tidak masuk API/IndexedDB/riwayat; unduh TXT untuk menyimpan. Peringatan meninggalkan halaman berlaku untuk perubahan belum diunduh. Tidak menambah backend, dependency, model atau penyimpanan permanen.

Verifikasi: build static export, TypeScript, pemeriksaan model timer/target/gulir, regresi browser perekaman existing dan `scripts/test_presentation_practice.py` lulus. Latihan tanpa perangkat, pause/resume, scroll pecahan/manual/keyboard/reset/font, target overrun, pergantian mode, TXT, lebar 320–1540 px, jam rekaman bersama, MP4 nyata tanpa gambar naskah, riwayat/reload dan privasi diperiksa. Desktop/mobile diperiksa visual. Server sementara, media sintetis, MediaRecorder/IndexedDB serta API/FFmpeg asli; tidak memakai data/perangkat pribadi atau layanan produksi. Backend tidak berubah dan suite lengkap backend tidak diulang. Perangkat fisik, sesi penuh 30 menit dan browser selain Chrome belum diverifikasi.

### 0.18 Beranda: pencarian alat berdasarkan kebutuhan

Katalog beranda berisi 17 alat/pintasan tersedia, dengan kategori Media, Dokumen, dan Riset & Data. Kartu memuat penjelasan singkat, tautan, dan panduan tiga langkah; tidak menampilkan modul roadmap sebagai alat aktif. Pintasan foto 500 KB, latihan presentasi dan pembuat tanda tangan meneruskan parameter mode existing. Media inline memakai alur existing dan memindahkan fokus ke ruang kerja tanpa reload. Memilih ulang alat yang sama mempertahankan sumber; navigasi media memperbarui URL alat.

Pencarian lokal maksimal 160 karakter memadukan nama/deskripsi/alias, normalisasi Unicode/kapitalisasi/tanda baca/satuan KB, serta pencocokan seluruh kata bermakna. Filter kategori berlaku bersama teks. Contoh pencarian, jumlah hasil, panduan hasil kosong, tombol hapus dan reset penuh tersedia. Ini pencarian kata kunci, bukan AI atau percakapan. Input tidak disimpan atau dikirim ke server. Katalog otomatis terlipat pada URL alat/pekerjaan; pengguna tetap bisa membukanya. Ketika unggahan atau pekerjaan media aktif, tautan pembukaan katalog dikunci tetapi pencarian/panduan tetap tersedia.

Verifikasi: build static export, TypeScript, pemeriksaan model/kelengkapan katalog, `scripts/test_tool_catalog.py`, dan regresi browser Image Studio existing lulus. Termasuk 17 halaman/mode, panduan tiga langkah, Unicode/satuan/alias, filter/hasil kosong/reset, keyboard/fokus, input panjang, pemilihan foto yang bertahan, penguncian saat upload/pekerjaan, deep link dan tata letak 320–1440 px; desktop/mobile diperiksa visual. Tes memakai server statis sementara, respons API dan foto sintetis. Backend/dependency tidak berubah; engine GPU, layanan luar, seluruh suite backend dan browser selain Chrome tidak diuji ulang pada perubahan ini.

### 0.19 Audit redesain dan Sensor Data Pribadi

Audit 11 Desember menemukan ketidaksesuaian build standalone dengan runner Use yang menyajikan `out` lama, API pratinjau palsu yang menutupi backend Python, navigasi media yang bisa membuang sumber ketika job aktif, pesan pemulihan hilang yang tidak terlihat di beranda, respons pemulihan terlambat yang mengganti pilihan alat, serta overflow pencarian panjang pada layar kecil. Perbaikan mempertahankan desain baru: build lokal eksplisit dengan deteksi sumber lebih baru, rewrite API ke Python localhost, penghapusan handler pratinjau/token tetap, penguncian navigasi aktif, pesan error dan penjagaan respons usang, serta ukuran grid/teks yang bisa menyusut. Root npm start/dev kembali menjalankan alur lokal yang sesuai; standalone tetap didukung.

Sensor Data Pribadi tersedia di kategori Dokumen, katalog dan pencarian cepat, `/sensor-data-pribadi/`. Tahap ini hanya gambar PNG/JPG/WebP statis (20 MB/20 MP/8.192 px), tanpa backend/model/dependency baru. Decoder Image Studio existing menangani validasi header, orientasi dan penolakan animasi. Kotak manual/koordinat disimpan pada piksel sumber dengan pembulatan keluar, maksimal 200 area dan 50 langkah undo/redo. PNG baru diratakan dengan mask hitam dan latar putih untuk transparansi; metadata/nama sumber tidak dibawa. PNG dibaca ulang dan union seluruh area diverifikasi RGBA secara bertahap, sehingga area tumpang tindih tidak melipatgandakan pekerjaan piksel. Tidak ada blur, opacity pilihan atau lapisan sumber pada hasil. Konfirmasi tinjauan diperlukan untuk unduh; perubahan draf membuang hasil lama. Draf hanya dalam memori tab.

Image Studio meneruskan blob hasil melalui handshake antar-tab asal sama/nonce sekali pakai, tanpa upload/penyimpanan permanen. Scan Dokumen meneruskan **gambar pratinjau halaman aktif saja**, dengan penjelasan eksplisit bahwa PDF/halaman lain tidak berubah. PDF, deteksi otomatis dan penyensoran seluruh dokumen belum tersedia.

Verifikasi: 379 tes backend lulus, build lokal dan standalone, TypeScript, regresi Image Studio, katalog/redesain serta editor sensor lulus. PNG unduhan diperiksa piksel/alpha/metadata, termasuk full-mask, orientasi, touch/cancel dan kegagalan encoder/transparansi. UI menguji 18 tujuan, video pertama, back/forward, Ctrl+K, drawer mobile, lock unggahan/job, missing/stale restore dan lebar 320–1440. Startup Use dan Next start diperiksa dengan API Python asli dalam salinan sementara: token/health, unggah, pratinjau dan hapus file sintetis melalui proxy, tanpa job GPU. Perangkat fisik/browser selain Chrome, inferensi GPU dan seluruh alur engine fitur browser lainnya tidak diuji ulang; audit ini berfokus pada regresi navigasi/startup dan integrasi fitur baru.

### 0.20 Hierarki kategori → studio → halaman fitur

Beranda menampilkan 12 studio/alat mandiri dan sidebar seluruh kategori. Kategori memiliki route `/produksi-media/`, `/dokumen/`, `/riset-data/`; sidebar alat mandiri berada pada konteks kategorinya. Studio memiliki ringkasan tanpa formulir dan sidebar khusus fitur: Video 4, Image 4, Audio 3, PDF 11, Presentasi 2. Semua 24 fitur memiliki route sendiri. Breadcrumb, judul tab dan menu aktif menunjukkan posisi; Ganti studio kembali ke kategori. Pencarian tetap mengindeks semua 36 entri, menampilkan induk pada fitur, dan mengutamakan kecocokan judul. Katalog awal hanya studio/alat mandiri, bukan daftar anak yang bercampur dengan induknya.

Registry katalog/hierarki menjadi acuan tautan, urutan dan scope navigasi. Halaman fitur menggunakan kembali engine existing dengan operasi tetap; tidak menduplikasi pemrosesan atau menambah dependency/backend. Input file menunggu kesiapan handler browser agar pilihan cepat setelah navigasi tidak hilang. Draf belum disimpan diberi peringatan sebelum berpindah halaman; menu aktif tidak reload, dan navigasi dikunci selama proses. Drawer/pencarian memakai fokus keyboard terkurung dan mengembalikan fokus saat ditutup. Timer rekaman langsung disinkronkan saat pause, dan gulir latihan dihentikan sebelum paint berikutnya.

Tautan legacy media/category/mode serta riwayat `?job` tetap diteruskan ke halaman fitur. Riwayat operasi yang belum diketahui menampilkan status sampai hasil siap, bukan menebak halaman operasi. File/dataset backend dan IndexedDB rekaman tidak dimigrasi. Bikin tanda tangan memiliki halaman mandiri di PDF Studio dan tetap dapat mengunduh PNG tanpa backend; editor PDF existing masih dapat menggunakan pembuat inline.

Verifikasi: 379 tes backend serta tes unit katalog lulus; build lokal/standalone dan TypeScript diperiksa. Browser mengunjungi seluruh 36 entri dan memeriksa scope sidebar, URL aktif, kategori/studio tanpa formulir gabungan, direct search, legacy/job URL, cancel navigasi draf, lock upload/job, keyboard drawer dan 320–1440 px. Regresi engine Video/Audio/PDF/Image, Sensor Data Pribadi, perekaman/latihan Presentasi dan tanda tangan PNG/PDF menggunakan server sementara, sumber sintetis, API/FFmpeg/MediaRecorder yang tersedia serta file hasil sebenarnya. Startup Use dan Next start diuji dengan API asli serta mutasi unggahan sintetis lewat proxy pada salinan build. GPU/model nyata, layanan produksi, perangkat fisik dan browser selain Chrome tidak diuji ulang. Catatan tahap 0.18–0.19 merupakan riwayat implementasi sebelum hierarki ini.

### 0.21 Subtitle otomatis di Video Studio

Halaman `/video-studio/subtitle/` memakai Whisper large-v3 existing untuk video dengan ucapan, pilihan Auto/bahasa sumber, timestamp dan koreksi teks/waktu. Pratinjau berjalan mengikuti bagian aktif, memakai arah teks otomatis dan font lokal; MP4 memakai libass complex shaping untuk Arab. Pengguna dapat menyimpan koreksi, mengunduh SRT dan mengekspor MP4 H.264/AAC. Hasil lama ditandai bila dokumen berubah. Studio Presentasi meneruskan hasil MP4 melalui tautan khusus. Katalog kini memiliki 37 entri/25 fitur anak, tanpa menampilkan angka jumlah fitur pada sidebar.

Job kind `subtitle` membedakan pembuatan dan ekspor. Sumber disalin ke folder hasil pembuatan; koreksi tersimpan atomik pada job store, dengan rollback saat disk gagal. Ekspor memakai snapshot dokumen dan menahan sumber selama antre/berjalan sehingga penghapusan/retensi tidak merusak pekerjaan. Hasil ekspor selesai tetap berdiri sendiri. Sumber asli tidak ditimpa; data mengikuti retensi tujuh hari. Tidak ada dependency/model baru atau pelatihan.

Batas: input mengikuti Video Studio (500 MB/30 menit/SDR 4K hingga 60 fps), 2.000 bagian, 280 karakter/tiga baris, waktu minimal 0,04 detik tanpa tumpang tindih. Audio yang terlambat diberi hening pada ekstraksi dan ekspor. Timeline video/container nonnol di luar toleransi 0,05 detik ditolak dengan petunjuk normalisasi. MP4 minimal 64 piksel per sisi, maksimal 1 GB dan pemrosesan FFmpeg 20 menit; Arial Windows/DejaVu Linux serta libass diperlukan. SRT tetap dapat disunting/disimpan bila video hilang atau ekspor tidak tersedia. Tidak mencakup impor SRT/VTT, penerjemahan atau live subtitle.

Verifikasi 12 Desember 2026: tes modul/API memeriksa dokumen Unicode, waktu, offset audio, timeline nonnol, koreksi disk gagal, ketergantungan sumber dan MP4 nyata. Uji browser terisolasi memakai fixture ASR deterministik serta API/FFmpeg asli untuk unggahan, audio, koreksi/SRT, RTL, pratinjau/pemutaran MP4, kegagalan ekspor, versi lama, pemulihan, penerusan rekaman, pembatalan dan mobile. Whisper cache asli/GPU diuji terpisah dengan suara Inggris sintetis dan satu sampel Arab Google FLEURS (CC BY 4.0), sampai SRT/MP4. Pengujian ini bukan benchmark akurasi semua bahasa; koreksi manusia tetap diperlukan. Browser selain Chrome dan perangkat fisik belum diuji.

## 1. Ringkasan Produk

MyTools dikembangkan sebagai **Personal Utility Hub**, yaitu kumpulan alat digital dalam satu aplikasi untuk membantu menyelesaikan pekerjaan sehari-hari dengan lebih cepat. Fokusnya bukan sekadar menyediakan banyak tombol atau converter, tetapi membantu pengguna menyelesaikan alur pekerjaan dari awal sampai hasil akhir.

Contoh alur yang ingin didukung:

1. Pengguna mengunggah rekaman bimbingan skripsi.
2. MyTools mengubah audio menjadi transkrip.
3. AI menyusun ringkasan, keputusan, dan daftar revisi.
4. Pengguna memeriksa serta mengedit hasilnya.
5. Hasil akhir diekspor ke DOCX atau TXT.

MyTools **bukan proyek baru yang dibangun dari nol**. Dokumen ini menjadi acuan untuk menambahkan modul dan fitur ke proyek MyTools yang sudah tersedia. Sebelum implementasi, struktur proyek, desain sistem, komponen UI, autentikasi, penyimpanan, serta pola arsitektur yang telah ada harus diperiksa dan dipertahankan sejauh masih sesuai.

### 1.1 Tujuan utama

- Mengurangi pekerjaan manual dan tugas berulang.
- Menyatukan tools produktivitas dalam satu tempat.
- Membantu aktivitas akademik, pengembangan software, pengajaran, dan pekerjaan kreatif.
- Mengutamakan tools yang praktis, cepat, mudah dipahami, dan dapat digunakan kembali.
- Menghindari biaya server yang tidak perlu dengan memanfaatkan pemrosesan lokal/browser jika memungkinkan.
- Menjaga keamanan file dan data pengguna.

### 1.2 Target pengguna dan kebutuhan

| Pengguna | Kebutuhan utama |
|---|---|
| Mahasiswa | Mengolah jurnal, transkrip kuliah, tugas, PDF, dan materi penelitian |
| Peneliti | Membaca, membandingkan, dan mengekstrak informasi dari paper |
| Pengajar | Menyiapkan materi, soal, kuis, dan lembar kerja |
| Programmer | Memformat data, menguji regex, menyiapkan UUID, dan memeriksa API |
| Content creator | Mengolah gambar, video, audio, dan subtitle |
| Pengguna umum | Mengonversi file, membuat QR, dan menyelesaikan pekerjaan kecil |

---

## 2. Prinsip Pengembangan

Setiap fitur baru harus mengikuti prinsip berikut.

1. **Integrasi, bukan rewrite.** Audit proyek MyTools yang sudah ada sebelum menambah folder, dependency, database, atau pola arsitektur baru.
2. **Utility-first.** Satu fitur harus menyelesaikan masalah spesifik dengan langkah sesedikit mungkin.
3. **Local-first jika memungkinkan.** Pemrosesan sederhana dilakukan di browser/perangkat pengguna agar lebih hemat biaya dan lebih menjaga privasi.
4. **AI sebagai kemampuan tambahan.** Tools dasar tetap bermanfaat meskipun pengguna tidak memakai AI atau API berbayar.
5. **Transparansi.** Tampilkan batas ukuran file, format yang didukung, status pemrosesan, estimasi biaya API bila relevan, dan lokasi pemrosesan data.
6. **User control.** Pengguna dapat memeriksa, mengedit, mengunduh, dan menghapus hasil.
7. **Progressive enhancement.** Mulai dari fitur paling bernilai; fitur lanjutan dapat ditambahkan tanpa merusak fitur yang telah stabil.
8. **Accessible and responsive.** Antarmuka dapat digunakan dengan baik di desktop maupun perangkat mobile.

---

## 3. Struktur Kategori MyTools

Kategori utama yang direkomendasikan:

| Kategori | Deskripsi | Modul |
|---|---|---|
| Audio & Video | Mengolah rekaman, video, dan subtitle | AI Transcriber, Subtitle Tools, Video Tools |
| Image Studio | Mengolah dan mengoptimalkan gambar | Background Remover, Image Editor, Compressor, Converter |
| PDF & Documents | Mengelola dokumen dan file | PDF Toolbox, Document Converter |
| AI Assistant | Membantu memahami dan menyusun informasi | Summarizer, Research Assistant, Teaching Assistant |
| OCR & Extraction | Mengambil informasi dari file visual | OCR, Table Extractor, Screenshot Extractor |
| Developer Tools | Membantu pekerjaan programming | JSON, Regex, SQL, API, Markdown, UUID |
| Utilities | Kebutuhan digital sederhana | QR, Text Formatter, Unit Converter, Password Generator |

Kategori boleh disesuaikan dengan navigasi dan design system yang sudah digunakan oleh proyek MyTools.

---

## 4. Spesifikasi Fitur

## 4.1 AI Transcriber & Summarizer

**Prioritas:** Existing untuk transkripsi/editor; P0 untuk batas resource; P1 bersyarat untuk ringkasan  
**Masalah:** Pengguna perlu mengetik ulang rekaman kuliah, rapat, wawancara, atau bimbingan skripsi.  
**Solusi:** Mengubah audio/video menjadi transkrip yang dapat dicari, diedit, diringkas, dan diekspor.

### Fitur inti

- Upload audio dan video dari perangkat.
- Mendukung format umum, misalnya MP3, WAV, M4A, MP4, dan WebM sesuai kemampuan engine.
- Transkripsi otomatis ke teks.
- Timestamp pada segmen transkrip.
- Speaker diarization (pemisahan pembicara) jika engine mendukung.
- Pilihan bahasa, minimal Bahasa Indonesia dan Bahasa Inggris jika tersedia.
- Editor transkrip agar kesalahan pengenalan suara dapat diperbaiki.
- Pencarian kata atau kalimat di dalam transkrip.
- Ringkasan otomatis.
- Ekstraksi poin penting, keputusan, pertanyaan, dan daftar tindakan.
- Ekspor ke TXT, DOCX, dan SRT/VTT.

### Alur pengguna

1. Buka **Audio & Video → AI Transcriber**.
2. Unggah atau pilih file audio/video.
3. Pilih bahasa dan opsi transkripsi yang tersedia.
4. Mulai proses dan tampilkan status pemrosesan.
5. Tampilkan hasil transkrip beserta timestamp.
6. Pengguna mengoreksi hasil dan menjalankan ringkasan jika diperlukan.
7. Ekspor hasil ke format yang dipilih.

### Hasil yang diharapkan

Satu halaman hasil berisi tab **Transkrip**, **Ringkasan**, **Poin Penting**, dan **Action Items**. Pengguna dapat mengedit teks sebelum ekspor.

### Kebutuhan dan batasan

- Gunakan abstraksi provider/engine agar layanan transkripsi dapat diganti tanpa mengubah UI utama.
- Pemrosesan lokal dapat dipertimbangkan untuk file atau perangkat yang mendukungnya.
- API eksternal harus memiliki batas ukuran/durasi, penanganan error, timeout, dan informasi biaya.
- Jangan mengirim file ke penyedia eksternal tanpa pemberitahuan yang jelas.
- Jangan menyatakan transkrip sebagai catatan verbatim yang sempurna. Pengguna harus dapat memeriksa hasil.

### Kriteria penerimaan

- Pengguna dapat mengunggah format yang didukung dan melihat validasi format.
- Pengguna melihat status saat proses berjalan, berhasil, atau gagal.
- Transkrip dapat diedit dan diekspor.
- Hasil ringkasan tidak menimpa transkrip asli.
- File sementara dan hasil dapat dihapus oleh pengguna.

---

## 4.2 Image Studio

**Prioritas:** P0 — kandidat fitur utama MVP  
**Masalah:** Pengguna harus membuka banyak aplikasi berbeda untuk menghapus background, mengubah ukuran, dan mengompres gambar.  
**Solusi:** Menyediakan satu tempat untuk kebutuhan pengolahan gambar.

### Fitur inti

1. **Background Remover** — menghapus latar belakang dan menghasilkan PNG transparan.
2. **Image Resize** — mengubah lebar/tinggi dengan opsi menjaga rasio aspek.
3. **Image Compress** — mengurangi ukuran file dengan pengaturan kualitas.
4. **Format Converter** — mengubah JPG, PNG, WebP, dan format lain yang didukung browser/library.
5. **Image Crop** — memotong gambar dengan rasio bebas atau preset.
6. **Image Upscaler (P3)** — meningkatkan resolusi menggunakan model/layanan yang sesuai setelah evaluasi perangkat dan kualitas.
7. **Object Removal** — menghapus objek tertentu; fitur ini dapat ditempatkan di fase lanjutan karena prosesnya lebih kompleks.
8. **Batch Processing** — memproses beberapa gambar sekaligus untuk resize, convert, atau compress.

### Alur pengguna umum

1. Pilih tool yang dibutuhkan.
2. Unggah satu atau beberapa gambar.
3. Atur parameter yang relevan.
4. Lihat preview sebelum dan sesudah.
5. Terapkan proses.
6. Unduh satu file atau seluruh hasil dalam ZIP jika batch didukung.

### Kebutuhan UI/UX

- Area drag-and-drop dan tombol pilih file.
- Preview original dan hasil.
- Tombol reset/undo jika operasi mendukungnya.
- Pengaturan kualitas, dimensi, dan format yang mudah dipahami.
- Informasi ukuran file sebelum dan sesudah.

### Kebutuhan teknis

- Utamakan Canvas API atau library browser untuk resize, crop, dan konversi yang dapat dilakukan lokal.
- Background removal, object removal, dan upscaling dapat memerlukan model lokal yang berat atau API eksternal.
- Jangan menganggap semua format gambar didukung oleh semua browser.
- Batasi ukuran/dimensi gambar untuk mencegah penggunaan memori berlebihan.

### Kriteria penerimaan

- Pengguna dapat melihat preview input dan output.
- Resize dapat menjaga rasio aspek.
- Hasil compress menampilkan ukuran awal dan ukuran akhir.
- Background Remover menghasilkan file transparan ketika proses berhasil.
- File asli tidak tertimpa tanpa tindakan pengguna.

---

## 4.3 PDF & Document Toolbox

**Prioritas:** P0 — kandidat fitur utama MVP  
**Masalah:** Pekerjaan akademik dan administrasi sering membutuhkan penggabungan, pemisahan, kompresi, atau konversi dokumen.  
**Solusi:** Menyediakan operasi PDF umum dalam satu modul.

### Fitur inti

- Merge PDF — menggabungkan beberapa PDF dan mengatur urutannya.
- Split PDF — memisahkan halaman atau rentang halaman.
- Extract Pages — mengambil halaman tertentu.
- Compress PDF — mengurangi ukuran dengan penjelasan bahwa hasil bergantung pada isi PDF.
- Rotate PDF — memutar halaman.
- Reorder Pages — mengubah urutan halaman.
- Image to PDF — menggabungkan gambar menjadi PDF.
- PDF to Images — mengekspor halaman menjadi gambar.
- Document Converter — konversi DOCX/PDF jika engine yang digunakan mendukung hasil yang layak.

### Alur pengguna

1. Pilih operasi PDF.
2. Tambahkan file.
3. Atur urutan, halaman, atau opsi operasi.
4. Jalankan proses.
5. Periksa ringkasan hasil.
6. Unduh file keluaran.

### Batasan penting

- Konversi PDF ke Word tidak selalu mempertahankan tata letak, font, tabel, dan gambar secara sempurna.
- PDF hasil scan memerlukan OCR sebelum teks dapat diedit.
- Kompresi dapat mengurangi kualitas gambar di dalam dokumen.
- Pemrosesan lokal lebih disukai untuk dokumen sensitif.
- Enkripsi/password-protected PDF perlu ditangani secara eksplisit; jangan mencoba melewati proteksi dokumen.

### Kriteria penerimaan

- File hasil dapat dibuka sebagai PDF valid.
- Jumlah dan urutan halaman sesuai pengaturan pengguna.
- Error pada file rusak atau tidak didukung ditampilkan dengan jelas.
- File input tetap tersedia sampai pengguna menghapusnya atau sesi dibersihkan.

---

## 4.4 Research Paper Assistant

**Prioritas:** P1  
**Masalah:** Membaca banyak jurnal, mengekstrak metode dan hasil penelitian, serta menyusun tabel penelitian terdahulu membutuhkan waktu.  
**Solusi:** Membantu pengguna memahami dokumen penelitian dengan tetap menyediakan jejak sumber yang dapat diverifikasi.

### Fitur inti

- Upload PDF jurnal atau paper.
- Ekstraksi teks dan metadata yang tersedia.
- Ringkasan abstrak, tujuan, metode, dataset, eksperimen, hasil, dan keterbatasan.
- Ekstraksi informasi ke tabel terstruktur.
- Perbandingan beberapa paper.
- Pembuatan matriks penelitian terdahulu.
- Catatan pribadi per dokumen.
- Kutipan atau penunjuk halaman/ bagian asal untuk memudahkan verifikasi.
- Ekspor ringkasan dan tabel ke DOCX/CSV/Markdown.

### Struktur data hasil ekstraksi yang disarankan

| Field | Penjelasan |
|---|---|
| Title | Judul penelitian |
| Authors | Penulis |
| Year | Tahun publikasi |
| Research Problem | Permasalahan yang dibahas |
| Objective | Tujuan penelitian |
| Method | Metode/algoritma |
| Dataset | Sumber dan jumlah data jika tercantum |
| Evaluation | Metrik evaluasi |
| Result | Hasil utama |
| Limitation | Keterbatasan yang dinyatakan |
| Source Location | Halaman atau bagian sumber |

### Aturan kualitas

- Bedakan informasi yang tertulis di paper dari interpretasi AI.
- Jangan mengarang metadata, jumlah dataset, metrik, atau hasil.
- Jika informasi tidak ditemukan, tampilkan **Tidak disebutkan dalam dokumen**.
- Ringkasan harus dapat ditelusuri ke halaman atau bagian sumber.
- Pengguna harus memeriksa kembali kutipan dan interpretasi sebelum memasukkannya ke karya akademik.

### Kriteria penerimaan

- Pengguna dapat mengunggah dan melihat daftar paper.
- Ringkasan memiliki bagian-bagian yang konsisten.
- Data yang diekstrak menyertakan lokasi sumber apabila tersedia.
- Hasil perbandingan hanya menggunakan informasi paper yang dipilih.
- Pengguna dapat mengedit dan mengekspor tabel.

---

## 4.5 Teaching Material Generator

**Prioritas:** P1  
**Masalah:** Menyiapkan materi dan latihan untuk jenjang berbeda membutuhkan penyesuaian bahasa, tingkat kesulitan, dan aktivitas.  
**Solusi:** Membuat draft materi pembelajaran yang dapat disesuaikan dan diedit pengajar.

### Fitur inti

- Lesson Plan Generator.
- Modul atau materi pembelajaran.
- Worksheet/Lembar Kerja Peserta Didik.
- Quiz dan bank soal.
- Rubrik penilaian.
- Ide aktivitas praktik dan proyek.
- Penyesuaian jenjang: SD, SMP, dan level lain sesuai kebutuhan.
- Penyesuaian mata pelajaran/topik, durasi, tujuan belajar, dan tingkat kesulitan.
- Ekspor ke DOCX/PDF.

### Input pengguna

- Jenjang/kelas.
- Mata pelajaran atau topik.
- Tujuan pembelajaran.
- Durasi.
- Tingkat kesulitan.
- Jenis output (materi, soal, worksheet, rubrik, atau rencana pembelajaran).

### Kualitas dan keamanan

- Materi merupakan draft yang perlu ditinjau pengajar.
- Soal harus sesuai dengan jenjang dan tujuan belajar.
- Jangan menghasilkan informasi kurikulum seolah-olah resmi bila sumbernya tidak diverifikasi.
- Sertakan kunci jawaban terpisah dari lembar soal siswa.

### Kriteria penerimaan

- Pengguna dapat mengatur jenjang, topik, dan jenis output.
- Hasil bisa diedit sebelum diekspor.
- Kunci jawaban tidak tercampur dengan tampilan soal siswa secara default.

---

## 4.6 Developer Toolbox

**Prioritas:** P1  
**Masalah:** Programmer sering membutuhkan utilitas kecil dan berpindah-pindah situs untuk memformat atau memvalidasi data.  
**Solusi:** Mengumpulkan utilitas developer yang cepat dan berjalan lokal.

### Fitur inti

| Tool | Fungsi | Catatan |
|---|---|---|
| JSON Formatter | Memformat JSON agar mudah dibaca | Pretty print dan minify |
| JSON Validator | Memeriksa validitas JSON | Tampilkan pesan error yang membantu |
| Regex Tester | Menguji regular expression | Input, pattern, flags, dan hasil match |
| SQL Formatter | Merapikan query SQL | Jangan mengeksekusi query |
| Markdown Editor | Menulis dan melihat preview Markdown | Preview real-time |
| Base64 Encoder/Decoder | Mengubah teks/data ke dan dari Base64 | Validasi input |
| UUID Generator | Menghasilkan UUID | Pilihan versi jika library mendukung |
| API Request Builder | Menyusun request HTTP | Hindari menyimpan secret secara tidak aman |
| Color & Contrast Checker | Memeriksa warna dan rasio kontras | Bantu aksesibilitas desain |
| Timestamp Converter | Mengubah Unix timestamp ke tanggal | Jelaskan zona waktu |

### Prinsip implementasi

- Tools yang tidak membutuhkan server harus berjalan di browser.
- Validasi input dilakukan sebelum proses.
- Sediakan tombol copy dan reset.
- Hindari mengirim kode, token, atau data sensitif ke server.
- API Request Builder harus memberikan peringatan agar pengguna tidak menaruh API key rahasia di tempat yang tidak aman.

### Kriteria penerimaan

- Setiap tool memiliki input, output, validasi, dan pesan error yang jelas.
- Tombol copy hanya aktif ketika ada hasil.
- Tool dasar tetap berfungsi tanpa koneksi ke layanan AI eksternal.

---

## 4.7 Video & Subtitle Toolbox

**Prioritas:** P2  
**Masalah:** Pengguna perlu membuat subtitle, memotong video, atau mengubah format media untuk pembelajaran dan konten.  
**Solusi:** Menyediakan utilitas video yang terhubung dengan modul transkripsi.

### Fitur inti

- Video to Audio.
- Automatic Subtitle Generator melalui AI Transcriber.
- SRT/VTT Editor.
- Subtitle timing adjustment.
- Video trimming sederhana.
- Video compression.
- Merge subtitle with video (burn-in) jika engine mendukung.
- Ekspor subtitle terpisah.

### Catatan teknis

- Pemrosesan video dapat membutuhkan CPU, memori, dan waktu yang besar.
- Pertimbangkan pemrosesan lokal dengan FFmpeg/WebAssembly jika ukuran dan dukungan browser memadai.
- Untuk proses server, gunakan job queue, batas durasi/ukuran, timeout, dan pembersihan file sementara.
- Tampilkan estimasi atau status proses, bukan layar yang tampak macet.

### Kriteria penerimaan

- File yang tidak didukung ditolak dengan pesan yang jelas.
- Subtitle dapat diedit dan diekspor sebagai SRT/VTT.
- Hasil video dapat diputar sebelum diunduh jika preview didukung.

---

## 4.8 OCR & Screenshot Extractor

**Prioritas:** P1  
**Masalah:** Informasi dari screenshot, foto catatan, dan dokumen hasil scan sulit digunakan kembali sebagai teks atau tabel.  
**Solusi:** Mengekstrak teks dan struktur sederhana dari gambar.

### Fitur inti

- OCR gambar (JPG, PNG, dan format yang didukung).
- OCR PDF hasil scan.
- Ekstraksi teks dari screenshot.
- Ekstraksi tabel sederhana jika engine mendukung.
- Copy hasil teks.
- Edit hasil OCR.
- Ekspor TXT, DOCX, atau CSV sesuai jenis hasil.

### Alur pengguna

1. Unggah gambar atau PDF.
2. Pilih bahasa OCR jika didukung.
3. Jalankan ekstraksi.
4. Tinjau hasil dan koreksi kesalahan.
5. Salin atau ekspor hasil.

### Kualitas dan batasan

- Hasil OCR dipengaruhi resolusi, pencahayaan, kemiringan, tulisan tangan, dan kualitas scan.
- Tabel kompleks mungkin tidak dapat dipertahankan dengan sempurna.
- Tampilkan preview sumber agar pengguna mudah membandingkan hasil.
- Jangan menganggap hasil OCR selalu akurat.

### Kriteria penerimaan

- Pengguna dapat melihat teks hasil OCR dan mengeditnya.
- Hasil dapat disalin dan diekspor.
- Sistem memberi peringatan apabila kualitas gambar berpotensi menghasilkan OCR yang buruk.

---

## 4.9 Utility Tools

**Prioritas:** P2 — implementasi bertahap  
**Tujuan:** Menambahkan utilitas sederhana dengan biaya operasional rendah.

| Tool | Fungsi | Prioritas relatif |
|---|---|---|
| QR Generator | Membuat QR dari URL, teks, Wi-Fi, atau kontak | P2 |
| Text Formatter | Membersihkan spasi, baris kosong, kapitalisasi, dan format teks | P1 |
| File Converter | Konversi format file yang didukung | P2 |
| CSV Analyzer | Membaca CSV, ringkasan data, filter, dan grafik sederhana | P2 |
| Invoice Generator | Membuat invoice dari input pengguna | P2 |
| Flashcard Generator | Mengubah catatan menjadi flashcard | P2 |
| Password Generator | Membuat password acak di perangkat pengguna | P2 |
| Unit Converter | Mengonversi satuan umum | P2 |
| Screenshot Organizer | Mengelompokkan screenshot berdasarkan metadata/teks jika tersedia | P3 |

**Catatan:** Password Generator harus bekerja secara lokal dan tidak mengirim password yang dihasilkan ke server. Untuk Screenshot Organizer yang menggunakan AI/OCR, minta izin pengguna sebelum memproses isi gambar.

---

## 5. Prioritas Pengembangan

Prioritas berikut merupakan rekomendasi awal. Urutan final harus disesuaikan dengan kondisi proyek, waktu, biaya, dan dependency yang sudah tersedia.

### P0 — Fondasi MVP

1. Image Studio baru: resize, compress, dan convert dengan alpha/orientasi yang benar; integrasikan background remover yang sudah ada.
2. PDF Toolbox dasar: merge, split/extract, dan rotate setelah PoC library, batas resource, dan lisensi. Reorder/image-to-PDF/PDF-to-image menyusul.
3. Perluas validasi, progress, error, dan download yang sudah ada hanya sejauh diperlukan oleh tool baru. Jangan mendahului fitur dengan rewrite komponen umum.
4. Pertahankan transkripsi, editor, scraping, analisis, dan riwayat existing; perketat batas resource transkripsi sebelum memperluas dukungan rekaman panjang.

### P1 — Produktivitas akademik dan programming

1. OCR & Screenshot Extractor.
2. Research Paper Assistant.
3. Teaching Material Generator.
4. Developer Toolbox.
5. Text Formatter.
6. Ekspor DOCX transkrip. Ringkasan/action items menunggu engine dan evaluasi; tidak menghalangi tool non-AI.

### P2 — Media dan utilitas tambahan

1. Video & Subtitle Toolbox.
2. CSV Analyzer.
3. QR Generator dan File Converter.
4. Invoice Generator dan Flashcard Generator.
5. Unit Converter dan Password Generator.

### P3 — Fitur lanjutan

1. Object Removal dan Image Upscaler.
2. Screenshot Organizer berbasis OCR/AI.
3. Workflow lintas modul yang dapat dikustomisasi.
4. Template proses dan penyimpanan proyek permanen. Riwayat pekerjaan sementara sudah tersedia.

---

## 6. Alur Terpadu Antar-Tools

Nilai MyTools akan meningkat ketika satu hasil bisa diteruskan ke tool lain.

### 6.1 Alur rekaman bimbingan

`Audio/Video Upload → Transcription → Transcript Editor → AI Summary → Action Items → DOCX Export`

Contoh output:

- Ringkasan pembahasan.
- Keputusan yang disepakati.
- Daftar revisi.
- Pertanyaan yang belum terjawab.
- Rencana pekerjaan berikutnya.

### 6.2 Alur penelitian

`Paper PDF Upload → PDF Text Extraction/OCR → Research Assistant → Paper Comparison → Research Matrix → DOCX/CSV Export`

### 6.3 Alur pembuatan materi mengajar

`Teaching Assistant → Lesson Plan → Worksheet → Quiz → Answer Key → DOCX/PDF Export`

### 6.4 Alur pengolahan gambar

`Image Upload → Background Remover → Resize → Compress → Format Conversion → Batch Download`

Alur terpadu harus dibangun secara bertahap. Jangan membuat workflow builder yang kompleks sebelum setiap tool dasar stabil.

---

## 7. Rekomendasi UX dan Navigasi

### 7.1 Halaman utama

Halaman utama sebaiknya memuat:

- Search tools untuk mencari tool berdasarkan nama atau fungsi.
- Kategori tools.
- Recently used.
- Favorite tools.
- Quick actions untuk fitur populer.
- Deskripsi singkat dan format file yang didukung.

### 7.2 Halaman detail tool

Setiap halaman tool sebaiknya menggunakan pola konsisten:

1. Nama dan deskripsi tool.
2. Area input/upload.
3. Opsi konfigurasi.
4. Tombol proses.
5. Progress/status.
6. Preview hasil.
7. Tombol copy/download/export.
8. Pesan error, batasan, atau informasi privasi.

### 7.3 Status pemrosesan

Gunakan status yang konsisten, misalnya:

- Idle — belum ada file atau input.
- Ready — input valid dan siap diproses.
- Processing — proses sedang berjalan.
- Completed — proses berhasil.
- Partial — sebagian hasil tersedia; tampilkan bagian yang berhasil dan alasan proses berhenti.
- Failed — proses gagal.
- Cancelled — proses dibatalkan.

Jangan membuat tombol yang tampak aktif tetapi belum memiliki fungsi. Fitur yang belum tersedia harus diberi label **Coming Soon** atau tidak ditampilkan sebagai fitur aktif.

---

## 8. Rekomendasi Arsitektur dan Integrasi Teknis

Bagian ini adalah panduan integrasi, bukan instruksi untuk mengganti arsitektur proyek. Implementasi harus mengikuti stack dan pola yang telah digunakan MyTools setelah dilakukan audit.

### 8.1 Modul dan batas tanggung jawab

Pisahkan tanggung jawab fitur berdasarkan domain, misalnya:

- `audio-transcriber`
- `image-studio`
- `pdf-toolbox`
- `research-assistant`
- `teaching-assistant`
- `developer-tools`
- `video-subtitle`
- `ocr-extractor`
- `utilities`

Nama folder dan pola implementasi harus disesuaikan dengan konvensi repository saat ini. Jangan membuat struktur folder baru sebelum memeriksa struktur yang sudah ada.

### 8.2 Lapisan layanan

Untuk fitur yang memakai layanan eksternal, gunakan pembungkus/adapter agar UI tidak bergantung langsung pada provider tertentu.

Contoh tanggung jawab:

- **UI/Presentation:** input, preview, progress, hasil, dan interaksi pengguna.
- **Application/Use Case:** mengatur alur proses suatu tool.
- **Domain:** tipe data, aturan validasi, dan kontrak proses.
- **Infrastructure:** implementasi browser, library, penyimpanan, atau API provider.

Tidak semua tool membutuhkan semua lapisan secara kompleks. Utility kecil dapat tetap sederhana selama konsisten dengan pola repository.

### 8.3 Strategi pemrosesan

| Jenis pekerjaan | Strategi awal yang disarankan |
|---|---|
| JSON, Regex, Base64, UUID, Text Formatter | Browser/local processing |
| Resize, crop, convert gambar sederhana | Browser/local processing |
| QR Generator | Browser/local processing |
| Merge/split/rotate PDF | Library lokal jika kualitas dan ukuran file memadai |
| OCR | Library/model lokal atau provider opsional |
| Transkripsi | Adapter ke engine lokal atau API eksternal |
| Background removal | Model lokal atau API eksternal |
| Upscaling/object removal | Model khusus atau API eksternal |
| Video processing | WebAssembly/local atau backend job sesuai batas perangkat |
| AI research/teaching assistant | Adapter AI provider, dengan sumber dan validasi output |

### 8.4 Abstraksi provider

Hindari menulis ketergantungan provider AI langsung di komponen UI. Gunakan interface layanan yang stabil, misalnya:

- `TranscriptionProvider`
- `BackgroundRemovalProvider`
- `OcrProvider`
- `ImageUpscaleProvider`
- `TextGenerationProvider`

Nama dan bentuk interface sebenarnya mengikuti bahasa pemrograman serta konvensi yang telah ada di repository. Tujuannya adalah agar provider dapat diganti tanpa menulis ulang alur UI.

### 8.5 Pemrosesan pekerjaan berat

Untuk proses yang lama atau memakai backend:

- Gunakan job ID atau mekanisme status yang sesuai dengan stack proyek.
- Tampilkan status proses kepada pengguna.
- Tangani timeout, retry yang aman, pembatalan jika didukung, dan error provider.
- Batasi ukuran/durasi file.
- Hapus file sementara secara otomatis setelah masa retensi yang ditetapkan.
- Jangan menyimpan file pengguna selamanya tanpa alasan dan persetujuan.

---

## 9. Privasi, Keamanan, dan Pengelolaan File

MyTools berpotensi menangani dokumen akademik, rekaman suara, foto pribadi, dan data pekerjaan. Karena itu, keamanan harus menjadi bagian dari desain fitur.

### Persyaratan minimum

- Jelaskan apakah pemrosesan dilakukan di browser, server MyTools, atau provider pihak ketiga.
- Minta persetujuan sebelum file dikirim ke layanan eksternal.
- Validasi tipe file, ukuran, dan konten yang diizinkan di sisi yang relevan.
- Gunakan nama file yang aman dan jangan mempercayai nama/path dari pengguna.
- Hindari menyimpan API key atau secret di client-side.
- Jangan mencatat isi file, transkrip sensitif, atau token rahasia ke log aplikasi.
- Bersihkan file sementara sesuai kebijakan retensi.
- Sediakan tindakan hapus untuk file dan hasil yang disimpan.
- Gunakan HTTPS pada komunikasi jaringan.
- Terapkan autentikasi dan otorisasi yang sudah tersedia di proyek jika file disimpan di akun pengguna.
- Berikan pesan error yang tidak membocorkan secret, path server, atau detail internal.

### Informasi yang perlu ditampilkan

- Format file yang didukung.
- Batas ukuran/durasi.
- Lokasi pemrosesan.
- Apakah file dikirim ke pihak ketiga.
- Apakah proses menggunakan layanan berbayar.
- Berapa lama file disimpan, jika file memang disimpan.

---

## 10. Biaya dan Strategi Menghindari Ketergantungan API Berbayar

Targetnya adalah membuat MyTools tetap berguna dengan biaya operasional serendah mungkin.

1. Prioritaskan browser/local processing untuk operasi sederhana.
2. Jangan menggunakan AI untuk operasi yang bisa diselesaikan dengan algoritma biasa.
3. Jadikan API AI sebagai provider opsional, bukan dependency untuk seluruh aplikasi.
4. Tetapkan batas upload dan kuota untuk proses yang berpotensi mahal.
5. Tampilkan informasi penggunaan atau biaya sebelum menjalankan proses berbayar jika bisa dihitung.
6. Cache hasil yang aman dan sesuai kebijakan privasi untuk menghindari proses ulang yang tidak perlu.
7. Lakukan evaluasi kualitas, lisensi, biaya, dan batas penggunaan setiap library/model sebelum dipilih.
8. Hindari mengunci desain ke satu vendor.

**Catatan:** Pemrosesan lokal bukan berarti selalu gratis dari sisi pengguna. Beberapa model membutuhkan RAM, CPU, GPU, ruang penyimpanan, dan waktu proses yang besar. Uji pengalaman pada perangkat kelas menengah.

---

## 11. Kebutuhan Non-Fungsional

| Area | Kebutuhan |
|---|---|
| Performance | Tool sederhana harus merespons cepat; proses berat menampilkan progress |
| Reliability | Kegagalan satu tool tidak boleh merusak modul lain |
| Usability | Form dan hasil mudah dipahami pengguna non-teknis |
| Accessibility | Navigasi keyboard, label input, kontras, dan pesan status yang jelas |
| Responsive | Layout mendukung desktop, tablet, dan mobile |
| Privacy | Pengguna memahami bagaimana file diproses dan disimpan |
| Maintainability | Modul memiliki batas tanggung jawab dan test yang jelas |
| Compatibility | Format file dan browser yang didukung didokumentasikan |
| Observability | Error teknis dapat ditelusuri tanpa mencatat konten sensitif |

---

## 12. Testing dan Quality Assurance

Setiap tool harus melewati pemeriksaan berikut sebelum dinyatakan selesai.

### Functional testing

- Input valid diproses dengan benar.
- Input kosong, rusak, terlalu besar, atau tidak didukung ditangani.
- Output dapat dibuka/digunakan.
- Tombol cancel/reset/copy/download bekerja sesuai fungsinya.
- File input asli tidak berubah tanpa persetujuan.

### Error testing

- Koneksi terputus.
- API provider gagal atau melewati batas waktu.
- Pengguna menutup halaman ketika proses berlangsung.
- Penyimpanan browser penuh atau tidak tersedia.
- File rusak atau format tidak sesuai.

### UX testing

- Pengguna memahami apa yang harus dilakukan tanpa membaca dokumentasi panjang.
- Status proses terlihat.
- Hasil dapat diperiksa sebelum diunduh.
- Pesan error memberikan langkah perbaikan yang masuk akal.

### Security testing

- Validasi file dan input.
- Pemeriksaan akses pada file milik pengguna lain.
- Secret tidak tampil di browser/log.
- File sementara dibersihkan sesuai aturan.
- Upload tidak dapat digunakan untuk menyimpan atau menjalankan file berbahaya.

---

## 13. Metrik Keberhasilan

Gunakan metrik berikut untuk mengevaluasi apakah MyTools benar-benar membantu pekerjaan pengguna.

| Metrik | Makna |
|---|---|
| Tool completion rate | Persentase proses yang selesai dengan sukses |
| Time to result | Waktu dari input sampai hasil tersedia |
| Repeat usage | Seberapa sering tool digunakan kembali |
| Export/download rate | Seberapa sering hasil benar-benar digunakan |
| Failure rate | Persentase proses gagal |
| User-reported usefulness | Penilaian kegunaan dari pengguna |
| Cost per successful job | Biaya layanan untuk setiap proses sukses, jika menggunakan provider berbayar |

Jangan hanya mengukur jumlah tools. Lebih penting mengetahui apakah tools tersebut benar-benar menyelesaikan pekerjaan.

---

## 14. Rencana Implementasi Bertahap

### Tahap 0 — Audit dan persiapan

- [x] Tinjau struktur repository MyTools saat ini.
- [x] Baca dokumentasi proyek, aturan agent, navigasi/style, dan pola arsitektur.
- [x] Identifikasi fitur, komponen, service, dan dependency yang sudah tersedia.
- [x] Catat modul yang bisa digunakan ulang beserta batasnya pada bagian 0.
- [x] Periksa akses lokal, storage, dan pola upload/download yang sudah ada.
- [x] Sesuaikan backlog implementasi berdasarkan kondisi nyata repository.

**Definition of Done:** Ada catatan audit dan rencana integrasi yang tidak menduplikasi sistem yang sudah tersedia.

### Tahap 1 — Fondasi utilitas dan file processing

- [x] Implementasikan Image Studio dasar: resize, compress, convert; uji alpha dan batas resource.
- [ ] Gunakan navigasi/style yang sudah ada, pertahankan tools existing.
- [ ] Perluas validasi dan pola status/preview/download hanya sesuai kebutuhan fitur.
- [x] Lakukan PoC PDF lokal dan pilih library setelah memeriksa lisensi, kualitas, dan resource.
- [x] Implementasikan PDF Studio dengan pengujian output dan file rusak; lihat bagian 0.7.
- [ ] Tambahkan Developer Toolbox sederhana secara bertahap; worker Regex dan sanitasi preview menjadi prasyarat tool terkait.

**Definition of Done:** Utility lokal berfungsi, teruji, responsif, dan tidak membutuhkan API AI untuk operasi dasarnya.

### Tahap 2 — Perluasan Transcriber yang sudah ada

- [x] Engine Whisper lokal, upload audio/video dan YouTube, serta job status tersedia.
- [x] Editor transkrip, pencarian, koreksi tersimpan, dan ekspor TXT/SRT/VTT tersedia.
- [ ] Tetapkan batas durasi/resource dan validasi sebelum decode.
- [ ] Tambahkan ekspor DOCX valid dari transkrip asli/koreksi yang dipilih.
- [ ] Pilih serta evaluasi engine ringkasan terpisah; integrasi provider baru hanya bila diperlukan.
- [ ] Implementasikan ringkasan dan action items berbasis versi koreksi, setelah engine lolos evaluasi.
- [ ] Uji file berdurasi pendek dan panjang sesuai batas produk.

**Definition of Done:** Pengguna dapat menghasilkan, mengoreksi, merangkum, dan mengekspor transkrip dengan alur yang jelas.

### Tahap 3 — OCR dan AI akademik

- [x] Implementasikan OCR Studio gambar/PDF scan, editor/koreksi tersimpan dan ekspor TXT; lihat bagian 0.8.
- [ ] Implementasikan ekstraksi PDF untuk Research Assistant.
- [ ] Tambahkan ringkasan dengan penunjuk sumber/halaman.
- [ ] Tambahkan perbandingan paper.
- [ ] Tambahkan ekspor matriks penelitian.

**Definition of Done:** Hasil akademik menyertakan sumber yang dapat diperiksa dan tidak mengarang data yang tidak ditemukan.

### Tahap 4 — Teaching dan media

- [ ] Implementasikan Teaching Material Generator.
- [ ] Integrasikan transkrip dengan subtitle tools.
- [ ] Tambahkan SRT/VTT editor.
- [ ] Evaluasi video processing lokal atau backend.

**Definition of Done:** Pengajar dapat membuat draft materi dan pengguna dapat mengolah subtitle dengan hasil yang bisa diperiksa.

### Tahap 5 — Penyempurnaan

- [ ] Tambahkan favorite dan recently used jika belum tersedia.
- [ ] Tambahkan batch processing di tool yang relevan.
- [x] Riwayat pekerjaan sementara, penghapusan, dan retensi tersedia; jangan membuat sistem kedua.
- [ ] Evaluasi kebutuhan penyimpanan proyek/catatan permanen secara terpisah.
- [ ] Evaluasi biaya, performa, dan penggunaan nyata.
- [ ] Hapus atau sederhanakan fitur yang jarang digunakan dan mahal dirawat.

---

## 15. Backlog Setelah Audit Repository

| ID | Fitur | Prioritas | Dependensi utama | Status |
|---|---|---:|---|---|
| MT-001 | Audit proyek dan integrasi | P0 | Repository saat ini | Audit selesai; lihat bagian 0 |
| MT-002 | Upload/dropzone sesuai fitur | P0 | Pola upload existing | Sebagian tersedia; reuse seperlunya |
| MT-003 | Validasi dan batas per tool | P0 | Decoder/engine terkait | Sebagian; batas dokumen dan durasi transkrip belum lengkap |
| MT-004 | Status/error/hasil parsial | P0 | Job API dan komponen existing | Tersedia untuk tools existing; perluas untuk jenis baru |
| MT-005 | PDF Studio: 9 alat umum dan editor teks/tanggal/tanda tangan gambar | P0 | pypdf/PDFium/ReportLab lokal, batas resource | Tersedia; lihat bagian 0.7 dan 0.13 |
| MT-006 | Image resize/compress/convert | P0 | Browser image processing | Tersedia; batas dan regresi pada bagian 0.6 |
| MT-007 | Background remover | Existing | RVM/SAM lokal | Tersedia; integrasikan hasilnya ke MT-006 |
| MT-008 | AI Transcriber | Existing/P0 hardening | Whisper lokal | Tersedia; perketat batas rekaman panjang |
| MT-009 | Transcript editor dan export | Existing/P1 DOCX | MT-008 | Editor/TXT/SRT/VTT tersedia; DOCX belum |
| MT-010 | Transcript summarizer | P1, bersyarat | Engine generatif, evaluasi, versi koreksi | Baru; model yang ada tidak menyediakan ringkasan |
| MT-011 | OCR Studio gambar/PDF scan | P1 | EasyOCR lokal, render PDFium, editor/TXT | Tersedia; lihat bagian 0.8 |
| MT-012 | Research Paper Assistant | P1, setelah ekstraksi | PDF extraction, OCR/AI | Baru; belum diimplementasikan |
| MT-013 | Developer Toolbox | P1 | Browser utilities dan isolasi input | Baru; implementasi bertahap |
| MT-014 | Teaching Material Generator | P1, bersyarat | Engine generatif dan evaluasi | Baru; belum diimplementasikan |
| MT-015 | Video/SRT tools | P2 | Engine media existing | Video Studio potong/kompres/rasio/crop/latar dan ekspor subtitle tersedia; lihat 0.10–0.11. Subtitle otomatis, edit teks/timing dan burn-in tersedia; lihat 0.21. Impor SRT/VTT, terjemahan dan live caption belum |
| MT-016 | CSV Analyzer umum | P2 | Parser CSV umum, batas resource | Baru; importer katalog existing tidak menggantikannya |
| MT-017 | QR Generator | P2 | Library setelah audit | Baru; belum diimplementasikan |
| MT-018 | Flashcard Generator | P2 | Ekstraksi/engine sesuai kebutuhan | Baru; belum diimplementasikan |
| MT-019 | Invoice Generator | P2 | Document export | Baru; belum diimplementasikan |
| MT-020 | Favorites dan recently used | P2 | Preferensi lokal | Baru; job history sudah tersedia |
| MT-021 | Audio Studio dasar | P1 | FFmpeg/PyAV existing, upload/job lokal | Tersedia: video ke audio, trim, MP3/WAV/M4A/FLAC; lihat bagian 0.9 |

Status backlog perlu diperbarui berdasarkan implementasi sebenarnya. Daftar ini bukan pernyataan bahwa fitur belum tersedia di repository.

---

## 16. Keputusan yang Belum Ditentukan

Hal-hal berikut perlu diputuskan setelah audit proyek dan uji teknis.

- Batas resource/durasi transkripsi dan evaluasi kualitas Whisper yang sudah dipakai; penggantian engine bukan prasyarat.
- Engine OCR dan engine generatif yang sesuai perangkat. Background removal tetap memakai model lokal existing.
- Library PDF dan media yang sesuai dengan lisensi, kebutuhan, serta batas browser.
- Kebijakan penyimpanan paper/catatan permanen, bila diperlukan. Job existing tetap sementara dengan retensi tujuh hari, sedangkan katalog/ulasan disimpan di SQLite lokal.
- Batas maksimum ukuran dan durasi file untuk setiap tool.
- Apakah fitur AI membutuhkan kuota, pembayaran, atau konfigurasi API key pengguna.
- Format ekspor yang benar-benar dibutuhkan untuk versi awal.

Keputusan tersebut tidak boleh ditentukan hanya berdasarkan popularitas library. Lakukan proof of concept, cek lisensi, uji kualitas, dan ukur kebutuhan resource.

---

## 17. Prinsip Scope MVP

Agar pengembangan tidak melebar, versi pertama sebaiknya berfokus pada pekerjaan yang sering dilakukan dan hasilnya mudah diverifikasi.

**MVP yang disarankan:**

1. Image resize, compress, convert yang mempertahankan transparansi; hubungkan ke penghapus latar existing.
2. PDF merge, split/extract, rotate setelah PoC. Image-to-PDF menyusul.
3. Pertahankan transcriber/editor/export existing, perketat batas resource, kemudian tambahkan DOCX. Ringkasan/action items menunggu engine dan evaluasi.
4. Developer utilities dimulai dari JSON Formatter/Validator, Base64 UTF-8, UUID dan Text Formatter; Regex/Markdown menyusul setelah isolasi/keamanannya siap.

Research Assistant, Teaching Assistant, OCR lanjutan, video processing, dan workflow lintas-tools dapat menyusul setelah fondasi file processing serta pengalaman pengguna stabil.

---

## 18. Instruksi untuk AI Coding Agent

Dokumen ini dapat digunakan sebagai konteks perencanaan oleh AI coding agent yang bekerja pada repository MyTools.

Sebelum mengubah kode:

1. Periksa seluruh dokumentasi dan instruksi repository yang relevan.
2. Audit struktur folder, stack, dependency, routing, komponen UI, design system, autentikasi, storage, dan pola arsitektur saat ini.
3. Identifikasi fitur yang sudah ada. Jangan membuat duplikasi.
4. Susun rencana perubahan yang spesifik terhadap repository.
5. Pertahankan keputusan arsitektur dan gaya kode yang masih layak.
6. Jangan mengganti framework, database, atau arsitektur tanpa alasan teknis yang kuat dan persetujuan pemilik proyek.
7. Implementasikan satu modul secara bertahap, bukan seluruh backlog sekaligus.
8. Sertakan validasi, loading, empty, success, dan error states.
9. Tulis atau perbarui test yang relevan.
10. Jalankan lint, type check, test, dan build yang tersedia.
11. Laporkan file yang berubah, alasan perubahan, cara pengujian, hasil pengujian, keterbatasan, dan pekerjaan lanjutan.

**Aturan penting:** Jangan mengklaim sebuah fitur selesai jika hanya UI mockup atau tombolnya belum terhubung ke proses nyata. Jika provider/API belum tersedia, jelaskan batasannya dan sediakan integrasi yang terisolasi, bukan hasil palsu.

---

## 19. Kesimpulan

MyTools diarahkan menjadi pusat utilitas digital yang praktis untuk kebutuhan akademik, mengajar, programming, dan pekerjaan kreatif. Nilai utama produk berasal dari tiga hal:

1. **Menghemat waktu:** pekerjaan berulang menjadi lebih singkat.
2. **Alur terpadu:** hasil dari satu tool dapat digunakan oleh tool lain.
3. **Kendali pengguna:** hasil dapat diperiksa, diedit, diunduh, dan dihapus dengan informasi privasi yang jelas.

Mulai dari modul yang paling sering digunakan, ukur manfaat sebenarnya, lalu kembangkan berdasarkan kebutuhan. MyTools sebaiknya tumbuh sebagai produk yang fokus dan dapat diandalkan, bukan sekadar aplikasi dengan daftar fitur yang panjang.
