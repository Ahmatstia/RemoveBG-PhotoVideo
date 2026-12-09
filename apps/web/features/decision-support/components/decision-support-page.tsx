"use client";

import { ArrowLeft, BarChart3, Check, ChevronDown, Database, FileUp, LoaderCircle, Sparkles } from "lucide-react";
import { ChangeEvent, useCallback, useEffect, useRef, useState } from "react";
import { analyzeReviews as requestReviewAnalysis, commitImport, getModelStatus, getProduct, listCategories, listProducts, loadShopeeCsv, previewImport } from "../api/client";
import type { Category, ImportPreview, Product, ProductDetail } from "../types";
import { ToolNavigation } from "@/components/tool-navigation";
import { SentimentPanel } from "./sentiment-panel";
import { AnnotationWorkspace } from "./annotation-workspace";
import "./decision-support.css";

const money = (value: number | null, currency = "IDR") => {
  if (value == null) return "Belum ada data harga";
  try { return new Intl.NumberFormat("id-ID", { style: "currency", currency, maximumFractionDigits: 0 }).format(value); }
  catch { return `${currency} ${Math.round(value).toLocaleString("id-ID")}`; }
};
const date = (value: string | null) => {
  const parsed = value ? new Date(value) : null;
  return parsed && !Number.isNaN(parsed.getTime()) ? parsed.toLocaleDateString("id-ID") : "Tanggal belum tersedia";
};

function SourceLink({ url, name }: { url: string; name: string }) {
  return /^https?:\/\//i.test(url)
    ? <a href={url} target="_blank" rel="noopener noreferrer">{name}</a>
    : <span>{name}</span>;
}

export default function DecisionSupportPage() {
  const [showAnnotations, setShowAnnotations] = useState(false);
  const [categories, setCategories] = useState<Category[]>([]);
  const [category, setCategory] = useState("");
  const [products, setProducts] = useState<Product[]>([]);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Product[]>([]);
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const latestRequest = useRef(0);
  const latestDetail = useRef(0);
  const detailDialog = useRef<HTMLDialogElement>(null);
  const detailTrigger = useRef<HTMLElement | null>(null);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState("");
  const [detailLoading, setDetailLoading] = useState<number | null>(null);
  const [identity, setIdentity] = useState({ category: "", brand: "", model: "" });
  const [detail, setDetail] = useState<ProductDetail | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [modelReady, setModelReady] = useState(false);
  const [modelMacroF1, setModelMacroF1] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [busyMessage, setBusyMessage] = useState("");
  const [busyStartedAt, setBusyStartedAt] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now());
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const loadCategories = useCallback(async () => {
    const result = await listCategories();
    setCategories(result.categories);
    setCategory((current) => current || result.categories.find((item) => item.product_count > 0)?.key || "");
    return result.categories;
  }, []);

  const loadProducts = useCallback(async () => {
    const request = ++latestRequest.current;
    setCatalogError("");
    if (!category) { setProducts([]); setTotal(0); setHasMore(false); setCatalogLoading(false); return; }
    setCatalogLoading(true);
    try {
      const result = await listProducts(category, search, offset);
      if (request !== latestRequest.current) return;
      setTotal(result.total);
      setHasMore(result.has_more);
      setProducts(result.products);
    } catch (reason) {
      if (request === latestRequest.current) setCatalogError(reason instanceof Error ? reason.message : "Gagal memuat katalog.");
    } finally {
      if (request === latestRequest.current) setCatalogLoading(false);
    }
  }, [category, search, offset]);

  useEffect(() => {
    loadCategories().catch((reason) => setError(reason instanceof Error ? reason.message : "Gagal memuat kategori."));
  }, [loadCategories]);

  useEffect(() => {
    let active = true;
    setModelReady(false);
    getModelStatus(category || undefined).then((result) => {
      if (!active) return;
      setModelReady(result.ready);
      setModelMacroF1(result.evaluation?.macro_f1 ?? null);
    }).catch(() => {});
    return () => { active = false; };
  }, [category]);

  useEffect(() => {
    loadProducts();
    return () => { latestRequest.current++; };
  }, [loadProducts]);

  useEffect(() => {
    if (!busy) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [busy]);

  useEffect(() => {
    const jobId = new URLSearchParams(window.location.search).get("shopee_job");
    if (!jobId) return;
    const controller = new AbortController();
    setBusy(true); setBusyMessage("Membuka CSV hasil Shopee…"); setBusyStartedAt(Date.now());
    loadShopeeCsv(jobId, controller.signal).then((picked) => {
      if (controller.signal.aborted) return;
      setFile(picked);
      setMessage("CSV Shopee siap diperiksa. Lengkapi kategori, merek, dan model produk.");
    }).catch((reason) => {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Gagal membuka hasil Shopee.");
    }).finally(() => {
      if (!controller.signal.aborted) { setBusy(false); setBusyMessage(""); setBusyStartedAt(null); }
    });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (detail) {
      if (!detailDialog.current?.open) detailDialog.current?.showModal();
    } else {
      detailTrigger.current?.focus();
    }
  }, [detail]);

  async function selectFile(event: ChangeEvent<HTMLInputElement>) {
    const picked = event.target.files?.[0] || null;
    event.target.value = "";
    setFile(picked); setPreview(null); setError(""); setMessage("");
    if (!picked) return;
    await checkFile(picked);
  }

  async function checkFile(picked: File) {
    setPreview(null);
    if (picked.size > 20 * 1024 * 1024) { setError("Ukuran CSV maksimal 20 MB."); return; }
    setError(""); setBusy(true); setBusyMessage("Memeriksa struktur CSV dan baris yang bisa diimpor…"); setBusyStartedAt(Date.now());
    try { setPreview(await previewImport(picked, identity)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Tidak bisa membaca CSV."); }
    finally { setBusy(false); setBusyMessage(""); setBusyStartedAt(null); }
  }

  async function importFile() {
    if (!file) return;
    let committed = false;
    setBusy(true); setBusyMessage("Menyimpan baris valid ke database lokal…"); setBusyStartedAt(Date.now()); setError(""); setMessage("");
    try {
      const result = await commitImport(file, identity);
      committed = true;
      setMessage(`Impor selesai. ${result.accepted} baris tersimpan, ${result.duplicates} duplikat dilewati, ${result.rejected} baris ditolak.`);
      setFile(null); setPreview(null);
      await loadCategories();
      const targetCategory = result.category_keys.includes(category) ? category : result.category_keys[0] || category;
      setSearch(""); setOffset(0); setCategory(targetCategory);
      if (targetCategory !== category) {
        setSelected([]);
      } else {
        if (!search && !offset) await loadProducts();
        const refreshed = await Promise.all(selected.map((product) => getProduct(product.id)));
        setSelected((current) => current.map((product) => refreshed.find((item) => item.id === product.id) || product));
      }
    } catch (reason) { setError(committed ? "Data sudah tersimpan. Muat ulang halaman untuk memperbarui katalog." : reason instanceof Error ? reason.message : "Impor gagal."); }
    finally { setBusy(false); setBusyMessage(""); setBusyStartedAt(null); }
  }

  async function openDetail(id: number) {
    detailTrigger.current = document.activeElement as HTMLElement;
    const request = ++latestDetail.current;
    setDetailLoading(id);
    setError("");
    try {
      const product = await getProduct(id);
      if (request === latestDetail.current) setDetail(product);
    } catch (reason) {
      if (request === latestDetail.current) setError(reason instanceof Error ? reason.message : "Gagal membuka detail produk.");
    } finally {
      if (request === latestDetail.current) setDetailLoading(null);
    }
  }

  async function analyzeReviews() {
    setBusy(true); setBusyMessage("Menyiapkan model dan menganalisis ulasan yang belum diproses…"); setBusyStartedAt(Date.now()); setError(""); setMessage("");
    try {
      const result = await requestReviewAnalysis(category);
      setMessage(`Analisis selesai: ${result.reviews_analyzed} ulasan, ${result.aspect_predictions} prediksi aspek.`);
      await loadProducts();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Analisis belum tersedia."); }
    finally { setBusy(false); setBusyMessage(""); setBusyStartedAt(null); }
  }

  function toggleCompare(product: Product) {
    setSelected((current) => current.some((item) => item.id === product.id) ? current.filter((item) => item.id !== product.id) : current.length < 3 ? [...current, product] : current);
  }

  function downloadTemplate() {
    const csv = "category,brand,model,variant,price,currency,source_name,source_url,observed_at,rating,review_date,review_text,spec_example\n";
    const href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const anchor = document.createElement("a"); anchor.href = href; anchor.download = "template-data-produk.csv"; anchor.click(); URL.revokeObjectURL(href);
  }

  const compared = selected.map((item) => products.find((product) => product.id === item.id) || item);
  const comparedSpecs = Array.from(new Set(compared.flatMap((product) => Object.keys(product.specs))));
  const activeCategory = categories.find((item) => item.key === category);
  const detailRecord = detail;

  return <div className="pd-workspace">
    <aside className="sidebar pd-sidebar"><ToolNavigation activeTool="decision-support" /><div className="sidebar-tip"><strong><Database size={13} style={{ verticalAlign: "-2px", marginRight: 5 }} />Riset &amp; Data</strong>Impor data yang boleh kamu gunakan, lalu bandingkan hasilnya.</div></aside>
    <div className="pd-mobile-nav"><ToolNavigation activeTool="decision-support" /></div>
    <main className="pd-page">
    <header className="pd-topbar"><a href="/" className="pd-back"><ArrowLeft size={16} /> Kembali ke MyTools</a><span className="pd-local"><i /> Data tersimpan di komputer ini</span></header>
    <section className="pd-hero">
      <div><div className="pd-kicker"><Sparkles size={15} /> ANALISIS DATA</div><h1>Pahami ulasan sebelum memilih produk.</h1><p>Impor data, pilih produk, lalu jalankan analisis sentimen otomatis untuk melihat komentar positif, negatif, dan netral.</p></div>
      <div className="pd-hero-mark"><BarChart3 size={28} /><span>Kategori aktif<br /><b>{activeCategory?.name || "Pilih kategori"}</b></span></div>
    </section>

    <div className="pd-grid">
      <section className="pd-panel pd-import">
        <div className="pd-section-title"><div><span className="pd-step">01</span><h2>Masukkan data produk</h2></div><button className="pd-text-button" type="button" onClick={downloadTemplate}>Unduh template CSV</button></div>
        <p className="pd-muted">Tambahkan data dari kategori apa pun. Satu baris berisi satu produk dan observasi harga, spesifikasi, atau ulasan; data tersimpan lokal.</p>
        <fieldset className="pd-identity" disabled={busy}><legend>Identitas produk untuk CSV Shopee</legend>
          <p className="pd-muted">Lengkapi ketiga kolom untuk CSV Shopee. Gunakan kategori seperti kamera atau tws. Identitas pada CSV umum dibaca langsung dari file.</p>
          {(["category", "brand", "model"] as const).map((key) => <label className="pd-field" key={key}>
            {{category: "Kategori produk", brand: "Merek", model: "Model produk"}[key]}
            <input required maxLength={key === "category" ? 50 : 160} value={identity[key]} onChange={(event) => { setIdentity({...identity, [key]: event.target.value}); setPreview(null); }} />
          </label>)}
        </fieldset>
        <label className="pd-upload"><FileUp size={19} /><span>{file ? file.name : "Pilih CSV dari komputer"}</span><input type="file" disabled={busy} accept=".csv,text/csv" onChange={selectFile} /></label>
        {file && !preview && !busy && <button type="button" onClick={() => checkFile(file)}>Periksa CSV</button>}
        {preview && <div className="pd-import-report"><b>Pratinjau · {preview.source_name}</b><div className="pd-stats"><span>{preview.rows_seen}<small>baris</small></span><span>{preview.distinct_products}<small>produk</small></span><span>{preview.accepted}<small>bisa diimpor</small></span><span>{preview.duplicates}<small>duplikat</small></span><span>{preview.rejected}<small>ditolak</small></span></div>
          {preview.rows.some((row) => row.reason) && <details><summary>Lihat baris bermasalah</summary><ul>{preview.rows.filter((row) => row.reason).slice(0, 12).map((row) => <li key={row.line}>Baris {row.line}: {row.reason}</li>)}</ul></details>}
          {preview.accepted === 0 && <p>{preview.rejected ? "Perbaiki baris yang ditolak, lalu pilih kembali CSV." : "Semua observasi sudah tersimpan. Tidak ada data baru untuk diimpor."}</p>}
          {preview.rows_seen > preview.rows.length && <p>Rincian menampilkan {preview.rows.length} baris pertama. Ringkasan menghitung seluruh file.</p>}
          <button className="pd-primary" type="button" onClick={importFile} disabled={busy || preview.accepted === 0}>{busy ? "Memproses…" : "Simpan data valid"}</button></div>}
        <div className="pd-csv-hint"><b>Kolom wajib:</b> <code>category, brand, model</code>. Kolom data lain opsional: <code>variant, price, currency, rating, review_text, review_date, source_name, source_url, observed_at</code>. Untuk spesifikasi, tambahkan kolom dengan nama <code>spec_[nama]</code>, misalnya <code>spec_memory_gb</code> atau <code>spec_sensor</code>. Hanya impor data yang memang boleh kamu gunakan.</div>
      </section>

      <section className="pd-panel pd-category-panel">
        <div className="pd-section-title"><div><span className="pd-step">02</span><h2>Pilih kategori data</h2></div></div>
        <label className="pd-field">Kategori<select aria-label="Kategori data" disabled={busy} value={category} onChange={(event) => { setCategory(event.target.value); setOffset(0); setSearch(""); setSelected([]); setDetail(null); latestDetail.current++; setDetailLoading(null); }}>
          {!category && <option value="">Pilih kategori data</option>}
          {categories.map((item) => <option key={item.key} value={item.key}>{item.name} · {item.product_count} data</option>)}
        </select></label>
        <p className="pd-muted">Kategori dibuat dari nilai kolom <code>category</code> pada CSV (huruf kecil, angka, _ atau -). Data laptop, kamera, audio, dan kategori lain tersimpan dan ditampilkan terpisah.</p>
        <div className="pd-model-status"><span className="pd-model-dot ready" /><div><b>Analisis sentimen otomatis</b><p>Pilih produk pada katalog, buka Analisis produk, lalu tekan Analisis otomatis sekarang. Model bahasa Indonesia sudah dilatih dan berjalan di komputer ini.</p></div></div>
        <details className="pd-model-note"><summary>Pengembangan model sendiri (opsional)</summary>
        {category ? <div className="pd-model-status">
          <span className={modelReady ? "pd-model-dot ready" : "pd-model-dot"} />
          <div><b>{modelReady ? "Model untuk kategori ini tersedia" : "Siapkan contoh ulasan untuk melatih AI"}</b>
            <p>{modelReady ? `Macro-F1 evaluasi ${modelMacroF1 == null ? "belum tersedia" : (modelMacroF1 * 100).toFixed(1) + "%"}. Periksa hasil dan bukti ulasan sebelum mengambil keputusan.` : "Tinjau aspek dan sentimen dari komentar asli. Label yang kamu periksa menjadi bahan pelatihan dan evaluasi model."}</p>
          </div>
          {modelReady && <button type="button" className="pd-text-button" disabled={busy} onClick={analyzeReviews}>Analisis ulasan</button>}
        </div> : <p className="pd-muted">Impor data untuk membuat kategori, kemudian siapkan ulasan berlabel.</p>}
        <button type="button" className="pd-primary" disabled={!category || busy} onClick={() => setShowAnnotations((current) => !current)}>{showAnnotations ? "Tutup peninjauan label" : "Tinjau data untuk AI"}</button>
        </details>
      </section>
    </div>

    {showAnnotations && category && <AnnotationWorkspace category={category} />}
    {busy && <div className="pd-processing-status" role="status" aria-live="polite"><LoaderCircle size={17} className="spin" /><div><b>{busyMessage}</b><span>Permintaan masih berjalan · {busyStartedAt ? `${Math.floor((now - busyStartedAt) / 60000).toString().padStart(2, "0")}:${Math.floor((now - busyStartedAt) / 1000 % 60).toString().padStart(2, "0")}` : "00:00"}</span></div><i /></div>}
    {message && <div className="pd-notice" role="status"><Check size={16} />{message}</div>}{error && <div className="pd-error" role="alert">{error}</div>}

    <section className="pd-panel pd-catalog">
      <div className="pd-section-title"><div><span className="pd-step">03</span><h2>{activeCategory?.name || "Katalog data"}</h2></div><span className="pd-product-count">{catalogLoading ? "Memuat…" : `${total} produk`}</span></div>
      <div className="pd-catalog-tools"><input value={search} onChange={(event) => { setOffset(0); setSearch(event.target.value); }} aria-label="Cari produk" placeholder="Cari brand atau model…" /><span>Pilih hingga 3 produk untuk dibandingkan</span></div>
      {selected.length > 0 && <div className="pd-selection" aria-label="Produk dipilih">
        <span>{selected.length} dari 3 produk dipilih</span>
        {selected.map((product) => <button type="button" key={product.id} onClick={() => toggleCompare(product)} aria-label={`Hapus ${product.brand} ${product.model} ${product.variant} dari perbandingan`}>{product.brand} {product.model}{product.variant ? ` · ${product.variant}` : ""} ×</button>)}
        {selected.length === 1 && <span>Pilih satu produk lagi untuk membandingkan.</span>}
      </div>}
      {catalogLoading ? <div className="pd-empty" role="status"><LoaderCircle className="spin" size={22} />Memuat katalog…</div> : catalogError ? <div className="pd-error" role="alert">{catalogError}<button type="button" className="pd-text-button" onClick={loadProducts}>Coba lagi</button></div> : products.length ? <div className="pd-product-list">{products.map((product) => <article className="pd-product" key={product.id}>
        <label className="pd-compare-check" title="Pilih untuk perbandingan"><input type="checkbox" aria-label={`Bandingkan ${product.brand} ${product.model} ${product.variant}`} checked={selected.some((item) => item.id === product.id)} onChange={() => toggleCompare(product)} disabled={!selected.some((item) => item.id === product.id) && selected.length >= 3} /><span /></label>
        <div className="pd-product-name"><b>{product.brand} {product.model}</b><small>{product.variant || "Model standar"}</small></div>
        <div className="pd-product-price">{money(product.latest_price, product.currency || "IDR")}<small>{product.review_count} ulasan · rating {product.average_rating ?? "—"}</small></div>
        <div className="pd-product-actions"><button type="button" className="pd-text-button" disabled={detailLoading === product.id} onClick={() => openDetail(product.id)}>Analisis produk</button><button className="pd-icon-button" onClick={() => openDetail(product.id)} disabled={detailLoading === product.id} aria-busy={detailLoading === product.id} aria-label={`Detail ${product.brand} ${product.model}`}>{detailLoading === product.id ? <LoaderCircle className="spin" size={17} /> : <ChevronDown size={17} />}</button></div>
      </article>)}</div> : <div className="pd-empty"><Database size={22} /><b>{search.trim() ? "Tidak ada produk yang cocok." : "Belum ada data di kategori ini"}</b><span>{search.trim() ? "Coba kata pencarian lain." : "Impor CSV untuk mulai membandingkan."}</span></div>}
    </section>

    {(offset > 0 || hasMore) && <nav aria-label="Halaman katalog"><button type="button" disabled={catalogLoading || !offset} onClick={() => setOffset(Math.max(0, offset - 50))}>Sebelumnya</button> <span>Halaman {Math.floor(offset / 50) + 1}</span> <button type="button" disabled={catalogLoading || !hasMore} onClick={() => setOffset(offset + 50)}>Berikutnya</button></nav>}
    {compared.length > 1 && <section className="pd-panel pd-compare">
      <div className="pd-section-title"><h2>Perbandingan</h2><button className="pd-text-button" onClick={() => setSelected([])}>Hapus pilihan</button></div>
      <div className="pd-compare-scroll" tabIndex={0} role="region" aria-label="Tabel perbandingan produk">
        <table className="pd-compare-table">
          <caption>Harga, rating, dan spesifikasi produk yang dipilih</caption>
          <thead><tr><th scope="col">Data</th>{compared.map((product) => <th scope="col" key={product.id}>{product.brand} {product.model}<small>{product.variant || "Model standar"}</small></th>)}</tr></thead>
          <tbody>
            <tr><th scope="row">Harga tercatat</th>{compared.map((product) => <td key={product.id}>{money(product.latest_price, product.currency || "IDR")}</td>)}</tr>
            <tr><th scope="row">Tanggal harga</th>{compared.map((product) => <td key={product.id}>{date(product.price_observed_at)}</td>)}</tr>
            <tr><th scope="row">Rating rata-rata</th>{compared.map((product) => <td key={product.id}>{product.average_rating == null ? "Belum ada rating" : `${product.average_rating} / 5`}</td>)}</tr>
            <tr><th scope="row">Jumlah ulasan</th>{compared.map((product) => <td key={product.id}>{product.review_count}</td>)}</tr>
            {comparedSpecs.map((key) => <tr key={key}><th scope="row">{key.replaceAll("_", " ")}</th>{compared.map((product) => <td key={product.id}>{product.specs[key] || "Belum ada data"}</td>)}</tr>)}
          </tbody>
        </table>
      </div>
    </section>}

    {detailRecord && <dialog ref={detailDialog} className="pd-modal" aria-labelledby="product-detail-title" onClose={() => setDetail(null)} onClick={(event) => { if (event.target === event.currentTarget) event.currentTarget.close(); }}>
      <button className="pd-modal-close" autoFocus onClick={() => detailDialog.current?.close()}>Tutup</button>
      <h2 id="product-detail-title">{detailRecord.brand} {detailRecord.model}</h2>
      <p className="pd-muted">{detailRecord.variant || "Model standar"}</p>
      <SentimentPanel productId={detailRecord.id} />
      <details className="pd-model-note"><summary>Spesifikasi, harga, dan data ulasan</summary>
      <h3>Spesifikasi</h3>
      {Object.keys(detailRecord.specs || {}).length ? <ul>{Object.entries(detailRecord.specs).map(([key, value]) => {
        const source = detailRecord.specification_sources?.find((item) => item.attribute_key === key);
        return <li key={key}>{key.replaceAll("_", " ")} · {value}{source && <> · <SourceLink url={source.source_url} name={source.source_name} /> · {date(source.observed_at)}</>}</li>;
      })}</ul> : <p>Belum ada spesifikasi yang diimpor.</p>}
      <h3>Harga yang tercatat</h3>
      {detailRecord.prices?.length ? detailRecord.prices.map((item, index) => <p key={index}>{money(item.price, item.currency)} · <SourceLink url={item.source_url} name={item.source_name} /> · {date(item.observed_at)}</p>) : <p>Belum ada observasi harga.</p>}
      {<><h3>Analisis aspek</h3>{detailRecord.aspect_insights?.length ? detailRecord.aspect_insights.map((item, index) => <p key={index}>{categories.find((item) => item.key === detailRecord.category_key)?.aspects[item.aspect_key] || item.aspect_key} · {item.sentiment} ({item.evidence_count} ulasan, confidence {Math.round(item.confidence * 100)}%)</p>) : <p>Belum ada hasil analisis untuk produk ini.</p>}</>}
      <h3>Ulasan terbaru</h3>
      {detailRecord.reviews?.length ? <><p>Menampilkan hingga 100 ulasan terbaru.</p>{detailRecord.reviews.map((review) => <blockquote key={review.id}>{review.text ? `“${review.text}”` : <em>Pembeli memberi rating tanpa komentar teks.</em>}<small><SourceLink url={review.source_url} name={review.source_name} /> · rating {review.rating ?? "—"} · {date(review.review_date)}</small></blockquote>)}</> : <p>Belum ada ulasan.</p>}
      </details>
    </dialog>}

    <footer className="pd-footer">Perbandingan merangkum data yang tersedia; kategori berbeda dapat memakai spesifikasi yang berbeda. Data impor, sumber, dan tanggalnya menjadi dasar analisis.</footer>
    </main>
  </div>;
}
