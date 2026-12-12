"use client";

import { Download, Redo2, ShieldCheck, Trash2, Undo2, Upload } from "lucide-react";
import { useEffect, useRef, useState, type PointerEvent } from "react";
import { useClientReady } from "@/components/use-draft-warning";
import { StudioShell } from "@/components/studio-shell";
import { decodeImage, MAX_IMAGE_BYTES } from "../image-studio/image-processing";
import { exportRedacted, MAX_REDACTIONS, paintRedactions, pixelRect, type RedactionRect } from "./redaction";
import "./privacy-redactor.css";

type Source = { bitmap: ImageBitmap };
type Result = { blob: Blob; url: string };
export default function PrivacyRedactorPage() {
  const [source, setSource] = useState<Source | null>(null);
  const [history, setHistory] = useState<RedactionRect[][]>([[]]);
  const [index, setIndex] = useState(0);
  const [draft, setDraft] = useState<RedactionRect | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [phase, setPhase] = useState("");
  const [error, setError] = useState("");
  const [zoom, setZoom] = useState("fit");
  const [confirmed, setConfirmed] = useState(false);
  const [saved, setSaved] = useState(false);
  const [coordinates, setCoordinates] = useState({ x: "0", y: "0", width: "100", height: "50" });
  const canvas = useRef<HTMLCanvasElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const version = useRef(0);
  const gesture = useRef<{ pointer: number; x: number; y: number } | null>(null);
  const rectangles = history[index];
  const ready = useClientReady();
  const busy = !ready || !!phase;
  useEffect(() => () => { version.current++; }, []);
  useEffect(() => () => { source?.bitmap.close(); }, [source]);
  useEffect(() => () => { if (result) URL.revokeObjectURL(result.url); }, [result]);
  useEffect(() => {
    if (!source || !canvas.current) return;
    try { paintRedactions(canvas.current, source.bitmap, rectangles); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Pratinjau gagal."); }
  }, [source, rectangles]);
  useEffect(() => {
    if (!source || saved) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn); return () => window.removeEventListener("beforeunload", warn);
  }, [source, saved]);
  useEffect(() => {
    const id = new URLSearchParams(window.location.hash.slice(1)).get("import");
    const opener = window.opener;
    if (!id || !opener) return;
    setPhase("Menunggu gambar dari tab asal…");
    const receive = (event: MessageEvent) => {
      if (event.origin !== window.location.origin || event.source !== opener || event.data?.type !== "mytools-redaction-image" || event.data.id !== id || !(event.data.blob instanceof Blob)) return;
      cleanup(); window.history.replaceState(null, "", window.location.pathname);
      void openFile(new File([event.data.blob], "gambar-dari-mytools.png", { type: event.data.blob.type }));
    };
    const timer = window.setTimeout(() => { cleanup(); setPhase(""); setError("Gambar belum diterima. Kembali ke tab asal dan coba lagi, atau pilih gambar dari komputer."); }, 55000);
    const cleanup = () => { clearTimeout(timer); window.removeEventListener("message", receive); };
    window.addEventListener("message", receive);
    opener.postMessage({ type: "mytools-redaction-ready", id }, window.location.origin);
    return cleanup;
  }, []);
  async function openFile(file: File) {
    const current = ++version.current; setPhase("Memeriksa gambar…"); setError("");
    try {
      const { bitmap } = await decodeImage(file);
      if (current !== version.current) { bitmap.close(); return; }
      setSource({ bitmap }); setHistory([[]]); setIndex(0); setDraft(null); gesture.current = null;
      setResult(null); setConfirmed(false); setSaved(false); setZoom("fit");
      setCoordinates({ x: "0", y: "0", width: String(Math.min(100, bitmap.width)), height: String(Math.min(50, bitmap.height)) });
    } catch (reason) { if (current === version.current) setError(reason instanceof Error ? reason.message : "Gambar belum dapat dibuka."); }
    finally { if (current === version.current) setPhase(""); }
  }
  function invalidate() { setResult(null); setConfirmed(false); setSaved(false); setError(""); }
  function commit(next: RedactionRect[]) {
    if (busy) return;
    if (next.length > MAX_REDACTIONS) { setError(`Maksimal ${MAX_REDACTIONS} area. Hapus area yang tidak diperlukan.`); return; }
    invalidate(); const snapshots = [...history.slice(0, index + 1), next].slice(-51); setHistory(snapshots); setIndex(snapshots.length - 1);
  }
  function undo(next: number) { if (busy || gesture.current) return; invalidate(); setIndex(next); }
  function point(event: PointerEvent<SVGSVGElement>) {
    const bounds = event.currentTarget.getBoundingClientRect();
    return { x: (event.clientX - bounds.left) / bounds.width * source!.bitmap.width, y: (event.clientY - bounds.top) / bounds.height * source!.bitmap.height };
  }
  function start(event: PointerEvent<SVGSVGElement>) {
    if (busy || !source || !event.isPrimary || event.button !== 0 || gesture.current) return;
    if (rectangles.length >= MAX_REDACTIONS) { setError(`Maksimal ${MAX_REDACTIONS} area sensor.`); return; }
    event.preventDefault(); invalidate(); event.currentTarget.setPointerCapture(event.pointerId);
    const p = point(event); gesture.current = { pointer: event.pointerId, ...p }; setDraft(null);
  }
  function move(event: PointerEvent<SVGSVGElement>) {
    if (!source || gesture.current?.pointer !== event.pointerId) return;
    const p = point(event), g = gesture.current;
    setDraft(pixelRect(g.x, g.y, p.x, p.y, source.bitmap.width, source.bitmap.height));
  }
  function finish(event: PointerEvent<SVGSVGElement>) {
    if (!source || gesture.current?.pointer !== event.pointerId) return;
    const p = point(event), g = gesture.current; gesture.current = null; setDraft(null);
    if (Math.abs(g.x - p.x) < .01 || Math.abs(g.y - p.y) < .01) return;
    const r = pixelRect(g.x, g.y, p.x, p.y, source.bitmap.width, source.bitmap.height);
    if (r) commit([...rectangles, r]);
  }
  function cancelGesture() { gesture.current = null; setDraft(null); }
  function addCoordinates() {
    if (!source || busy) return;
    const values = [coordinates.x, coordinates.y, coordinates.width, coordinates.height];
    const [x, y, width, height] = values.map(Number);
    if (values.some(value => !value.trim()) || ![x, y, width, height].every(Number.isInteger) || x < 0 || y < 0 || width < 1 || height < 1 || x + width > source.bitmap.width || y + height > source.bitmap.height) {
      setError("Koordinat harus berupa piksel bulat, lebar/tinggi minimal 1, dan seluruh area berada di dalam gambar."); return;
    }
    commit([...rectangles, { x, y, width, height }]);
  }
  async function process() {
    if (!source || busy || gesture.current || !rectangles.length) return;
    const current = ++version.current; setPhase("Membuat dan memeriksa piksel PNG…"); invalidate();
    try {
      const blob = await exportRedacted(source.bitmap, rectangles);
      if (current === version.current) setResult({ blob, url: URL.createObjectURL(blob) });
    } catch (reason) { if (current === version.current) setError(reason instanceof Error ? reason.message : "Ekspor gagal; draf tetap tersedia."); }
    finally { if (current === version.current) setPhase(""); }
  }
  function reset() {
    if (busy) return;
    if (source && !saved && !window.confirm("Buang gambar dan draf sensor dari tab ini? File asli tidak dihapus.")) return;
    version.current++; setSource(null); setHistory([[]]); setIndex(0); setResult(null); setDraft(null); gesture.current = null; setError("");
    if (picker.current) picker.current.value = "";
  }
  return <StudioShell activeTool="privacy-redactor" category="Dokumen" title="Sensor Data Pribadi" description="Tutup bagian sensitif pada foto atau screenshot dengan blok hitam pekat. Hasil dibuat lokal di browser sebagai PNG baru.">
    <div className="rd-intro"><ShieldCheck size={19}/><p><strong>Pilih gambar, tandai data, lalu periksa hasil.</strong> Sensor bersifat manual. Tutup seluruh teks, barcode/QR, wajah, atau bagian lain yang tidak ingin dibagikan. Area di luar pilihanmu tetap terlihat.</p></div>
    <div className="rd-toolbar"><label className="secondary-button"><Upload size={16}/>{source ? "Ganti gambar" : "Pilih gambar"}<input ref={picker} type="file" accept=".png,.jpg,.jpeg,.webp" disabled={busy} aria-label="Pilih gambar untuk disensor" onChange={event => { const file = event.target.files?.[0]; if (file) { if (!source || saved || window.confirm("Ganti gambar dan buang draf sensor saat ini?")) void openFile(file); } event.target.value = ""; }}/></label>{source && <><button type="button" className="secondary-button" disabled={busy || index === 0 || !!draft} onClick={() => undo(index - 1)}><Undo2 size={15}/>Urungkan</button><button type="button" className="secondary-button" disabled={busy || index === history.length - 1 || !!draft} onClick={() => undo(index + 1)}><Redo2 size={15}/>Ulangi</button><button type="button" className="secondary-button" disabled={busy} onClick={reset}><Trash2 size={15}/>Hapus gambar</button></>}</div>
    {!source && <div className="rd-empty"><ShieldCheck size={40}/><h2>Bagikan gambar dengan data yang sudah ditutup.</h2><p>PNG, JPG, atau WebP statis, maksimal {MAX_IMAGE_BYTES / 1048576} MB, 20 megapiksel, dan 8.192 piksel per sisi. PDF dan sensor otomatis belum tersedia.</p></div>}
    {error && <p className="error-box" role="alert">{error}</p>}{phase && <p role="status">{phase}</p>}
    {source && <>
      <div className="rd-editor-head"><div><h2>Tandai area sensitif</h2><p>{source.bitmap.width} × {source.bitmap.height} px · {rectangles.length}/{MAX_REDACTIONS} area. Seret dari satu sudut ke sudut lainnya.</p></div><label>Perbesaran<select aria-label="Perbesaran gambar sensor" value={zoom} onChange={event => setZoom(event.target.value)}><option value="fit">Sesuai layar</option><option value="actual">100% piksel asli</option></select></label></div>
      <div className="rd-scroll"><div className="rd-image" style={{ width: zoom === "actual" ? source.bitmap.width : "100%", maxWidth: zoom === "actual" ? "none" : source.bitmap.width }}><canvas ref={canvas} aria-label="Pratinjau sensor"/><svg aria-label="Area penandaan sensor" role="img" viewBox={`0 0 ${source.bitmap.width} ${source.bitmap.height}`} onPointerDown={start} onPointerMove={move} onPointerUp={finish} onPointerCancel={cancelGesture} onLostPointerCapture={cancelGesture}>{draft && <rect {...draft} fill="black" stroke="#14b8a6" strokeWidth={2}/>}</svg></div></div>
      <details className="rd-coordinates"><summary>Tandai dengan koordinat (keyboard)</summary><p>Koordinat dihitung dari sudut kiri atas pada gambar yang sudah mengikuti orientasi foto.</p><fieldset disabled={busy}><div className="rd-fields">{([['x','Kiri (px)'],['y','Atas (px)'],['width','Lebar (px)'],['height','Tinggi (px)']] as const).map(([key, label]) => <label key={key}>{label}<input type="number" min={key === "x" || key === "y" ? 0 : 1} step={1} value={coordinates[key]} onChange={event => setCoordinates(old => ({ ...old, [key]: event.target.value }))}/></label>)}</div><button type="button" className="secondary-button" onClick={addCoordinates}>Tambahkan area sensor</button></fieldset></details>
      {!!rectangles.length && <details className="rd-areas"><summary>Daftar {rectangles.length} area sensor</summary><ol>{rectangles.map((r, i) => <li key={`${i}-${r.x}-${r.y}`}><span>Area {i + 1}: {r.x}, {r.y} · {r.width} × {r.height} px</span><button type="button" disabled={busy} aria-label={`Hapus area ${i + 1}`} onClick={() => commit(rectangles.filter((_, at) => at !== i))}>Hapus</button></li>)}</ol></details>}
      <button type="button" className="primary-button rd-process" disabled={busy || !rectangles.length || !!draft} onClick={() => void process()}>Buat & periksa hasil sensor</button>
      {result && <section className="rd-result" aria-label="Hasil sensor"><h2>Periksa file hasil sebelum dibagikan</h2><p>Seluruh piksel pada {rectangles.length} area telah diperiksa: hitam pekat tanpa transparansi. Gambar baru tidak menyimpan lapisan sumber atau metadata foto asli.</p><a href={result.url} target="_blank" rel="noopener noreferrer">Buka PNG hasil ukuran penuh</a><img src={result.url} alt="Gambar hasil sensor permanen"/><label className="rd-confirm"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)}/>Saya sudah memeriksa hasil dan menutup semua data yang perlu dirahasiakan.</label>{confirmed ? <a className="primary-button" href={result.url} download="gambar-tersensor.png" onClick={() => setSaved(true)}><Download size={16}/>Unduh PNG tersensor</a> : <button type="button" className="primary-button" disabled>Periksa hasil untuk mengunduh PNG</button>}</section>}
    </>}
    <p className="rd-footnote">Gambar dan draf hanya berada di tab ini; tidak diunggah atau disimpan permanen. Undo/redo hanya berlaku pada draf editor, bukan file PNG hasil. PNG diratakan dengan latar putih untuk bagian transparan; file asli tidak ditimpa. Gunakan hasil bernama gambar-tersensor.png, bukan sumber aslinya.</p>
  </StudioShell>;
}
