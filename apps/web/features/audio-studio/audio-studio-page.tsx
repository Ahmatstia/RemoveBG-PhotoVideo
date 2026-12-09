"use client";

import { ArrowLeft, AudioLines, Download, ShieldCheck, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ToolNavigation } from "@/components/tool-navigation";
import { API, apiFetch } from "@/local-api";
import "./audio-studio.css";

const TOOLS = [
  ["extract", "Video ke audio", "Simpan suara dari video sebagai file audio."],
  ["trim", "Potong audio", "Tentukan bagian yang ingin kamu simpan."],
  ["convert", "Konversi audio", "Ubah format agar sesuai dengan kebutuhanmu."],
] as const;
type Operation = typeof TOOLS[number][0];
type Format = "mp3" | "wav" | "m4a" | "flac";
type Uploaded = { id: string; filename: string; preview_url: string; details: { duration: number; size: number; channels: number; sample_rate: number; has_video: boolean } };
type Result = { source_name: string; operation: Operation; format: Format; start: number; end: number; duration: number; source_duration: number; output_bytes: number; channels: number; sample_rate: number; bitrate: number | null; note: string; files: Record<string, { filename: string }> };
type Job = { id: string; kind: string; state: string; progress: number; message: string; error?: string; result?: Result };
class ApiError extends Error { constructor(message: string, public status: number) { super(message); } }
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(API + path, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(typeof data.detail === "string" ? data.detail : "Permintaan audio gagal. Coba lagi.", response.status);
  return data;
}
const size = (bytes: number) => `${(bytes / 1048576).toFixed(2)} MB`;
const time = (seconds: number) => {
  const ticks = Math.round(seconds * 100);
  return `${Math.floor(ticks / 360000).toString().padStart(2, "0")}:${Math.floor(ticks % 360000 / 6000).toString().padStart(2, "0")}:${((ticks % 6000) / 100).toFixed(2).padStart(5, "0")}`;
};
function discard(item: Uploaded | null) { if (item) void request("/api/uploads/" + item.id, { method: "DELETE" }).catch(() => {}); }

export default function AudioStudioPage() {
  const [operation, setOperation] = useState<Operation>("extract");
  const [source, setSource] = useState<Uploaded | null>(null);
  const [format, setFormat] = useState<Format>("mp3");
  const [bitrate, setBitrate] = useState(192);
  const [start, setStart] = useState("0");
  const [end, setEnd] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [uploading, setUploading] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const [playerError, setPlayerError] = useState(false);
  const [resultPlayerError, setResultPlayerError] = useState(false);
  const staged = useRef<Uploaded | null>(null);
  const version = useRef(0);
  const player = useRef<HTMLAudioElement>(null);
  const active = !!job && ["queued", "running"].includes(job.state);
  const busy = active || uploading || starting;
  const tool = TOOLS.find((item) => item[0] === operation)!;
  const result = job?.state === "completed" && job.result?.files?.result ? job.result : undefined;
  const trimDuration = Number(end) - Number(start);
  const validRange = operation !== "trim" || (!!start.trim() && !!end.trim() && Number.isFinite(trimDuration) && Number(start) >= 0 && trimDuration >= .1 && Number(end) <= (source?.details.duration ?? 0));

  useEffect(() => () => { version.current++; discard(staged.current); }, []);
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("job");
    if (!id) return;
    const current = version.current;
    const controller = new AbortController();
    request<Job>("/api/jobs/" + encodeURIComponent(id), { signal: controller.signal, cache: "no-store" }).then((restored) => {
      if (current !== version.current) return;
      if (restored.kind !== "audio") throw new Error("Pekerjaan ini bukan hasil Audio Studio.");
      setJob(restored);
      if (restored.result) { setOperation(restored.result.operation); setFormat(restored.result.format); }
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
        if (snapshot.result) { setOperation(snapshot.result.operation); setFormat(snapshot.result.format); }
        if (["queued", "running"].includes(snapshot.state)) timer = setTimeout(poll, 800);
      } catch (reason) {
        if (!mounted) return;
        if (reason instanceof ApiError && reason.status === 404) { setJob((previous) => previous ? { ...previous, state: "failed", error: "Pekerjaan tidak tersedia. Pilih ulang file untuk memulai lagi." } : null); return; }
        setError(reason instanceof Error ? reason.message : "Status belum dapat dimuat. Memeriksa kembali…");
        timer = setTimeout(poll, 2500);
      }
    }
    void poll();
    return () => { mounted = false; clearTimeout(timer); };
  }, [job?.id, job?.state]);

  function selectTool(next: Operation) {
    if (busy) return;
    version.current++;
    setOperation(next); setJob(null); setError("");
    window.history.replaceState(null, "", "/audio-studio/");
  }
  async function upload(file?: File) {
    if (!file || busy) return;
    if (!file.size || file.size > 500 * 1048576) { setError("Pilih file yang tidak kosong dan maksimal 500 MB."); return; }
    const current = ++version.current;
    setUploading(true); setError("");
    const form = new FormData(); form.append("kind", "audio"); form.append("file", file);
    try {
      const uploaded = await request<Uploaded>("/api/uploads", { method: "POST", body: form });
      if (current !== version.current) { discard(uploaded); return; }
      discard(staged.current); staged.current = uploaded;
      setSource(uploaded); setJob(null); setStart("0"); setEnd(String(uploaded.details.duration)); setPlayerError(false);
      window.history.replaceState(null, "", "/audio-studio/");
    } catch (reason) { if (current === version.current) setError(reason instanceof Error ? reason.message : "File tidak dapat dibaca."); }
    finally { if (current === version.current) setUploading(false); }
  }
  async function run() {
    if (!source || busy || !validRange) return;
    player.current?.pause(); setStarting(true); setError(""); setResultPlayerError(false);
    const form = new FormData(); form.append("payload", JSON.stringify({ kind: "audio", upload_id: source.id, operation, format, bitrate,
      start: operation === "trim" ? Number(start) : 0, end: operation === "trim" ? Number(end) : source.details.duration }));
    try {
      const accepted = await request<Job>("/api/jobs", { method: "POST", body: form });
      staged.current = null; setSource(null); setJob(accepted);
      window.history.replaceState(null, "", "/audio-studio/?" + new URLSearchParams({ job: accepted.id }));
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Pekerjaan belum dapat dimulai."); }
    finally { setStarting(false); }
  }
  async function cancel() {
    try { await request("/api/jobs/" + job!.id + "/cancel", { method: "POST" }); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Pembatalan belum berhasil. Coba lagi."); }
  }
  const position = () => Math.min(source?.details.duration ?? 0, Number((player.current?.currentTime ?? 0).toFixed(3)));

  return <div className="as-shell">
    <header className="as-top"><a href="/"><ArrowLeft size={15} />Kembali ke MyTools</a><span><ShieldCheck size={15} />Pemrosesan lokal di PC ini</span></header>
    <div className="mobile-nav"><ToolNavigation activeTool="audio-studio" /></div>
    <div className="as-layout"><aside className="sidebar"><ToolNavigation activeTool="audio-studio" /><div className="sidebar-tip"><strong>File asli tetap utuh</strong>Hasil dibuat sebagai file baru. Riwayat dan hasil lokal tersedia selama tujuh hari.</div></aside>
      <main className="as-main">
        <header className="as-heading"><h1>Audio Studio</h1><p>Ambil suaranya, pilih bagian yang penting, lalu simpan dalam format yang kamu butuhkan.</p></header>
        <div className="as-tools" role="group" aria-label="Alat audio">{TOOLS.map(([id, title, description]) => <button key={id} type="button" disabled={busy} aria-pressed={operation === id} onClick={() => selectTool(id)}><b>{title}</b><span>{description}</span></button>)}</div>
        <section className="as-workspace" aria-label={tool[1]}>
          <div className="as-source"><h2>Dengarkan sumber</h2><label className="as-upload"><Upload size={25} /><b>{uploading ? "Mengunggah dan memeriksa file…" : source ? "Ganti file" : "Pilih audio atau video"}</b><span>MP3, WAV, M4A, AAC, FLAC, OGG, OPUS, WMA<br />MP4, MOV, MKV, AVI, WebM · maksimal 500 MB / 2 jam</span><input aria-label="File audio atau video" type="file" disabled={busy} accept=".mp3,.wav,.m4a,.aac,.flac,.ogg,.opus,.wma,.mp4,.mov,.mkv,.avi,.webm" onChange={(event) => { void upload(event.target.files?.[0]); event.target.value = ""; }} /></label>
            {source ? <div className="as-source-info"><b>{source.filename}</b><p>{time(source.details.duration)} · {size(source.details.size)} · {source.details.sample_rate / 1000} kHz · {source.details.channels} kanal</p><audio key={source.id} ref={player} controls preload="metadata" src={API + source.preview_url} onError={() => setPlayerError(true)} aria-label="Pemutar sumber" /><small>{playerError ? "Format sumber ini tidak dapat diputar oleh browser. Konversi tetap dapat dicoba; dengarkan hasil setelah selesai." : "Putar dan geser posisi untuk menentukan bagian yang ingin disimpan."}</small></div> : <div className="as-source-empty"><AudioLines size={40} /><p>{active ? "Sumber sedang diproses. Kamu dapat meninggalkan halaman ini dan membuka hasil melalui Pekerjaan terbaru." : "Pilih file dari perangkatmu. Tidak perlu mengirimkannya ke layanan luar."}</p></div>}
          </div>
          <fieldset className="as-settings" disabled={busy}><legend>Pengaturan hasil</legend>
            {operation === "extract" && source && !source.details.has_video && <p className="as-error">Sumber ini hanya berisi audio. Pilih video atau gunakan Konversi audio.</p>}
            {operation === "trim" && <div className="as-range"><label>Awal (detik)<input type="number" step="any" min="0" max={source?.details.duration} value={start} onChange={(event) => setStart(event.target.value)} /></label><button className="secondary-button" type="button" disabled={!source || playerError} onClick={() => setStart(String(position()))}>Awal dari pemutar</button><label>Akhir (detik)<input type="number" step="any" min="0" max={source?.details.duration} value={end} onChange={(event) => setEnd(event.target.value)} /></label><button className="secondary-button" type="button" disabled={!source || playerError} onClick={() => setEnd(String(position()))}>Akhir dari pemutar</button><small>Contoh: 90,5 detik = 1 menit 30,5 detik. Minimal potongan 0,1 detik.</small><p className={validRange ? "as-selection" : "as-invalid"}>{validRange ? `Durasi pilihan: ${time(trimDuration)}` : "Isi rentang yang valid di dalam durasi sumber."}</p></div>}
            <label>Format audio<select aria-label="Format audio" value={format} onChange={(event) => { const next = event.target.value as Format; setFormat(next); if (next === "m4a" && bitrate === 320) setBitrate(256); }}><option value="mp3">MP3 — ukuran ringkas, mudah dibagikan</option><option value="m4a">M4A (AAC) — ukuran ringkas</option><option value="wav">WAV (PCM 16-bit) — untuk penyuntingan</option><option value="flac">FLAC — kompresi tanpa kehilangan data</option></select></label>
            {(format === "mp3" || format === "m4a") && <label>Bitrate<select aria-label="Bitrate" value={bitrate} onChange={(event) => setBitrate(Number(event.target.value))}><option value="128">128 kbps — lebih kecil</option><option value="192">192 kbps — seimbang</option><option value="256">256 kbps</option>{format === "mp3" && <option value="320">320 kbps — lebih besar</option>}</select></label>}
            <p className="as-note">Hasil 48 kHz, maksimal stereo. WAV memakai PCM 16-bit; FLAC memakai kompresi tanpa kehilangan data pada hasil konversi. Format atau bitrate lebih tinggi tidak memperbaiki kualitas sumber. Maksimal hasil 1 GB.</p>
            <button className="primary-button" type="button" disabled={!source || !validRange || (operation === "extract" && !source.details.has_video)} onClick={() => void run()}>{starting ? "Memulai…" : operation === "trim" ? "Simpan potongan audio" : operation === "convert" ? "Konversi audio" : "Ambil audio dari video"}</button>
          </fieldset>
        </section>
        {error && <p role="alert" className="as-error">{error}</p>}
        {job?.state === "completed" && !result && <p role="alert" className="as-error">Hasil audio sudah tidak tersedia di disk. Pilih ulang file untuk memproses kembali.</p>}
        {job && <section className="as-status" aria-live="polite"><div><b>{job.state === "completed" ? "Audio selesai" : job.state === "cancelled" ? "Dibatalkan" : job.state === "failed" ? "Pemrosesan gagal" : job.state === "queued" ? "Menunggu giliran" : "Memproses audio"}</b><span>{Math.round(job.progress * 100)}%</span></div><progress max="1" value={job.progress} aria-label="Progres audio" /><p>{job.error || job.message}</p>{active && <button className="secondary-button" type="button" onClick={() => void cancel()}>Batalkan pemrosesan</button>}{["cancelled", "failed"].includes(job.state) && <small>Pilih ulang file untuk memulai lagi. File asli tidak berubah.</small>}</section>}
        {job?.state === "completed" && result && <section className="as-result" aria-label="Hasil audio"><div className="as-result-title"><AudioLines size={24} /><div><h2>Dengarkan hasilnya</h2><p>{result.files.result.filename}</p></div></div><audio key={job.id} controls preload="metadata" src={API + "/api/jobs/" + job.id + "/files/result"} aria-label="Pemutar hasil" onError={() => setResultPlayerError(true)} />{resultPlayerError && <p className="as-error">Pratinjau tidak dapat diputar. Unduh hasil untuk membukanya di pemutar perangkatmu; bila file tidak tersedia lagi, proses ulang sumbernya.</p>}<dl><div><dt>Durasi hasil</dt><dd>{time(result.duration)}</dd></div><div><dt>Format</dt><dd>{result.format.toUpperCase()}{result.bitrate ? ` · ${result.bitrate} kbps` : ""}</dd></div><div><dt>Ukuran</dt><dd>{size(result.output_bytes)}</dd></div><div><dt>Audio</dt><dd>{result.sample_rate / 1000} kHz · {result.channels} kanal</dd></div></dl>{result.operation === "trim" && <p className="as-note">Rentang sumber: {time(result.start)} sampai {time(result.end)}.</p>}<a className="primary-button" href={API + "/api/jobs/" + job.id + "/files/result?download=true"}><Download size={16} />Unduh {result.format.toUpperCase()}</a><p className="as-note">Sumber: {result.source_name}. {result.note}</p></section>}
      </main>
    </div>
  </div>;
}
