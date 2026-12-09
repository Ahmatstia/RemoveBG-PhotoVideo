"use client";

import { ArrowLeft, Download, ImagePlus, RotateCcw, ShieldCheck, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ToolNavigation } from "@/components/tool-navigation";
import { loadPhotoResult } from "./api";
import { decodeImage, fileSize, FORMATS, type ImageFormat, outputName, renderImage, renderImageToTarget } from "./image-processing";
import "./image-studio.css";

type Source = { file: File; bitmap: ImageBitmap; url: string; width: number; height: number };
type Result = { url: string; blob: Blob; name: string; width: number; height: number; format: ImageFormat; quality?: number; targetBytes?: number };

export default function ImageStudioPage() {
  const [source, setSource] = useState<Source | null>(null);
  const [mode, setMode] = useState<"manual" | "target">("manual");
  const [targetKB, setTargetKB] = useState("500");
  const [processingMessage, setProcessingMessage] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [width, setWidth] = useState("");
  const [height, setHeight] = useState("");
  const [locked, setLocked] = useState(true);
  const [format, setFormat] = useState<ImageFormat>("image/png");
  const [quality, setQuality] = useState(85);
  const [background, setBackground] = useState("#ffffff");
  const [phase, setPhase] = useState<"idle" | "loading" | "processing">("idle");
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const operation = useRef(0);
  const fileInput = useRef<HTMLInputElement>(null);
  const busy = phase !== "idle";

  useEffect(() => () => { operation.current++; }, []);
  useEffect(() => () => { source?.bitmap.close(); if (source) URL.revokeObjectURL(source.url); }, [source]);
  useEffect(() => () => { if (result) URL.revokeObjectURL(result.url); }, [result]);

  async function openFile(file: File, current = ++operation.current) {
    setPhase("loading"); setError(""); setResult(null);
    try {
      const { bitmap, mime } = await decodeImage(file);
      if (current !== operation.current) { bitmap.close(); return; }
      let url: string;
      try { url = URL.createObjectURL(new Blob([file], { type: mime })); }
      catch { bitmap.close(); throw new Error("Preview belum dapat dibuat. Coba gambar yang lebih kecil."); }
      setSource({ file, bitmap, url, width: bitmap.width, height: bitmap.height });
      setWidth(String(bitmap.width)); setHeight(String(bitmap.height));
      setLocked(true); setFormat(mime); setQuality(85); setBackground("#ffffff");
    } catch (reason) {
      if (current === operation.current) setError(reason instanceof Error ? reason.message : "Gambar belum dapat dibuka.");
    } finally { if (current === operation.current) setPhase("idle"); }
  }

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("mode") === "target") setMode("target");
    const jobId = params.get("photo_job");
    if (!jobId) return;
    const controller = new AbortController();
    const current = ++operation.current;
    setPhase("loading");
    loadPhotoResult(jobId, controller.signal).then((file) => {
      if (current === operation.current) return openFile(file, current);
    }).catch((reason) => {
      if (current === operation.current && !controller.signal.aborted) {
        setError(reason instanceof Error ? reason.message : "Hasil foto belum dapat dibuka."); setPhase("idle");
      }
    });
    return () => { controller.abort(); };
  }, []);

  function pick(files: FileList | null) {
    if (!files?.length) return;
    if (files.length !== 1) { setError("Pilih satu gambar setiap kali. Pemrosesan batch belum tersedia."); return; }
    void openFile(files[0]);
  }

  function changed() { setResult(null); setError(""); }
  function selectMode(value: "manual" | "target") {
    if (busy) return;
    changed(); setMode(value);
    const url = new URL(window.location.href);
    if (value === "target") url.searchParams.set("mode", "target"); else url.searchParams.delete("mode");
    window.history.replaceState(null, "", url.pathname + url.search);
  }
  function dimension(axis: "width" | "height", value: string) {
    changed();
    if (axis === "width") setWidth(value); else setHeight(value);
    const size = Number(value);
    if (locked && source && Number.isInteger(size) && size > 0) {
      if (axis === "width") setHeight(String(Math.max(1, Math.round(size * source.height / source.width))));
      else setWidth(String(Math.max(1, Math.round(size * source.width / source.height))));
    }
  }

  function reset() {
    operation.current++; setSource(null); setResult(null); setError(""); setPhase("idle");
    setWidth(""); setHeight(""); setDragging(false);
    if (fileInput.current) fileInput.current.value = "";
  }

  async function process() {
    if (!source || busy) return;
    const current = ++operation.current;
    setPhase("processing"); setError(""); setResult(null); setProcessingMessage("Menyiapkan gambar hasil…");
    try {
      if (mode === "target") {
        const rendered = await renderImageToTarget(source.bitmap, Number(targetKB), background,
          () => current !== operation.current, (message) => { if (current === operation.current) setProcessingMessage(message); });
        if (current === operation.current) {
          if (rendered.blob.size > rendered.targetBytes) throw new Error("Hasil melebihi batas ukuran. Coba lagi dengan target lebih besar.");
          setResult({ ...rendered, url: URL.createObjectURL(rendered.blob), format: "image/jpeg",
            name: outputName(source.file.name, "image/jpeg").replace(/\.jpg$/, `-maks-${targetKB}kb.jpg`) });
        }
        return;
      }
      const blob = await renderImage(source.bitmap, Number(width), Number(height), format, quality, background);
      if (current === operation.current) setResult({ url: URL.createObjectURL(blob), blob,
        name: outputName(source.file.name, format), width: Number(width), height: Number(height), format });
    } catch (reason) {
      if (current === operation.current) setError(reason instanceof Error ? reason.message : "Gambar gagal diproses. Coba ukuran lebih kecil.");
    } finally { if (current === operation.current) setPhase("idle"); }
  }

  const difference = source && result ? (1 - result.blob.size / source.file.size) * 100 : 0;

  return <div className="is-shell">
    <header className="is-header"><a href="/" className="is-back"><ArrowLeft size={16} /> Kembali ke MyTools</a><span><ShieldCheck size={15} /> Diproses di browser</span></header>
    <div className="mobile-nav"><ToolNavigation activeTool="image-studio" /></div>
    <div className="is-layout">
      <aside className="sidebar"><ToolNavigation activeTool="image-studio" /><div className="sidebar-tip"><strong>File tetap di perangkat</strong>Gambar diproses di tab ini. Unduh hasil sebelum menutup atau memuat ulang halaman.</div></aside>
      <main className="is-main">
        <div className="is-intro"><div><h1>Image Studio</h1><p>Resize dan kecilkan foto untuk batas unggahan, seperti maksimal 500 KB.</p></div><a className="is-back" href="/?tool=photo">Hapus latar foto</a></div>
        <div className="is-modes" role="group" aria-label="Cara mengecilkan foto"><button type="button" disabled={busy} aria-pressed={mode === "manual"} onClick={() => selectMode("manual")}>Resize manual</button><button type="button" disabled={busy} aria-pressed={mode === "target"} onClick={() => selectMode("target")}>Batas ukuran file</button><button type="button" className="is-quick-target" disabled={busy} onClick={() => { setTargetKB("500"); selectMode("target"); }}>Foto maksimal 500 KB</button></div>
        <div className="is-editor">
          <section className="is-settings" aria-labelledby="image-settings-title">
            <h2 id="image-settings-title">Gambar & pengaturan</h2>
            <label className={"is-upload" + (dragging ? " is-dragging" : "")} onDragOver={(event) => { event.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={(event) => { event.preventDefault(); setDragging(false); pick(event.dataTransfer.files); }}>
              <input ref={fileInput} type="file" accept="image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp" aria-label="Pilih gambar" onChange={(event) => { pick(event.target.files); event.target.value = ""; }} />
              <Upload size={22} /><b>{source ? "Ganti gambar" : "Pilih atau jatuhkan gambar"}</b><span>PNG, JPG, WebP · Maks. 20 MB / 20 MP</span><small>Gambar diam; maksimal 8.192 piksel per sisi.</small>
            </label>
            {source && <p className="is-source-name">{source.file.name}</p>}
            <form onSubmit={(event) => { event.preventDefault(); void process(); }} noValidate>
              <fieldset disabled={!source || busy}>
                <legend>{mode === "target" ? "Batas ukuran file" : "Ukuran keluaran"}</legend>
                {mode === "target" ? <>
                  <label className="is-field">Maksimal ukuran (KB)<input aria-label="Maksimal ukuran (KB)" type="number" min="1" max="20000" step="1" value={targetKB} onChange={(event) => { changed(); setTargetKB(event.target.value); }} /><small>1 KB = 1.000 byte. Batas 500 KB berarti hasil maksimal 500.000 byte.</small></label>
                  <div className="is-target-presets">{[100, 200, 300, 500, 1000].map((kb) => <button type="button" key={kb} aria-pressed={targetKB === String(kb)} onClick={() => { changed(); setTargetKB(String(kb)); }}>{kb} KB</button>)}</div>
                  <p className="is-hint">Hasil JPG. Kualitas disesuaikan lebih dulu; dimensi dikecilkan jika perlu. Rasio foto tetap, tanpa memotong gambar.</p>
                  <label className="is-field">Warna latar JPG<div className="is-color"><input aria-label="Warna latar JPG" type="color" value={background} onChange={(event) => { changed(); setBackground(event.target.value); }} /><span>{background}</span></div><small>Untuk PNG/WebP transparan, area transparan diisi warna ini.</small></label>
                </> : <>
                <div className="is-dimensions"><label>Lebar (px)<input type="number" min="1" max="8192" step="1" value={width} onChange={(event) => dimension("width", event.target.value)} /></label><span aria-hidden="true">×</span><label>Tinggi (px)<input type="number" min="1" max="8192" step="1" value={height} onChange={(event) => dimension("height", event.target.value)} /></label></div>
                <label className="is-ratio"><input type="checkbox" checked={locked} onChange={(event) => { changed(); setLocked(event.target.checked); if (event.target.checked && source && Number(width) > 0) setHeight(String(Math.max(1, Math.round(Number(width) * source.height / source.width)))); }} /> Jaga rasio aspek</label>
                <div className="is-presets">{[100, 75, 50, 25].map((percent) => <button key={percent} type="button" onClick={() => { if (source) { changed(); setWidth(String(Math.max(1, Math.round(source.width * percent / 100)))); setHeight(String(Math.max(1, Math.round(source.height * percent / 100)))); } }}>{percent}%</button>)}</div>
                <label className="is-field">Format hasil<select value={format} onChange={(event) => { changed(); setFormat(event.target.value as ImageFormat); }}>{Object.entries(FORMATS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
                {format === "image/png" ? <p className="is-hint">PNG mempertahankan transparansi tanpa kompresi lossy. Untuk file lebih kecil, coba WebP atau perkecil dimensi.</p> : <label className="is-field">Kualitas {quality}%<input aria-label="Kualitas" type="range" min="1" max="100" value={quality} onChange={(event) => { changed(); setQuality(Number(event.target.value)); }} /><small>Kualitas lebih rendah dapat mengurangi ukuran dan detail gambar.</small></label>}
                {format === "image/jpeg" ? <label className="is-field">Warna latar JPG<div className="is-color"><input aria-label="Warna latar JPG" type="color" value={background} onChange={(event) => { changed(); setBackground(event.target.value); }} /><span>{background}</span></div><small>JPG tidak mendukung transparansi. Area transparan diisi warna ini.</small></label> : <p className="is-hint">Area transparan tetap transparan pada hasil {FORMATS[format]}.</p>}
                </>}
                <button type="submit" className="primary-button is-process"><ImagePlus size={17} />{phase === "processing" ? "Memproses…" : mode === "target" ? "Kecilkan foto" : "Buat hasil"}</button>
              </fieldset>
            </form>
            {(source || busy) && <button type="button" className="is-reset" onClick={reset}><RotateCcw size={14} />Hapus & mulai ulang</button>}
            {busy && <p className="is-status" role="status">{phase === "loading" ? "Membuka dan memeriksa gambar…" : processingMessage}</p>}
            {error && <div className="is-error" role="alert">{error}</div>}
          </section>
          <section className="is-preview" aria-labelledby="image-preview-title">
            <div className="is-preview-title"><h2 id="image-preview-title">Preview</h2><span>Gambar asli tetap utuh</span></div>
            {source ? <>
              <div className="is-comparison">
                <figure><figcaption><b>Sebelum</b><span>{source.width} × {source.height} px · {fileSize(source.file.size)}</span></figcaption><div className="is-image"><img src={source.url} alt="Gambar asli" /></div></figure>
                <figure><figcaption><b>Sesudah</b><span>{result ? `${result.width} × ${result.height} px · ${result.targetBytes ? (result.blob.size / 1000).toFixed(1) + " KB" : fileSize(result.blob.size)}` : mode === "target" ? "Tekan Kecilkan foto untuk melihat preview" : "Tekan Buat hasil untuk melihat preview"}</span></figcaption><div className="is-image">{result ? <img src={result.url} alt="Gambar hasil" /> : <p>Hasil akan tampil di sini.</p>}</div></figure>
              </div>
              {result && <div className="is-result" role="status"><div><b>{result.targetBytes ? `Batas ${result.targetBytes / 1000} KB terpenuhi` : difference >= 0 ? `${difference.toFixed(1)}% lebih kecil` : `${Math.abs(difference).toFixed(1)}% lebih besar`}</b><p>{result.name}</p>{result.targetBytes && <p className="is-target-proof">{result.blob.size.toLocaleString("id-ID")} byte dari batas {result.targetBytes.toLocaleString("id-ID")} byte · kualitas JPG {result.quality}%</p>}<small>{result.targetBytes ? "Periksa detail foto dan syarat dimensi pada formulir sebelum mengunggah." : difference < 0 ? "Hasil bisa lebih besar karena format, dimensi, dan kualitas yang dipilih." : "Bandingkan detail gambar sebelum menyimpan hasil."}</small></div><a className="primary-button" href={result.url} download={result.name}><Download size={16} />Unduh {FORMATS[result.format]}</a></div>}
              {!result && <p className="is-hint">Setelah pengaturan diubah, buat hasil kembali agar preview dan unduhan sesuai.</p>}
            </> : <div className="is-empty"><ImagePlus size={42} strokeWidth={1} /><h3>Satu gambar, siap untuk kebutuhanmu.</h3><p>Pilih gambar untuk mulai mengatur ukuran dan formatnya. Tidak ada unggahan ke server untuk file dari perangkat.</p></div>}
            <p className="is-footnote">Pola kotak menandai area transparan. PNG/WebP bisa menyimpannya; JPG memakai warna latar pilihan. Ekspor membuat gambar baru dan tidak mempertahankan seluruh metadata sumber.</p>
          </section>
        </div>
      </main>
    </div>
  </div>;
}
