"use client";

import { ArrowLeft, Clapperboard, Download, Play, ShieldCheck, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ToolNavigation } from "@/components/tool-navigation";
import { API, apiFetch } from "@/local-api";
import { DEFAULT_FRAMING, FRAMING_RATIOS, type FramingSettings, framingGeometry } from "./framing";
import { FramingPreview } from "./framing-preview";
import "./video-studio.css";

const TOOLS = [["trim", "Potong video", "Simpan bagian yang kamu pilih."], ["compress", "Kompres video", "Perkecil ukuran dengan preset kualitas."], ["reframe", "Rasio & crop", "Atur bingkai atau tambahkan latar."]] as const;
type Operation = typeof TOOLS[number][0];
type Preset = "small" | "balanced" | "quality";
type Details = { duration: number; size: number; width: number; height: number; fps: number; has_audio: boolean; rotation: number; normalized_width: number; normalized_height: number };
type Uploaded = { id: string; filename: string; preview_url: string; details: Details };
type Result = Details & { source_name: string; operation: Operation; preset: Preset; start: number; end: number; source_duration: number; input_bytes: number; output_bytes: number; saved_percent: number; framing?: FramingSettings | null; framing_geometry?: ReturnType<typeof framingGeometry> | null; note: string; files: Record<string, { filename: string }> };
type Job = { id: string; kind: string; state: string; progress: number; message: string; error?: string; result?: Result };
class ApiError extends Error { constructor(message: string, public status: number) { super(message); } }
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(API + path, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(typeof data.detail === "string" ? data.detail : "Permintaan video gagal. Coba lagi.", response.status);
  return data;
}
const size = (bytes: number) => `${(bytes / 1048576).toFixed(2)} MB`;
const time = (seconds: number) => {
  const ticks = Math.round(seconds * 100);
  return `${Math.floor(ticks / 360000).toString().padStart(2, "0")}:${Math.floor(ticks % 360000 / 6000).toString().padStart(2, "0")}:${((ticks % 6000) / 100).toFixed(2).padStart(5, "0")}`;
};
function discard(item: Uploaded | null) { if (item) void request("/api/uploads/" + item.id, { method: "DELETE" }).catch(() => {}); }

export default function VideoStudioPage() {
  const [operation, setOperation] = useState<Operation>("trim");
  const [source, setSource] = useState<Uploaded | null>(null);
  const [framing, setFraming] = useState<FramingSettings>(DEFAULT_FRAMING);
  const [preset, setPreset] = useState<Preset>("balanced");
  const [start, setStart] = useState("0");
  const [end, setEnd] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [uploading, setUploading] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const [playerError, setPlayerError] = useState(false);
  const [resultPlayerError, setResultPlayerError] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const staged = useRef<Uploaded | null>(null);
  const version = useRef(0);
  const player = useRef<HTMLVideoElement>(null);
  const outputPlayer = useRef<HTMLVideoElement>(null);
  const active = !!job && ["queued", "running"].includes(job.state);
  const busy = active || uploading || starting;
  const result = job?.state === "completed" && job.result?.files?.result ? job.result : undefined;
  const trimDuration = Number(end) - Number(start);
  const validRange = operation !== "trim" || (!!start.trim() && !!end.trim() && Number.isFinite(trimDuration) && Number(start) >= 0 && trimDuration >= Math.max(.1, 1 / (source?.details.fps ?? 30)) && Number(end) <= (source?.details.duration ?? 0));

  useEffect(() => () => { version.current++; discard(staged.current); }, []);
  useEffect(() => {
    const media = [player.current, outputPlayer.current];
    return () => { media.forEach((video) => { if (video) { video.pause(); video.removeAttribute("src"); video.load(); } }); };
  }, [source?.id, job?.id, job?.state, !!result, operation]);
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("job");
    if (!id) return;
    const current = version.current;
    const controller = new AbortController();
    request<Job>("/api/jobs/" + encodeURIComponent(id), { signal: controller.signal, cache: "no-store" }).then((restored) => {
      if (current !== version.current) return;
      if (restored.kind !== "video-studio") throw new Error("Pekerjaan ini bukan hasil Video Studio.");
      setJob(restored);
      if (restored.result) { setOperation(restored.result.operation); setPreset(restored.result.preset); if (restored.result.framing) setFraming(restored.result.framing); }
    }).catch((reason) => { if (!controller.signal.aborted && current === version.current) setError(reason.message); });
    return () => controller.abort();
  }, []);
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.state)) return;
    let mounted = true;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const snapshot = await request<Job>("/api/jobs/" + job!.id, { cache: "no-store" });
        if (!mounted) return;
        setJob(snapshot); setError("");
        if (snapshot.result) { setOperation(snapshot.result.operation); setPreset(snapshot.result.preset); if (snapshot.result.framing) setFraming(snapshot.result.framing); }
        if (["queued", "running"].includes(snapshot.state)) timer = setTimeout(poll, 800);
      } catch (reason) {
        if (!mounted) return;
        if (reason instanceof ApiError && reason.status === 404) { setJob((previous) => previous ? { ...previous, state: "failed", error: "Pekerjaan tidak tersedia. Pilih ulang video untuk memulai lagi." } : null); return; }
        setError(reason instanceof Error ? reason.message : "Status belum dapat dimuat. Memeriksa kembali…");
        timer = setTimeout(poll, 2500);
      }
    }
    void poll();
    return () => { mounted = false; clearTimeout(timer); };
  }, [job?.id, job?.state]);
  useEffect(() => { player.current?.pause(); setPreviewing(false); }, [start, end, source?.id, operation]);
  useEffect(() => {
    if (!previewing) return;
    const timer = setInterval(() => {
      if (player.current && player.current.currentTime >= Number(end)) { player.current.pause(); setPreviewing(false); }
    }, 20);
    return () => clearInterval(timer);
  }, [previewing, end]);

  function selectTool(next: Operation) {
    if (busy) return;
    version.current++; setOperation(next); setJob(null); setError("");
    window.history.replaceState(null, "", "/video-studio/");
  }
  async function upload(file?: File) {
    if (!file || busy) return;
    if (!file.size || file.size > 500 * 1048576) { setError("Pilih video yang tidak kosong dan maksimal 500 MB."); return; }
    const current = ++version.current;
    player.current?.pause(); setPreviewing(false); setUploading(true); setError("");
    const form = new FormData(); form.append("kind", "video-studio"); form.append("file", file);
    try {
      const uploaded = await request<Uploaded>("/api/uploads", { method: "POST", body: form });
      if (current !== version.current) { discard(uploaded); return; }
      discard(staged.current); staged.current = uploaded;
      setSource(uploaded); setJob(null); setFraming((previous) => ({ ...previous, position_x: 50, position_y: 50 })); setStart("0"); setEnd(String(uploaded.details.duration)); setPlayerError(false);
      window.history.replaceState(null, "", "/video-studio/");
    } catch (reason) { if (current === version.current) setError(reason instanceof Error ? reason.message : "Video tidak dapat dibaca."); }
    finally { if (current === version.current) setUploading(false); }
  }
  useEffect(() => {
    const params = new URLSearchParams(window.location.search), id = params.get("presentation_job");
    if (!id || params.has("job")) return;
    const current = version.current, controller = new AbortController(); setUploading(true);
    async function receive() {
      try {
        if (!/^[a-f0-9]{32}$/.test(id!)) throw new Error("Identitas rekaman tidak valid.");
        const job = await request<Job>("/api/jobs/" + id, { signal: controller.signal });
        if (job.kind !== "presentation" || job.state !== "completed" || !job.result?.files?.result) throw new Error("MP4 presentasi belum tersedia. Unduh atau buat ulang MP4 di Studio Presentasi.");
        if (job.result.output_bytes > 500 * 1048576) throw new Error("MP4 melebihi 500 MB. Gunakan rekaman lebih pendek.");
        const response = await apiFetch(API + "/api/jobs/" + id + "/files/result", { signal: controller.signal });
        if (!response.ok) throw new Error("MP4 sudah tidak tersedia. Pilih salinan yang sudah diunduh.");
        const blob = await response.blob();
        if (controller.signal.aborted || current !== version.current) return;
        setUploading(false); await upload(new File([blob], "rekaman-presentasi.mp4", { type: "video/mp4" }));
      } catch (reason) { if (!controller.signal.aborted && current === version.current) { setUploading(false); setError(reason instanceof Error ? reason.message : "Rekaman belum dapat dibuka."); } }
    }
    void receive(); return () => controller.abort();
  }, []);
  async function run() {
    if (!source || busy || !validRange) return;
    player.current?.pause(); setPreviewing(false); setStarting(true); setError(""); setResultPlayerError(false);
    const form = new FormData(); form.append("payload", JSON.stringify({ kind: "video-studio", upload_id: source.id, operation, preset,
      start: operation === "trim" ? Number(start) : 0, end: operation === "trim" ? Number(end) : source.details.duration, ...(operation === "reframe" ? framing : {}) }));
    try {
      const accepted = await request<Job>("/api/jobs", { method: "POST", body: form });
      staged.current = null; setSource(null); setJob(accepted);
      window.history.replaceState(null, "", "/video-studio/?" + new URLSearchParams({ job: accepted.id }));
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Pekerjaan belum dapat dimulai."); }
    finally { setStarting(false); }
  }
  async function cancel() {
    try { await request("/api/jobs/" + job!.id + "/cancel", { method: "POST" }); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Pembatalan belum berhasil. Coba lagi."); }
  }
  async function preview() {
    const video = player.current;
    if (!video || !validRange) return;
    const current = version.current;
    video.currentTime = Number(start); setPreviewing(true);
    try { await video.play(); }
    catch { if (current === version.current) { setPreviewing(false); setError("Pratinjau belum bisa diputar. Coba tombol putar pada video atau isi waktu secara manual."); } }
  }
  const position = () => Math.min(source?.details.duration ?? 0, Number((player.current?.currentTime ?? 0).toFixed(3)));

  const sourceVideo = source ? <video key={source.id} ref={player} controls={operation !== "reframe"} playsInline preload="metadata" src={API + source.preview_url} onError={() => setPlayerError(true)} onPause={() => setPreviewing(false)} onEnded={() => setPreviewing(false)} aria-label="Pemutar sumber" /> : null;

  return <div className="vs-shell">
    <header className="vs-top"><a href="/"><ArrowLeft size={15} />Kembali ke MyTools</a><span><ShieldCheck size={15} />Pemrosesan lokal di PC ini</span></header>
    <div className="mobile-nav"><ToolNavigation activeTool="video-studio" /></div>
    <div className="vs-layout"><aside className="sidebar"><ToolNavigation activeTool="video-studio" /><div className="sidebar-tip"><strong>File asli tetap utuh</strong>Hasil dibuat sebagai MP4 baru. Riwayat dan hasil lokal tersedia selama tujuh hari.</div></aside>
      <main className="vs-main"><header className="vs-heading"><h1>Video Studio</h1><p>Potong, perkecil ukuran, atau atur bingkai video, lalu simpan hasilnya sebagai MP4.</p></header>
        <div className="vs-tools" role="group" aria-label="Alat video">{TOOLS.map(([id, title, description]) => <button key={id} type="button" disabled={busy} aria-pressed={operation === id} onClick={() => selectTool(id)}><b>{title}</b><span>{description}</span></button>)}</div>
        <section className="vs-workspace" aria-label={TOOLS.find((tool) => tool[0] === operation)![1]}>
          <div className="vs-source"><h2>Pratinjau sumber</h2><label className="vs-upload"><Upload size={25} /><b>{uploading ? "Mengunggah dan memeriksa video…" : source ? "Ganti video" : "Pilih video"}</b><span>MP4, MOV, MKV, AVI, WebM<br />Maksimal 500 MB / 30 menit · SDR hingga 4K / 60 fps</span><input aria-label="File Video Studio" type="file" disabled={busy} accept=".mp4,.mov,.mkv,.avi,.webm" onChange={(event) => { void upload(event.target.files?.[0]); event.target.value = ""; }} /></label>
            {source ? <div className="vs-source-info"><b>{source.filename}</b><p>{time(source.details.duration)} · {size(source.details.size)} · {source.details.width}×{source.details.height} · {source.details.fps.toFixed(2)} fps · {source.details.has_audio ? "Dengan audio" : "Tanpa audio"}</p>{operation === "reframe" ? <FramingPreview source={source.details} settings={framing} onChange={setFraming} videoRef={player} disabled={busy || playerError} onError={setError}>{sourceVideo}</FramingPreview> : sourceVideo}<small>{playerError ? "Browser tidak mendukung pratinjau sumber ini. Isi rentang secara manual; hasil MP4 dapat diputar setelah selesai." : "Putar dan geser posisi untuk menentukan bagian yang ingin disimpan."}</small></div> : <div className="vs-source-empty"><Clapperboard size={40} /><p>{active ? "Video sedang diproses. Hasil tetap dapat dibuka melalui Pekerjaan terbaru saat berpindah halaman." : "Pilih video dari perangkatmu. Pemrosesan berlangsung di PC ini."}</p></div>}
          </div>
          <fieldset className="vs-settings" disabled={busy}><legend>Pengaturan hasil</legend>
            {operation === "trim" ? <><div className="vs-range"><label>Awal (detik)<input type="number" step="any" min="0" max={source?.details.duration} value={start} onChange={(event) => setStart(event.target.value)} /></label><button className="secondary-button" type="button" disabled={!source || playerError} onClick={() => setStart(String(position()))}>Awal dari pemutar</button><label>Akhir (detik)<input type="number" step="any" min="0" max={source?.details.duration} value={end} onChange={(event) => setEnd(event.target.value)} /></label><button className="secondary-button" type="button" disabled={!source || playerError} onClick={() => setEnd(String(position()))}>Akhir dari pemutar</button><small>Contoh: 90,5 detik = 1 menit 30,5 detik. Minimal 0,1 detik atau satu frame.</small><p className={!source ? "vs-note" : validRange ? "vs-selection" : "vs-invalid"}>{!source ? "Pilih video untuk menentukan rentang potongan." : validRange ? `Durasi pilihan: ${time(trimDuration)}` : "Isi rentang yang valid di dalam durasi video."}</p></div><button type="button" className="secondary-button vs-preview" disabled={!source || !validRange || playerError} onClick={() => previewing ? player.current?.pause() : void preview()}><Play size={14} />{previewing ? "Hentikan pratinjau" : "Putar potongan"}</button><p className="vs-note">Hasil dienkode ulang dengan kualitas tinggi. Resolusi sumber dipertahankan; dimensi ganjil disesuaikan menjadi genap. Awal/akhir mengikuti presisi frame video.</p></> : operation === "compress" ? <><label>Preset kompresi<select aria-label="Preset kompresi" value={preset} onChange={(event) => setPreset(event.target.value as Preset)}><option value="small">Lebih kecil — hingga 720p</option><option value="balanced">Seimbang — hingga 1080p</option><option value="quality">Kualitas lebih tinggi — hingga 1080p</option></select></label><p className="vs-note">Rasio gambar dipertahankan, tanpa memperbesar video kecil. Video vertikal memakai batas sisi yang sama dalam posisi tegak. Ukuran akhir bergantung isi dan kompresi sumber; hasil dapat lebih besar jika sumber sudah sangat terkompresi.</p></> : <div className="vs-framing-settings">
              <label>Rasio video<select aria-label="Rasio video" value={framing.ratio} onChange={(event) => setFraming({ ...framing, ratio: event.target.value as FramingSettings["ratio"], position_x: 50, position_y: 50 })}>{Object.entries(FRAMING_RATIOS).map(([ratio, [width, height]]) => <option key={ratio} value={ratio}>{ratio} · {width}×{height}</option>)}</select></label>
              <label>Cara menyesuaikan<select aria-label="Cara menyesuaikan" value={framing.fit} onChange={(event) => setFraming({ ...framing, fit: event.target.value as FramingSettings["fit"] })}><option value="crop">Crop — penuhi bingkai, potong tepi</option><option value="pad">Tambahkan latar — seluruh gambar terlihat</option></select></label>
              {framing.fit === "crop" ? <><label>Posisi horizontal <output>{Math.round(framing.position_x)}%</output><input aria-label="Posisi horizontal" type="range" min="0" max="100" step="1" value={framing.position_x} disabled={!source || source.details.normalized_width === framingGeometry(source.details, framing).crop_width} onChange={(event) => { player.current?.pause(); setFraming({ ...framing, position_x: Number(event.target.value) }); }} /><small>Kiri 0% · tengah 50% · kanan 100%. Aktif bila ada bagian gambar yang bisa digeser.</small></label><label>Posisi vertikal <output>{Math.round(framing.position_y)}%</output><input aria-label="Posisi vertikal" type="range" min="0" max="100" step="1" value={framing.position_y} disabled={!source || source.details.normalized_height === framingGeometry(source.details, framing).crop_height} onChange={(event) => { player.current?.pause(); setFraming({ ...framing, position_y: Number(event.target.value) }); }} /><small>Atas 0% · tengah 50% · bawah 100%.</small></label><button type="button" className="secondary-button" disabled={!source} onClick={() => setFraming({ ...framing, position_x: 50, position_y: 50 })}>Pusatkan crop</button></> : <label>Warna latar<input aria-label="Warna latar" type="color" value={framing.background} onChange={(event) => setFraming({ ...framing, background: event.target.value })} /><small>{framing.background.toUpperCase()}</small></label>}
              <p className="vs-note">Ekspor {FRAMING_RATIOS[framing.ratio][0]}×{FRAMING_RATIOS[framing.ratio][1]} piksel. Video kecil akan diperbesar; kualitas sumber tidak meningkat. Crop tetap pada posisi pilihanmu sepanjang video, tanpa pelacakan objek otomatis.</p>
            </div>}
            <p className="vs-note">MP4 H.264/AAC · audio maksimal stereo 48 kHz. Hanya trek video/audio pertama, tanpa transparansi, subtitle, atau metadata sumber. Hasil maksimal 1 GB; sediakan 1,25 GB disk kosong.</p>
            <button className="primary-button" type="button" disabled={!source || !validRange} onClick={() => void run()}>{starting ? "Memulai…" : operation === "trim" ? "Simpan potongan video" : operation === "compress" ? "Kompres video" : "Ekspor rasio video"}</button>
          </fieldset>
        </section>
        {error && <p role="alert" className="vs-error">{error}</p>}
        {job?.state === "completed" && !result && <p role="alert" className="vs-error">Hasil video sudah tidak tersedia di disk. Pilih ulang sumber untuk memproses kembali.</p>}
        {job && <section className="vs-status" aria-live="polite"><div><b>{job.state === "completed" ? "Video selesai" : job.state === "cancelled" ? "Dibatalkan" : job.state === "failed" ? "Pemrosesan gagal" : job.state === "queued" ? "Menunggu giliran" : "Memproses video"}</b><span>{Math.round(job.progress * 100)}%</span></div><progress max="1" value={job.progress} aria-label="Progres video" /><p>{job.error || job.message}</p>{active && <button className="secondary-button" type="button" onClick={() => void cancel()}>Batalkan pemrosesan</button>}{["cancelled", "failed"].includes(job.state) && <small>Pilih ulang video untuk memulai lagi. File asli tidak berubah.</small>}</section>}
        {job?.state === "completed" && result && <section className="vs-result" aria-label="Hasil video"><div className="vs-result-title"><Clapperboard size={24} /><div><h2>Pratinjau hasil</h2><p>{result.files.result.filename}</p></div></div><video key={job.id} ref={outputPlayer} controls playsInline preload="metadata" src={API + "/api/jobs/" + job.id + "/files/result"} aria-label="Pemutar hasil" onError={() => setResultPlayerError(true)} />{resultPlayerError && <p className="vs-error">Pratinjau tidak dapat diputar. Unduh hasil untuk membukanya di perangkat; jika hasil sudah tidak tersedia, proses ulang sumbernya.</p>}<dl><div><dt>Durasi hasil</dt><dd>{time(result.duration)}</dd></div><div><dt>Resolusi</dt><dd>{result.width}×{result.height}</dd></div><div><dt>Ukuran sumber</dt><dd>{size(result.input_bytes)}</dd></div><div><dt>Ukuran hasil</dt><dd>{size(result.output_bytes)}</dd></div></dl>{result.operation === "compress" && <p className={result.saved_percent >= 0 ? "vs-saving" : "vs-warning"}>{result.saved_percent >= 0 ? `Ukuran berkurang ${result.saved_percent.toFixed(1)}%.` : `Hasil lebih besar ${Math.abs(result.saved_percent).toFixed(1)}%. Sumber sudah terkompresi; gunakan file asli atau coba preset Lebih kecil.`}</p>}{result.operation === "reframe" && result.framing && <p className="vs-note">Rasio {result.framing.ratio} · {result.framing.fit === "crop" ? `Crop pada posisi ${Math.round(result.framing.position_x)}% horizontal / ${Math.round(result.framing.position_y)}% vertikal` : `Latar ${result.framing.background.toUpperCase()}, seluruh gambar terlihat`}.</p>}{result.operation === "trim" && <p className="vs-note">Rentang sumber: {time(result.start)} sampai {time(result.end)}.</p>}<a className="primary-button" href={API + "/api/jobs/" + job.id + "/files/result?download=true"}><Download size={16} />Unduh MP4</a><p className="vs-note">Sumber: {result.source_name}. {result.note}</p></section>}
      </main>
    </div>
  </div>;
}
