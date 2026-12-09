# MyTools — Panduan agent

Project ini adalah aplikasi MyTools yang sudah berjalan. Fitur analisis keputusan merupakan modul `decision_support` di dalamnya, bukan aplikasi terpisah. Lihat `PRODUCT_DECISION_ASSISTANT_SPEC.md` untuk kebutuhan awal dan `PRODUCT_DECISION_ASSISTANT_INTEGRATION_PLAN.md` untuk struktur implementasi terkini.

Backend FastAPI dan UI Next.js dipisah di `apps/api` dan `apps/web`. Modul fitur berada di `apps/api/src/removebg/modules/decision_support` dan `apps/web/features/decision-support`. Pelatihan serta artefak model berada di `ml/`.

Jangan mengubah workflow media yang sudah ada ketika mengembangkan fitur analisis keputusan. Analisis sentimen keseluruhan komentar memakai model RoBERTa pralatih; pelabelan/pelatihan manual bukan prasyarat. Akurasi pada dataset pengguna tetap memerlukan evaluasi berlabel. Analisis aspek kustom adalah alur opsional terpisah dan memerlukan artefak model yang sesuai.

Untuk pengembangan tools baru, baca `../MYTOOLS_FEATURE_BLUEPRINT.md` bagian 0 dan backlog yang telah diaudit. `ARCHITECTURE_DAN_STRUKTUR_FOLDER.md` merupakan contoh historis dari proyek lain, bukan arahan untuk mengganti stack MyTools.
