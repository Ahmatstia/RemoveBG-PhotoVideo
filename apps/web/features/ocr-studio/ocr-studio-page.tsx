"use client";

import { ArrowLeft, Copy, Download, FileSearch, Save, ShieldCheck, Trash2, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { API } from "@/local-api";
import { scanResultFile } from "@/features/document-scanner/scan-result";
import { ToolNavigation } from "@/components/tool-navigation";
import { ApiError, loadOcrDocument, type OcrDocument, type OcrJob, type OcrUpload, request } from "./api";
import "./ocr-studio.css";

export default function OcrStudioPage() {
  const [uploaded, setUploaded] = useState<OcrUpload | null>(null);
  const [language, setLanguage] = useState("id");
  const [pages, setPages] = useState("");
  const [dpi, setDpi] = useState(200);
  const [rotation, setRotation] = useState(0);
  const [job, setJob] = useState<OcrJob | null>(null);
  const [data, setData] = useState<OcrDocument | null>(null);
  const [texts, setTexts] = useState<string[]>([]);
  const [savedTexts, setSavedTexts] = useState<string[]>([]);
  const [hasSaved, setHasSaved] = useState(false);
  const [selected, setSelected] = useState(0);
  const [phase, setPhase] = useState("");
  const [saving, setSaving] = useState(false);
  const [loadingResult, setLoadingResult] = useState(false);
  const [reloadResult, setReloadResult] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const staged = useRef<OcrUpload | null>(null);
  const version = useRef(0);
  const urls = useRef(new Set<string>());
  const dirty = texts.some((text, index) => text !== savedTexts[index]);
  const active = !!job && ["queued", "running"].includes(job.state);
  const blocked = !!phase || active || saving || dirty || loadingResult;
  const page = data?.pages[selected];

  function discard(file: OcrUpload | null) { if (file) void request("/api/uploads/" + file.id, { method: "DELETE" }).catch(() => {}); }
  useEffect(() => () => { version.current++; discard(staged.current); urls.current.forEach((url) => URL.revokeObjectURL(url)); }, []);
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("job");
    if (!id) return;
    const current = version.current;
    const controller = new AbortController();
    request<OcrJob>("/api/jobs/" + encodeURIComponent(id), { signal: controller.signal }).then((restored) => {
      if (current !== version.current) return;
      if (restored.kind !== "ocr") throw new Error("Pekerjaan ini bukan hasil OCR Studio.");
      setJob(restored);
    }).catch((reason) => { if (!controller.signal.aborted && current === version.current) setError(reason.message); });
    return () => controller.abort();
  }, []);
  useEffect(() => {
    if (!job || !active) return;
    let mounted = true;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next = await request<OcrJob>("/api/jobs/" + job!.id, { cache: "no-store" });
        if (!mounted) return;
        setJob(next); setError("");
        if (["queued", "running"].includes(next.state)) timer = setTimeout(poll, 900);
      } catch (reason) {
        if (!mounted) return;
        if (reason instanceof ApiError && reason.status === 404) { setJob((current) => current ? { ...current, state: "failed", error: "Pekerjaan sudah tidak tersedia. Pilih ulang sumber untuk OCR." } : null); return; }
        setError(reason instanceof Error ? reason.message : "Status OCR belum dapat dimuat."); timer = setTimeout(poll, 2500);
      }
    }
    void poll();
    return () => { mounted = false; clearTimeout(timer); };
  }, [job?.id, active]);
  useEffect(() => {
    setData(null); setTexts([]); setSavedTexts([]); setSelected(0); setHasSaved(false);
    if (!job || job.state !== "completed") return;
    const controller = new AbortController();
    const id = job.id;
    setLoadingResult(true);
    loadOcrDocument(id, controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      setData(result.data); setTexts(result.texts); setSavedTexts(result.texts); setHasSaved(result.hasSaved);
      setLanguage(result.data.language); setError("");
    }).catch((reason) => { if (!controller.signal.aborted) setError(reason.message); })
      .finally(() => { if (!controller.signal.aborted) setLoadingResult(false); });
    return () => controller.abort();
  }, [job?.id, job?.state, reloadResult]);

  async function upload(file: File) {
    if (blocked) return;
    if (!file.size || file.size > 25 * 1048576) { setError("Pilih file berisi data, maksimal 25 MB."); return; }
    const current = ++version.current;
    setPhase("Memeriksa gambar/PDF…"); setError(""); setNotice("");
    try {
      const form = new FormData(); form.append("kind", "ocr"); form.append("file", file);
      const result = await request<OcrUpload>("/api/uploads", { method: "POST", body: form });
      if (current !== version.current) { discard(result); return; }
      discard(staged.current); staged.current = result; setUploaded(result); setJob(null); setPages("");
      window.history.replaceState(null, "", "/ocr-studio/");
    } catch (reason) { if (current === version.current) setError(reason instanceof Error ? reason.message : "Sumber belum dapat dibuka."); }
    finally { if (current === version.current) setPhase(""); }
  }

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const id = params.get("source_scan"); if (!id || params.has("job")) return;
    const current = version.current, controller = new AbortController();
    setPhase("Membuka PDF hasil Scan Dokumen…");
    scanResultFile(id, controller.signal).then(async file => {
      if (controller.signal.aborted || current !== version.current) return;
      setPhase(""); await upload(file);
    }).catch(reason => { if (!controller.signal.aborted && current === version.current) { setPhase(""); setError(reason.message); } });
    return () => controller.abort();
  }, []);

  async function start() {
    if (!uploaded || blocked) return;
    setPhase("Menyiapkan pekerjaan OCR…"); setError(""); setNotice("");
    try {
      const form = new FormData(); form.append("payload", JSON.stringify({ kind: "ocr", upload_id: uploaded.id, language, pages, dpi, rotation }));
      const accepted = await request<OcrJob>("/api/jobs", { method: "POST", body: form });
      staged.current = null; setUploaded(null); setJob(accepted);
      window.history.replaceState(null, "", "/ocr-studio/?" + new URLSearchParams({ job: accepted.id }));
    } catch (reason) { setError(reason instanceof Error ? reason.message : "OCR belum dapat dimulai."); }
    finally { setPhase(""); }
  }

  async function save() {
    if (!job || saving || !dirty) return;
    const current = version.current;
    const snapshot = texts.slice();
    setSaving(true); setError(""); setNotice("");
    try {
      await request("/api/jobs/" + job.id + "/ocr-corrections", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ texts: snapshot }) });
      if (current === version.current) { setSavedTexts(snapshot); setHasSaved(true); setNotice("Koreksi tersimpan di PC ini."); }
    } catch (reason) { if (current === version.current) setError((reason instanceof Error ? reason.message : "Koreksi belum tersimpan.") + " Teks di editor tetap tersedia; coba simpan lagi atau unduh TXT."); }
    finally { if (current === version.current) setSaving(false); }
  }

  function download() {
    if (!data) return;
    const content = data.pages.map((item, index) => `=== Halaman ${item.page} ===\n${texts[index]}`).join("\n\n");
    const url = URL.createObjectURL(new Blob([content + "\n"], { type: "text/plain;charset=utf-8" }));
    urls.current.add(url);
    const anchor = document.createElement("a"); anchor.href = url; anchor.download = "hasil-ocr-koreksi.txt";
    document.body.appendChild(anchor); anchor.click(); anchor.remove();
    window.setTimeout(() => { URL.revokeObjectURL(url); urls.current.delete(url); }, 1000);
  }

  async function copy() {
    try {
      if (!navigator.clipboard) throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(texts[selected]);
      setNotice("Teks halaman disalin.");
    } catch { setError("Teks belum dapat disalin. Gunakan Unduh TXT atau salin dari editor."); }
  }

  return <div className="oc-shell">
    <header className="oc-top"><a href="/"><ArrowLeft size={15} />Kembali ke MyTools</a><span><ShieldCheck size={15} />OCR lokal, tanpa API berbayar</span></header>
    <div className="mobile-nav"><ToolNavigation activeTool="ocr-studio" /></div>
    <div className="oc-layout"><aside className="sidebar"><ToolNavigation activeTool="ocr-studio" /><div className="sidebar-tip"><strong>Periksa sebelum dipakai</strong>OCR membantu menyalin teks. Bandingkan dengan sumber dan koreksi ejaan atau urutan baca yang keliru.</div></aside>
      <main className="oc-main"><header className="oc-heading"><h1>OCR Studio</h1><p>Ambil teks dari screenshot, foto dokumen, atau PDF scan. Baca sumber dan hasilnya berdampingan.</p></header>
        <section className="oc-controls" aria-labelledby="ocr-source-title"><div className="oc-file-section"><h2 id="ocr-source-title">Sumber dokumen</h2><label className="oc-upload"><Upload size={20} /><b>{uploaded ? "Ganti sumber" : "Pilih gambar atau PDF"}</b><span>PNG, JPG, WebP diam, PDF biasa · Maks. 25 MB</span><input type="file" aria-label="Pilih sumber OCR" accept=".png,.jpg,.jpeg,.webp,.pdf" disabled={blocked} onChange={(event) => { const file = event.target.files?.[0]; if (file) void upload(file); event.target.value = ""; }} /></label>
          {uploaded && <div className="oc-source-meta"><img src={API + uploaded.preview_url} alt="Preview sumber unggahan" /><div><b>{uploaded.filename}</b><span>{uploaded.details.pages} halaman · {(uploaded.details.size / 1048576).toFixed(2)} MB</span></div><button type="button" aria-label="Hapus sumber OCR" disabled={blocked} onClick={() => { discard(staged.current); staged.current = null; setUploaded(null); setError(""); }}><Trash2 size={15} /></button></div>}
          <p className="oc-limit">Satu file; maks. 20 halaman OCR per job. Gambar maks. 20 MP/8.192 px per sisi. PDF terkunci/formulir interaktif belum didukung.</p>
        </div><fieldset className="oc-settings" disabled={blocked}><legend>Pengaturan OCR</legend><label>Bahasa<select value={language} onChange={(event) => setLanguage(event.target.value)}><option value="id">Indonesia / campuran Inggris</option><option value="en">Inggris</option></select></label>
          {uploaded?.details.format === "pdf" && <><label>Halaman PDF<input value={pages} onChange={(event) => setPages(event.target.value)} maxLength={2000} placeholder="1-3,5" /><small>Kosong = semua, maksimal 20 halaman. Nomor mulai dari 1.</small></label><label>Resolusi PDF<select value={dpi} onChange={(event) => setDpi(Number(event.target.value))}>{[150, 200, 300].map((value) => <option key={value} value={value}>{value} DPI</option>)}</select><small>Maks. 16 MP/halaman, 80 MP total. Turunkan DPI bila batas terlampaui.</small></label></>}
          <label>Putar sebelum OCR<select value={rotation} onChange={(event) => setRotation(Number(event.target.value))}><option value={0}>Sesuai sumber</option><option value={90}>90° searah jarum jam</option><option value={180}>180°</option><option value={270}>270° searah jarum jam</option></select></label>
          <button type="button" className="primary-button" disabled={!uploaded || blocked} onClick={() => void start()}><FileSearch size={16} />Mulai OCR</button>
        </fieldset></section>
        {(phase || active) && <div className="oc-progress" role="status"><b>{phase || job?.message}</b>{active && <><progress aria-label="Progres OCR" max={1} value={job?.progress} /><button type="button" className="secondary-button" onClick={() => { void request("/api/jobs/" + job!.id + "/cancel", { method: "POST" }).catch((reason) => setError(reason.message)); }}>Batalkan OCR</button></>}<small>Model pertama kali memerlukan unduhan; setelah tersimpan, OCR diproses secara lokal di CPU.</small></div>}
        {error && <p className="oc-error" role="alert">{error}</p>}{notice && <p role="status" className="oc-notice">{notice}</p>}
        {job && ["failed", "cancelled"].includes(job.state) && <p className="oc-error" role="alert">{job.error || job.message} Pilih ulang sumber untuk memulai lagi.</p>}
        {loadingResult && <p role="status">Memuat hasil dan koreksi tersimpan…</p>}
        {job?.state === "completed" && !data && !loadingResult && <button className="secondary-button" type="button" onClick={() => setReloadResult((value) => value + 1)}>Muat ulang hasil OCR</button>}
        {job?.state === "completed" && data && page && <section className="oc-results" aria-labelledby="ocr-result-title"><header className="oc-result-header"><div><h2 id="ocr-result-title">Periksa hasil OCR</h2><p>{data.source_name} · {data.pages.length} halaman hasil</p></div><label>Halaman hasil<select value={selected} onChange={(event) => { setSelected(Number(event.target.value)); setNotice(""); }}>{data.pages.map((item, index) => <option value={index} key={item.page}>Halaman {item.page}{!texts[index]?.trim() ? " — tanpa teks" : ""}</option>)}</select></label></header>
          <div className="oc-comparison"><figure><figcaption>Sumber halaman {page.page}</figcaption><a href={API + "/api/jobs/" + job!.id + "/files/" + page.preview_key} target="_blank" rel="noopener noreferrer"><img src={API + "/api/jobs/" + job!.id + "/files/" + page.preview_key} alt={`Sumber OCR halaman ${page.page}`} /></a><small>Preview diperkecil; klik untuk membuka lebih besar. File asli di perangkat tetap utuh.</small></figure>
            <div className="oc-editor"><label htmlFor="ocr-text">Teks halaman {page.page}</label><textarea id="ocr-text" value={texts[selected] ?? ""} maxLength={200000} disabled={saving || !!phase} spellCheck={false} onChange={(event) => { setTexts((current) => current.map((text, index) => index === selected ? event.target.value : text)); setNotice(""); }} />
              {!page.text.trim() && <p className="oc-limit">Tidak ada teks terdeteksi pada sumber ini. Kamu dapat mengetik koreksi, atau mencoba sumber lebih jelas.</p>}
              <div className="oc-save-state"><span>{dirty ? "Ada perubahan yang belum disimpan." : hasSaved ? "Koreksi tersimpan." : "Teks OCR asli; belum ada koreksi."}</span><span>{(texts[selected]?.length ?? 0).toLocaleString("id-ID")} karakter</span></div>
              <div className="oc-actions"><button type="button" className="primary-button" disabled={!dirty || saving || !!phase} onClick={() => void save()}><Save size={15} />{saving ? "Menyimpan…" : "Simpan koreksi"}</button><button type="button" className="secondary-button" disabled={!texts[selected]?.trim()} onClick={() => void copy()}><Copy size={15} />Salin halaman</button><button type="button" className="secondary-button" disabled={!texts.some((text) => text.trim())} onClick={download}><Download size={15} />Unduh TXT</button></div>
              <div className="oc-reset-actions"><button type="button" disabled={!dirty || saving || !!phase} onClick={() => { setTexts(savedTexts.slice()); setError(""); setNotice("Perubahan yang belum disimpan dibuang."); }}>Buang perubahan</button><button type="button" disabled={saving || !!phase || texts.every((text, index) => text === data.pages[index].text)} onClick={() => { setTexts(data.pages.map((item) => item.text)); setNotice("Teks OCR asli dipulihkan di editor. Simpan untuk menerapkan pemulihan."); }}>Pulihkan teks OCR asli</button><a href={API + "/api/jobs/" + job!.id + "/files/txt?download=1"}>Unduh TXT asli</a></div>
            </div></div><p className="oc-footnote">Hasil berupa teks biasa, bukan rekonstruksi tata letak. Tabel, beberapa kolom, ejaan dan tulisan tangan bisa keliru. Teks asli tetap terpisah; simpan koreksi agar tersedia setelah reload. Ekspor TXT memakai isi editor saat ini, termasuk perubahan yang belum tersimpan. Hasil/riwayat mengikuti retensi tujuh hari.</p>
        </section>}
        {!data && !active && !loadingResult && <section className="oc-empty"><FileSearch size={38} strokeWidth={1} /><h2>Dari gambar menjadi teks yang bisa dipakai.</h2><p>Pilih sumber yang tajam dan tegak. Setelah OCR selesai, bandingkan tiap halaman, koreksi hasilnya, lalu salin atau unduh TXT.</p></section>}
      </main></div>
  </div>;
}
