"use client";

import { ArrowLeft, CalendarDays, Download, ImagePlus, Redo2, ShieldCheck, Trash2, Type, Undo2, Upload } from "lucide-react";
import { type PointerEvent, useEffect, useRef, useState } from "react";
import { ToolNavigation } from "@/components/tool-navigation";
import { API } from "@/local-api";
import { scanResultFile } from "@/features/document-scanner/scan-result";
import { SignaturePad } from "@/features/signature-maker/signature-pad";
import { ApiError, type EditorElement, type EditorJob, type FontConfig, type Uploaded, elementBox, fitElement, request } from "./editor-model";
import "./pdf-editor.css";

function discard(item: Uploaded | null) { if (item) void request("/api/uploads/" + item.id, { method: "DELETE" }).catch(() => {}); }
export default function PdfEditorPage() {
  const [pdf, setPdf] = useState<Uploaded | null>(null);
  const [signature, setSignature] = useState<Uploaded | null>(null);
  const [font, setFont] = useState<FontConfig | null>(null);
  const [elements, setElements] = useState<EditorElement[]>([]);
  const [undo, setUndo] = useState<EditorElement[][]>([]);
  const [redo, setRedo] = useState<EditorElement[][]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(100);
  const [insertion, setInsertion] = useState({ x: .1, y: .1 });
  const [readyKey, setReadyKey] = useState("");
  const [job, setJob] = useState<EditorJob | null>(null);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const [fontError, setFontError] = useState("");
  const [fontRetry, setFontRetry] = useState(0);
  const [backup, setBackup] = useState<{ pdf: File; signature: File | null; elements: EditorElement[]; page: number } | null>(null);
  const [drawOpen, setDrawOpen] = useState(false);
  const sourceFiles = useRef<{ pdf: File | null; signature: File | null }>({ pdf: null, signature: null });
  const sources = useRef<{ pdf: Uploaded | null; signature: Uploaded | null }>({ pdf: null, signature: null });
  const version = useRef(0);
  const paper = useRef<HTMLDivElement>(null);
  const drag = useRef<{ id: number; element: EditorElement; initial: EditorElement[]; clientX: number; clientY: number; resize: boolean; moved: boolean } | null>(null);
  const active = !!job && ["queued", "running"].includes(job.state);
  const busy = !!working || active;
  const pageSize = pdf?.details.page_sizes?.[page - 1];
  const currentKey = `${pdf?.id}:${page}`;
  const previewReady = !!pdf && readyKey === currentKey;
  const current = elements.find((element) => element.id === selected);
  const problems = !pdf || !font ? [] : elements.flatMap((element) => {
    const size = pdf.details.page_sizes![element.page - 1];
    const box = elementBox(element, size, signature, font);
    const problem = box.error || (box.width > 1 || box.height > 1 ? "Teks/gambar melebihi halaman. Kecilkan ukuran atau pisahkan teks menjadi beberapa baris." : "");
    return problem ? [`Halaman ${element.page}: ${problem}`] : [];
  });
  if (elements.filter((element) => element.type === "text").reduce((sum, element) => sum + (element.type === "text" ? element.text.length : 0), 0) > 10000) problems.push("Jumlah teks maksimal 10.000 karakter.");

  useEffect(() => () => { version.current++; discard(sources.current.pdf); discard(sources.current.signature); }, []);
  useEffect(() => { if(new URLSearchParams(window.location.search).get("draw_signature")==="1")setDrawOpen(true); }, []);
  useEffect(() => { setInsertion({ x: .1, y: .1 }); drag.current = null; }, [pdf?.id, page]);
  useEffect(() => {
    if (active || (!elements.length && (!backup || job?.state === "completed"))) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [elements.length, active, backup, job?.state]);
  useEffect(() => {
    let mounted = true; let loaded: FontFace | null = null;
    const controller = new AbortController(); setFontError(""); setFont(null);
    request<FontConfig>("/api/pdf-editor/config", { signal: controller.signal }).then(async (config) => {
      const face = await new FontFace(config.family, `url("${API + config.font_url}")`).load();
      if (mounted) { document.fonts.add(face); loaded = face; setFont(config); }
    }).catch(() => { if (mounted) setFontError("Font pratinjau belum dapat dimuat. Coba lagi agar teks sesuai dengan PDF hasil."); });
    return () => { mounted = false; controller.abort(); if (loaded) document.fonts.delete(loaded); };
  }, [fontRetry]);
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("job");
    if (!id) return;
    const revision = version.current; const controller = new AbortController();
    request<EditorJob>("/api/jobs/" + encodeURIComponent(id), { signal: controller.signal }).then((restored) => {
      if (revision !== version.current) return;
      if (restored.kind !== "pdf-editor") throw new Error("Pekerjaan ini bukan hasil editor teks/tanda tangan PDF.");
      setJob(restored);
    }).catch((reason) => { if (!controller.signal.aborted && revision === version.current) setError(reason.message); });
    return () => controller.abort();
  }, []);
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.state)) return;
    let mounted = true; let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const snapshot = await request<EditorJob>("/api/jobs/" + job!.id, { cache: "no-store" });
        if (!mounted) return;
        setJob(snapshot); setError("");
        if (["queued", "running"].includes(snapshot.state)) timer = setTimeout(poll, 800);
      } catch (reason) {
        if (!mounted) return;
        if (reason instanceof ApiError && reason.status === 404) { setJob((old) => old ? { ...old, state: "failed", error: "Pekerjaan sudah tidak tersedia. Pilih ulang sumber untuk memulai lagi." } : null); return; }
        setError(reason instanceof Error ? reason.message : "Status belum dapat dimuat; mencoba lagi…"); timer = setTimeout(poll, 2500);
      }
    }
    void poll(); return () => { mounted = false; clearTimeout(timer); };
  }, [job?.id, job?.state]);

  function commit(next: EditorElement[]) { setUndo((old) => [...old, elements].slice(-30)); setRedo([]); setElements(next); setError(""); }
  function edit(next: EditorElement) {
    if (!pdf || !font) return;
    const fitted = fitElement(next, pdf.details.page_sizes![next.page - 1], signature, font);
    commit(elements.map((element) => element.id === fitted.id ? fitted : element));
  }
  function clearElements() { commit([]); setSelected(null); }
  async function upload(file: File | undefined, type: "pdf" | "signature") {
    if (!file || busy) return;
    if ((type === "pdf" && elements.length) || (type === "signature" && elements.some((element) => element.type === "signature"))) { setError("Ekspor PDF atau hapus elemen terkait sebelum mengganti sumbernya. Perubahanmu tetap tersedia."); return; }
    if (!file.size || file.size > (type === "pdf" ? 25 : 5) * 1048576) { setError(type === "pdf" ? "Pilih PDF tidak kosong, maksimal 25 MB." : "Pilih PNG tidak kosong, maksimal 5 MB."); return; }
    const revision = ++version.current; setWorking("Memeriksa file…"); setError("");
    const form = new FormData(); form.append("kind", "pdf-editor"); form.append("file", file);
    try {
      const uploaded = await request<Uploaded>("/api/uploads", { method: "POST", body: form });
      if (revision !== version.current) { discard(uploaded); return; }
      if (uploaded.details.format !== type) { discard(uploaded); throw new Error(type === "pdf" ? "Pilih sumber PDF." : "Pilih PNG tanda tangan."); }
      discard(sources.current[type]); sources.current[type] = uploaded;
      sourceFiles.current[type] = file; setBackup(null);
      if (type === "pdf") { setPdf(uploaded); setPage(1); setSelected(null); setReadyKey(""); }
      else setSignature(uploaded);
      setUndo([]); setRedo([]); setJob(null); window.history.replaceState(null, "", "/pdf-studio/editor/");
      return true;
    } catch (reason) { if (revision === version.current) setError(reason instanceof Error ? reason.message : "File belum dapat dibuka."); return false; }
    finally { if (revision === version.current) setWorking(""); }
  }
  useEffect(() => {
    if (!font) return;
    const params = new URLSearchParams(window.location.search);
    const id = params.get("source_scan"); if (!id || params.has("job")) return;
    const revision = version.current, controller = new AbortController();
    setWorking("Membuka PDF hasil Scan Dokumen…");
    scanResultFile(id, controller.signal).then(async file => {
      if (controller.signal.aborted || revision !== version.current) return;
      setWorking(""); await upload(file, "pdf");
    }).catch(reason => { if (!controller.signal.aborted && revision === version.current) { setWorking(""); setError(reason.message); } });
    return () => controller.abort();
  }, [font]);
  function add(type: "text" | "date" | "signature") {
    if (!pdf || !font || !pageSize || !previewReady || elements.length >= 100) return;
    const base = { id: crypto.randomUUID(), page, ...insertion };
    let element: EditorElement;
    if (type === "signature") {
      if (!signature) return;
      const maximum = pageSize.height / pageSize.width * signature.details.width! / signature.details.height! * .8;
      if (maximum < .01) { setError("Gambar tanda tangan terlalu tinggi untuk halaman ini. Gunakan PNG dengan area kosong yang sudah dipotong."); return; }
      element = { ...base, type, width: Math.min(.25, maximum) };
    } else element = { ...base, type: "text", text: type === "date" ? new Date().toLocaleDateString("id-ID", { day: "2-digit", month: "2-digit", year: "numeric" }) : "Nama lengkap", font_size: 12, color: "#17211e" };
    element = fitElement(element, pageSize, signature, font); commit([...elements, element]); setSelected(element.id);
    const box = elementBox(element, pageSize, signature, font);
    setInsertion({ x: element.x, y: element.y + box.height + .025 < .9 ? element.y + box.height + .025 : .1 });
  }
  function pointerDown(event: PointerEvent<HTMLElement>, element: EditorElement, resize = false) {
    if (busy) return;
    event.stopPropagation(); event.preventDefault(); event.currentTarget.closest<HTMLElement>(".pe-element")?.focus({ preventScroll: true }); event.currentTarget.setPointerCapture(event.pointerId);
    setSelected(element.id);
    drag.current = { id: event.pointerId, element, initial: elements, clientX: event.clientX, clientY: event.clientY, resize, moved: false };
  }
  function pointerMove(event: PointerEvent<HTMLElement>) {
    const move = drag.current, bounds = paper.current?.getBoundingClientRect();
    if (!move || move.id !== event.pointerId || !bounds || !pageSize || !font || busy) return;
    const next = { ...move.element };
    if (move.resize && next.type === "signature" && signature) {
      const dx = event.clientX - move.clientX, dy = (event.clientY - move.clientY) * signature.details.width! / signature.details.height!;
      const maximum = Math.min(1 - next.x, (1 - next.y) * pageSize.height / pageSize.width * signature.details.width! / signature.details.height!);
      next.width = Math.max(.01, Math.min(maximum, next.width + (Math.abs(dx) > Math.abs(dy) ? dx : dy) / bounds.width));
    } else { next.x += (event.clientX - move.clientX) / bounds.width; next.y += (event.clientY - move.clientY) / bounds.height; }
    if (!move.moved) { setUndo((old) => [...old, move.initial].slice(-30)); setRedo([]); move.moved = true; }
    const fitted = fitElement(next, pageSize, signature, font);
    setElements(move.initial.map((entry) => entry.id === fitted.id ? fitted : entry));
  }
  async function start() {
    if (!pdf || !font || busy || !elements.length || problems.length || !previewReady) return;
    setWorking("Menyiapkan ekspor…"); setError("");
    const form = new FormData(); form.append("payload", JSON.stringify({ kind: "pdf-editor", upload_ids: [pdf.id, ...(signature ? [signature.id] : [])], elements }));
    try {
      const accepted = await request<EditorJob>("/api/jobs", { method: "POST", body: form });
      if (sourceFiles.current.pdf) setBackup({ pdf: sourceFiles.current.pdf, signature: sourceFiles.current.signature, elements, page });
      sources.current = { pdf: null, signature: null }; setPdf(null); setSignature(null); setElements([]); setUndo([]); setRedo([]); setSelected(null); setJob(accepted);
      window.history.replaceState(null, "", "/pdf-studio/editor/?" + new URLSearchParams({ job: accepted.id }));
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Ekspor belum dapat dimulai; elemen tetap tersedia."); }
    finally { setWorking(""); }
  }

  async function restoreDraft() {
    if (!backup || busy) return;
    const snapshot = backup, revision = ++version.current;
    const added: Uploaded[] = []; setWorking("Membuka kembali draf lokal…"); setError("");
    try {
      for (const file of [snapshot.pdf, snapshot.signature].filter((value): value is File => !!value)) {
        const form = new FormData(); form.append("kind", "pdf-editor"); form.append("file", file);
        const uploaded = await request<Uploaded>("/api/uploads", { method: "POST", body: form });
        added.push(uploaded);
        if (revision !== version.current) { added.forEach(discard); return; }
      }
      sources.current = { pdf: added[0], signature: added[1] ?? null };
      sourceFiles.current = { pdf: snapshot.pdf, signature: snapshot.signature };
      setPdf(added[0]); setSignature(added[1] ?? null); setElements(snapshot.elements); setPage(snapshot.page); setReadyKey("");
      setUndo([]); setRedo([]); setSelected(null); setJob(null);
      window.history.replaceState(null, "", "/pdf-studio/editor/");
    } catch (reason) { added.forEach(discard); if (revision === version.current) setError(reason instanceof Error ? reason.message : "Draf belum dapat dibuka; salinan lokal tetap tersedia."); }
    finally { if (revision === version.current) setWorking(""); }
  }

  return <div className="pe-shell"><header className="pe-top"><a href="/pdf-studio/"><ArrowLeft size={15} />Kembali ke PDF Studio</a><span><ShieldCheck size={15} />Dokumen diproses lokal</span></header>
    <div className="mobile-nav"><ToolNavigation activeTool="pdf-studio" /></div><div className="pe-layout"><aside className="sidebar"><ToolNavigation activeTool="pdf-studio" /><div className="sidebar-tip"><strong>PDF asli tetap utuh</strong>Ekspor membuat file baru. PNG unggahan dibersihkan setelah job; hasil dan riwayat tersedia tujuh hari.</div></aside>
      <main className="pe-main"><header className="pe-heading"><h1>Isi & tanda tangan PDF</h1><p>Tambahkan nama, tanggal, dan gambar tanda tangan. Pilih halaman, atur posisi, lalu ekspor PDF baru.</p></header>
        <section className="pe-upload-bar"><label><Upload size={18} /><b>{pdf ? "Ganti PDF" : "Pilih PDF"}</b><input aria-label="PDF untuk diisi" type="file" accept=".pdf" disabled={busy || !font} onChange={(event) => { void upload(event.target.files?.[0], "pdf"); event.target.value = ""; }} /><span>{pdf?.filename || "PDF biasa, maksimal 25 MB / 200 halaman"}</span></label><label><ImagePlus size={18} /><b>{signature ? "Ganti PNG tanda tangan" : "Pilih PNG tanda tangan"}</b><input aria-label="PNG tanda tangan" type="file" accept=".png" disabled={busy || !font} onChange={(event) => { void upload(event.target.files?.[0], "signature"); event.target.value = ""; }} /><span>{signature?.filename || "Opsional · PNG transparan · 5 MB / 4 MP"}</span></label></section>
        {!font && !fontError && <p role="status" className="pe-notice">Menyiapkan editor dan font pratinjau…</p>}
        {fontError && <p role="alert" className="pe-error">{fontError} <button type="button" onClick={() => setFontRetry((value) => value + 1)}>Coba muat font</button></p>}
        {working && <p role="status" className="pe-notice">{working}</p>}{error && <p role="alert" className="pe-error">{error}</p>}
        <details id="buat-tanda-tangan" className="pe-signature-maker" open={drawOpen} onToggle={event=>setDrawOpen(event.currentTarget.open)}><summary>Buat tanda tangan dengan mouse / jari</summary>{elements.some(element=>element.type==="signature")&&<p className="pe-hint">Tanda tangan sudah ditempatkan. Hapus elemen tanda tangan pada PDF sebelum mengganti PNG; gambar di bawah tetap bisa diunduh.</p>}<SignaturePad disabled={busy||!font||elements.some(element=>element.type==="signature")} onUse={async file=>{if(!await upload(file,"signature"))throw new Error("Tanda tangan belum dipasang. Periksa pesan editor, lalu coba lagi; gambar tetap tersedia.");}}/></details>
        {pdf && pageSize && <div className="pe-workspace"><section className="pe-viewer" aria-label="Editor halaman PDF"><div className="pe-page-nav"><label>Halaman<select aria-label="Halaman PDF" value={page} disabled={busy} onChange={(event) => { setPage(Number(event.target.value)); setSelected(null); }}>{pdf.details.page_sizes!.map((_, index) => <option key={index} value={index + 1}>{index + 1} dari {pdf.details.pages}</option>)}</select></label><label>Zoom<select aria-label="Zoom halaman" value={zoom} onChange={(event)=> {setZoom(Number(event.target.value));drag.current=null;}}>{[100,125,150,200].map((value)=><option key={value} value={value}>{value}%</option>)}</select></label><span>{elements.filter((element) => element.page === page).length} elemen pada halaman ini</span></div>
          <div className="pe-zoom-scroll"><div ref={paper} className="pe-paper" style={{ width: `${zoom}%`, aspectRatio: `${pageSize.width}/${pageSize.height}` }} onPointerDown={(event) => { if (!busy && event.target === event.currentTarget) { const bounds = event.currentTarget.getBoundingClientRect(); setInsertion({ x: Math.max(0,Math.min(1,(event.clientX-bounds.left)/bounds.width)), y: Math.max(0,Math.min(1,(event.clientY-bounds.top)/bounds.height)) }); setSelected(null); } }}>
            <img key={currentKey} className="pe-page-image" src={API + `/api/uploads/${pdf.id}/editor-page/${page}`} alt={`Halaman sumber ${page}`} onLoad={() => setReadyKey(currentKey)} onError={() => { setReadyKey(""); setError("Pratinjau sumber tidak tersedia. Pilih ulang PDF setelah mengekspor atau menghapus elemen."); }} />
            {font && previewReady && elements.filter((element) => element.page === page).map((element) => {
              const box = elementBox(element, pageSize, signature, font);
              const width = box.width * pageSize.width, height = box.height * pageSize.height;
              const drawSize = element.type === "text" ? Math.max(6, Math.min(96, element.font_size || 6)) : 12;
              return <div key={element.id} className={`pe-element${selected === element.id ? " is-selected" : ""}`} role="button" tabIndex={busy ? -1 : 0} aria-label={`${element.type === "text" ? "Teks " + element.text : "Tanda tangan"}; pilih dan geser`} data-element-id={element.id} style={{ left: `${element.x*100}%`, top: `${element.y*100}%`, width: `${box.width*100}%`, height: `${box.height*100}%` }} onClick={() => setSelected(element.id)}
                onPointerDown={(event) => pointerDown(event, element)} onPointerMove={pointerMove} onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }} onLostPointerCapture={() => { drag.current = null; }} onKeyDown={(event) => {
                  if (busy) return;
                  const step = event.shiftKey ? .02 : .005;
                  const offsets: Record<string, [number, number]> = { ArrowLeft: [-step,0], ArrowRight: [step,0], ArrowUp:[0,-step], ArrowDown:[0,step] };
                  if (offsets[event.key]) { event.preventDefault(); const [dx,dy] = offsets[event.key]; edit({ ...element, x: element.x+dx, y: element.y+dy }); }
                  else if (event.key === "Delete") { event.preventDefault(); commit(elements.filter((entry) => entry.id !== element.id)); setSelected(null); }
                  else if (event.key === "Enter" || event.key === " ") { event.preventDefault(); setSelected(element.id); }
                }}>
                {element.type === "text" ? <svg width="100%" height="100%" viewBox={`0 0 ${width} ${height}`} aria-hidden="true"><text fill={element.color} fontFamily={font.family} fontSize={drawSize} style={{ fontKerning: "none", fontVariantLigatures: "none", whiteSpace: "pre" }}>{element.text.split("\n").map((line, index) => <tspan key={index} x={font.padding_ratio*drawSize} y={(font.baseline_ratio+index*font.line_height_ratio)*drawSize}>{line}</tspan>)}</text></svg> : signature && <><img src={API+signature.preview_url} alt="" draggable={false} />{selected === element.id && !busy && <span className="pe-resize" aria-hidden="true" onPointerDown={(event) => pointerDown(event, element, true)} onPointerMove={pointerMove} onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }} />}</>}
              </div>;
            })}
          </div></div><p className="pe-hint">Klik halaman untuk posisi elemen baru, atau klik elemen untuk memilih. Seret dengan mouse/sentuhan atau gunakan tombol panah; Shift memperbesar langkah. Garis pilihan tidak ikut diekspor.</p>
        </section><aside className="pe-controls"><h2>Tambahkan elemen</h2><div className="pe-add"><button type="button" disabled={busy || !font || !previewReady || elements.length>=100} onClick={() => add("text")}><Type size={16} />Teks</button><button type="button" disabled={busy || !font || !previewReady || elements.length>=100} onClick={() => add("date")}><CalendarDays size={16} />Tanggal</button><button type="button" disabled={busy || !font || !previewReady || !signature || elements.length>=100} onClick={() => add("signature")}><ImagePlus size={16} />Tanda tangan</button></div>
          <div className="pe-history"><button type="button" disabled={busy || !undo.length} onClick={() => { setRedo((old)=>[...old,elements]); setElements(undo[undo.length-1]); setUndo(undo.slice(0,-1)); setSelected(null); }}><Undo2 size={14} />Urungkan</button><button type="button" disabled={busy || !redo.length} onClick={() => { setUndo((old)=>[...old,elements]); setElements(redo[redo.length-1]); setRedo(redo.slice(0,-1)); setSelected(null); }}><Redo2 size={14} />Ulangi</button></div>
          {current ? <fieldset disabled={busy}><legend>Elemen pilihan</legend>{current.type === "text" ? <><label>Isi teks<textarea aria-label="Isi teks" value={current.text} maxLength={500} rows={4} onChange={(event)=>edit({...current,text:event.target.value.replace(/\r\n?/g,"\n")})} /></label><label>Ukuran teks (pt)<input aria-label="Ukuran teks (pt)" type="number" min="6" max="96" value={current.font_size || ""} onChange={(event)=> { const value=Number(event.target.value); if(Number.isFinite(value)) edit({...current,font_size:value}); }} /></label><label>Warna teks<input aria-label="Warna teks" type="color" value={current.color} onChange={(event)=>edit({...current,color:event.target.value})} /></label></> : <label>Lebar tanda tangan (%)<input aria-label="Lebar tanda tangan (%)" type="range" min="1" max={Math.min(100,(pageSize.height/pageSize.width*signature!.details.width!/signature!.details.height!)*100)} step="0.5" value={current.width*100} onChange={(event)=>edit({...current,width:Number(event.target.value)/100})} /><small>{(current.width*100).toFixed(1)}% dari lebar halaman. Rasio gambar tetap.</small></label>}
            <div className="pe-position"><label>Dari kiri (%)<input aria-label="Dari kiri (%)" type="number" min="0" max="100" step="0.1" value={Number((current.x*100).toFixed(2))} onChange={(event)=> { const value=Number(event.target.value); if(Number.isFinite(value)) edit({...current,x:value/100}); }} /></label><label>Dari atas (%)<input aria-label="Dari atas (%)" type="number" min="0" max="100" step="0.1" value={Number((current.y*100).toFixed(2))} onChange={(event)=> { const value=Number(event.target.value); if(Number.isFinite(value)) edit({...current,y:value/100}); }} /></label></div>
            <button type="button" className="pe-delete" onClick={()=> { commit(elements.filter((entry)=>entry.id!==current.id)); setSelected(null); }}><Trash2 size={14} />Hapus elemen</button>
          </fieldset> : <p className="pe-hint">Tambahkan atau pilih elemen pada halaman untuk mengatur isi, posisi dan ukurannya.</p>}
          <h3>Elemen dokumen ({elements.length}/100)</h3><ol className="pe-elements">{elements.map((element,index)=><li key={element.id}><button type="button" disabled={busy} aria-pressed={selected===element.id} onClick={()=> {setPage(element.page);setSelected(element.id);}}>{index+1}. {element.type==="text" ? element.text.slice(0,45)||"Teks kosong" : "Tanda tangan"}<small>Halaman {element.page}</small></button></li>)}</ol>
          {!!elements.length && <button type="button" className="pe-clear" disabled={busy} onClick={clearElements}>Hapus semua elemen</button>}
          {!!problems.length && <p role="alert" className="pe-error">{problems[0]}</p>}
          <button className="primary-button" type="button" disabled={busy || !font || !previewReady || !elements.length || !!problems.length} onClick={()=>void start()}>Ekspor PDF baru</button>
          <p className="pe-hint">Draf hanya ada di tab ini sampai diekspor. Font Sans mendukung Latin/Indonesia. Tanda tangan adalah gambar yang ditempel, tanpa sertifikat digital.</p>
        </aside></div>}
        {!pdf && !job && <section className="pe-empty"><Type size={38} /><h2>Mulai dari PDF yang ingin diisi</h2><p>Tambahkan teks dan gambar di atas halaman dokumen biasa. PDF terkunci, formulir interaktif, dan PDF bertanda tangan digital belum didukung.</p></section>}
        {job && <section className="pe-result" aria-live="polite"><h2>{job.state==="completed" ? "PDF selesai" : job.state==="failed" ? "Ekspor gagal" : job.state==="cancelled" ? "Dibatalkan" : "Mengekspor PDF"}</h2>{backup && !active && <button type="button" className="secondary-button pe-restore" disabled={busy} onClick={()=>void restoreDraft()}>Buka kembali draf</button>}<progress value={job.progress} max="1" aria-label="Progres ekspor PDF" /><p>{job.error || job.message}</p>{active && <button type="button" className="secondary-button" onClick={()=>{void request(`/api/jobs/${job.id}/cancel`,{method:"POST"}).catch((reason)=>setError(reason.message));}}>Batalkan ekspor</button>}
          {job.state==="completed" && job.result && <><p>{job.result.elements} elemen pada halaman {job.result.edited_pages.join(", ")} · {job.result.pages} halaman dokumen.</p>{job.result.files.preview && <figure><img src={API+`/api/jobs/${job.id}/files/preview`} alt={`Hasil halaman ${job.result.preview_page}`} /><figcaption>Pratinjau hasil halaman {job.result.preview_page}. Unduh PDF untuk memeriksa seluruh halaman.</figcaption></figure>}{job.result.files.result ? <a className="primary-button" href={API+`/api/jobs/${job.id}/files/result?download=true`}><Download size={16} />Unduh PDF</a> : <p className="pe-error">File hasil tidak tersedia di disk. Pilih ulang sumber untuk memproses kembali.</p>}<p className="pe-hint">{job.result.note} Untuk mengedit kembali, pilih ulang PDF hasil atau sumber.</p></>}
        </section>}
      </main>
    </div>
  </div>;
}
