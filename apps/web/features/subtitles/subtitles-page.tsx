"use client";

import { Captions, Download, Play, Plus, Save, Trash2, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { StudioShell } from "@/components/studio-shell";
import { useClientReady, useDraftWarning } from "@/components/use-draft-warning";
import { API, apiFetch } from "@/local-api";
import { activeCue, DEFAULT_SUBTITLE_STYLE, documentError, timeLabel, type SubtitleDocument, type Cue } from "./subtitle-model";
import "./subtitles.css";

type Source = { id: string; filename: string; preview_url: string; details: { duration: number; width: number; height: number; has_audio: boolean } };
type Result = { operation: "transcribe" | "export"; duration: number; width: number; height: number; normalized_width: number; normalized_height: number; source_name: string; source_job_id?: string; output_bytes?: number; document: SubtitleDocument; files: Record<string, { url: string; filename: string }> };
type Job = { id: string; kind: string; source_job_id?: string; state: string; progress: number; message: string; error?: string; result?: Result };
type Configuration = { font_available: boolean; burn_available: boolean; message: string };
const active = (job: Job | null) => !!job && ["queued", "running"].includes(job.state);
class ApiError extends Error { constructor(message: string, public status: number) { super(message); } }
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(API + path, { cache: "no-store", ...init });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(typeof data.detail === "string" ? data.detail : "Permintaan subtitle gagal. Coba lagi.", response.status);
  return data;
}
function discard(source: Source | null) { if (source) void request("/api/uploads/" + source.id, { method: "DELETE" }).catch(() => {}); }

export default function SubtitlesPage() {
  const ready = useClientReady();
  const [source, setSource] = useState<Source | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [exportJob, setExportJob] = useState<Job | null>(null);
  const [document, setDocument] = useState<SubtitleDocument>({ segments: [], style: DEFAULT_SUBTITLE_STYLE });
  const [saved, setSaved] = useState("");
  const [language, setLanguage] = useState("Auto");
  const [languages, setLanguages] = useState<string[]>(["Auto"]);
  const [configuration, setConfiguration] = useState<Configuration | null>(null);
  const [fontReady, setFontReady] = useState(false);
  const [phase, setPhase] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [time, setTime] = useState(0);
  const [previewError, setPreviewError] = useState(false);
  const [videoHeight, setVideoHeight] = useState(0);
  const [selected, setSelected] = useState(0);
  const player = useRef<HTMLVideoElement>(null);
  const preview = useRef<HTMLDivElement>(null);
  const staged = useRef<Source | null>(null);
  const version = useRef(0);
  const previewEnd = useRef<number | null>(null);
  const latestDocument = useRef(document);
  latestDocument.current = document;
  const busy = !ready || !!phase || active(job) || active(exportJob);
  const result = job?.state === "completed" && job.result?.operation === "transcribe" ? job.result : undefined;
  const exported = exportJob?.state === "completed" && exportJob.result?.files?.result ? exportJob.result : undefined;
  const serialized = JSON.stringify(document);
  const dirty = !!result && serialized !== saved;
  const duration = result?.duration ?? source?.details.duration ?? exported?.duration ?? 0;
  const validation = result ? documentError(document, duration) : "";
  const currentCue = activeCue(document.segments, time);
  const outdated = !!exported && JSON.stringify(exported.document) !== serialized;
  const sourceUrl = result?.files.source?.url ?? source?.preview_url;
  const sourceWidth = result?.normalized_width ?? source?.details.width ?? 16;
  const sourceHeight = result?.normalized_height ?? source?.details.height ?? 9;
  useDraftWarning(dirty || !!source || !!phase || active(job) || active(exportJob));

  useEffect(() => () => { version.current++; discard(staged.current); }, []);
  useEffect(() => {
    const controller = new AbortController();
    void request<{ languages: string[] }>("/api/languages", { signal: controller.signal }).then(data => setLanguages(data.languages)).catch(() => {});
    void request<Configuration>("/api/subtitles/config", { signal: controller.signal }).then(async config => {
      if (controller.signal.aborted) return;
      setConfiguration(config);
      if (config.font_available) {
        const font = await new FontFace("MyToolsSubtitle", `url(${API}/api/subtitles/font)`).load();
        if (!controller.signal.aborted) { window.document.fonts.add(font); setFontReady(true); }
      }
    }).catch(reason => { if (!controller.signal.aborted) setNotice("Pratinjau/ekspor belum siap: " + reason.message + ". Pastikan backend MyTools sudah diperbarui dan berjalan."); });
    return () => controller.abort();
  }, []);

  async function loadEditor(snapshot: Job, signal?: AbortSignal) {
    if (snapshot.kind !== "subtitle") throw new Error("Pekerjaan ini bukan hasil Subtitle Otomatis.");
    if (snapshot.state === "completed" && snapshot.result?.operation === "transcribe") {
      const draft = await request<SubtitleDocument>(`/api/jobs/${snapshot.id}/subtitle-document`, { signal });
      if (signal?.aborted) return;
      setDocument(draft); setSaved(JSON.stringify(draft)); setSelected(0); setPreviewError(false); setTime(0);
    }
    if (!signal?.aborted) setJob(snapshot);
  }
  useEffect(() => {
    const params = new URLSearchParams(window.location.search), id = params.get("job");
    if (!id) return;
    const controller = new AbortController(); setPhase("Memuat pekerjaan subtitle…");
    void (async () => {
      try {
        const restored = await request<Job>("/api/jobs/" + encodeURIComponent(id), { signal: controller.signal });
        if (controller.signal.aborted) return;
        if (restored.kind !== "subtitle") throw new Error("Pekerjaan ini bukan hasil Subtitle Otomatis.");
        if (restored.source_job_id || restored.result?.operation === "export") {
          setExportJob(restored);
          const parentId = restored.source_job_id ?? restored.result?.source_job_id;
          const parent = await request<Job>("/api/jobs/" + encodeURIComponent(parentId ?? ""), { signal: controller.signal });
          if (!controller.signal.aborted) await loadEditor(parent, controller.signal);
        } else {
          await loadEditor(restored, controller.signal);
          const exportId = params.get("export_job");
          if (exportId) {
            const recent = await request<Job>("/api/jobs/" + encodeURIComponent(exportId), { signal: controller.signal });
            if (recent.kind !== "subtitle" || (recent.source_job_id ?? recent.result?.source_job_id) !== restored.id) throw new Error("Ekspor ini berasal dari video lain.");
            if (!controller.signal.aborted) setExportJob(recent);
          }
        }
      } catch (reason) { if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Pekerjaan tidak dapat dibuka."); }
      finally { if (!controller.signal.aborted) setPhase(""); }
    })();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const tracking = [job, exportJob].filter(active) as Job[];
    if (!tracking.length) return;
    const controller = new AbortController(); let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        for (const item of tracking) {
          const next = await request<Job>("/api/jobs/" + item.id, { signal: controller.signal });
          if (controller.signal.aborted) return;
          if (item.id === exportJob?.id) setExportJob(next);
          else {
            if (next.state === "completed") await loadEditor(next, controller.signal);
            else setJob(next);
          }
        }
        if (!controller.signal.aborted) setError("");
      } catch (reason) {
        if (!controller.signal.aborted) {
          if (reason instanceof ApiError && reason.status === 404) {
            const failed = (previous: Job | null) => previous && active(previous) ? { ...previous, state: "failed", error: "Pekerjaan tidak tersedia lagi. Pilih ulang video atau buka riwayat yang masih tersedia." } : previous;
            setJob(failed); setExportJob(failed); return;
          }
          setError("Status belum dapat dimuat. Memeriksa kembali… " + (reason instanceof Error ? reason.message : ""));
        }
      }
      if (!controller.signal.aborted) timer = setTimeout(poll, 1200);
    }
    void poll(); return () => { controller.abort(); clearTimeout(timer); };
  }, [job?.id, job?.state, exportJob?.id, exportJob?.state]);

  useEffect(() => {
    const node = preview.current;
    if (!node) return;
    const observer = new ResizeObserver(() => setVideoHeight(node.clientHeight));
    observer.observe(node); return () => observer.disconnect();
  }, [sourceUrl]);
  useEffect(() => {
    const video = player.current;
    if (!video) return;
    let frame = 0;
    const stop = () => { cancelAnimationFrame(frame); previewEnd.current = null; setTime(video.currentTime); };
    const tick = () => {
      const current = video.currentTime, cues = latestDocument.current.segments;
      setTime(previous => activeCue(cues, previous) === activeCue(cues, current) ? previous : current);
      if (previewEnd.current !== null && video.currentTime >= previewEnd.current) { video.pause(); return; }
      if (!video.paused && !video.ended) frame = requestAnimationFrame(tick);
    };
    video.addEventListener("play", tick); video.addEventListener("pause", stop); video.addEventListener("ended", stop);
    return () => {
      cancelAnimationFrame(frame); previewEnd.current = null;
      video.removeEventListener("play", tick); video.removeEventListener("pause", stop); video.removeEventListener("ended", stop);
      video.pause(); video.removeAttribute("src"); video.load();
    };
  }, [sourceUrl]);

  async function upload(file?: File) {
    if (!file || busy) return;
    if (!file.size || file.size > 500 * 1048576) { setError("Pilih video yang tidak kosong dan maksimal 500 MB."); return; }
    const current = ++version.current; setPhase("Mengunggah dan memeriksa video…"); setError("");
    const data = new FormData(); data.append("kind", "subtitle"); data.append("file", file);
    try {
      const uploaded = await request<Source>("/api/uploads", { method: "POST", body: data });
      if (current !== version.current) { discard(uploaded); return; }
      discard(staged.current); staged.current = uploaded;
      setSource(uploaded); setJob(null); setExportJob(null); setDocument({ segments: [], style: DEFAULT_SUBTITLE_STYLE }); setSaved(""); setPreviewError(false); setTime(0);
      window.history.replaceState(null, "", "/video-studio/subtitle/");
    } catch (reason) { if (current === version.current) setError(reason instanceof Error ? reason.message : "Video belum dapat dibuka."); }
    finally { if (current === version.current) setPhase(""); }
  }
  useEffect(() => {
    if (!ready) return;
    const id = new URLSearchParams(window.location.search).get("presentation_job");
    if (!id || new URLSearchParams(window.location.search).has("job")) return;
    const controller = new AbortController(); setPhase("Membuka hasil rekaman presentasi…");
    void (async () => {
      try {
        if (!/^[a-f0-9]{32}$/.test(id)) throw new Error("Identitas rekaman tidak valid.");
        const recording = await request<Job>("/api/jobs/" + id, { signal: controller.signal });
        if (recording.kind !== "presentation" || recording.state !== "completed" || !recording.result?.files?.result) throw new Error("MP4 rekaman belum tersedia. Buat MP4 di Studio Presentasi dahulu.");
        if ((recording.result.output_bytes ?? 0) > 500 * 1048576) throw new Error("MP4 rekaman melebihi 500 MB. Gunakan rekaman lebih pendek.");
        const response = await apiFetch(API + "/api/jobs/" + id + "/files/result", { signal: controller.signal });
        if (!response.ok) throw new Error("MP4 rekaman sudah tidak tersedia. Pilih salinan yang telah diunduh.");
        if (Number(response.headers.get("content-length")) > 500 * 1048576) throw new Error("MP4 rekaman melebihi 500 MB. Gunakan rekaman lebih pendek.");
        const blob = await response.blob();
        if (controller.signal.aborted) return;
        setPhase(""); await upload(new File([blob], "rekaman-presentasi.mp4", { type: "video/mp4" }));
      } catch (reason) { if (!controller.signal.aborted) { setPhase(""); setError(reason instanceof Error ? reason.message : "Rekaman belum dapat dibuka."); } }
    })();
    return () => controller.abort();
  }, [ready]);

  async function create(payload: object) {
    const data = new FormData(); data.append("payload", JSON.stringify(payload));
    return request<Job>("/api/jobs", { method: "POST", body: data });
  }
  async function generate() {
    if (!source || busy) return;
    setPhase("Memulai pengenalan ucapan…"); setError("");
    try {
      const accepted = await create({ kind: "subtitle", operation: "transcribe", upload_id: source.id, language });
      staged.current = null; setSource(null); setJob(accepted); setExportJob(null);
      window.history.replaceState(null, "", "/video-studio/subtitle/?job=" + accepted.id);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Subtitle belum dapat dibuat."); }
    finally { setPhase(""); }
  }
  async function saveDraft() {
    if (!job || !result || validation) throw new Error(validation || "Subtitle belum tersedia.");
    const savedDocument = await request<SubtitleDocument>(`/api/jobs/${job.id}/subtitle-document`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: serialized });
    setDocument(savedDocument); setSaved(JSON.stringify(savedDocument)); return savedDocument;
  }
  async function saveOrExport(action: "save" | "srt" | "mp4") {
    if (busy || !result || validation) return;
    setPhase(action === "mp4" ? "Menyiapkan ekspor MP4…" : "Menyimpan koreksi…"); setError(""); setNotice("");
    try {
      const snapshot = await saveDraft();
      if (action === "mp4") {
        const accepted = await create({ kind: "subtitle", operation: "export", source_job_id: job!.id, document: snapshot });
        setExportJob(accepted); window.history.replaceState(null, "", `/video-studio/subtitle/?job=${job!.id}&export_job=${accepted.id}`);
      } else if (action === "srt") {
        const response = await apiFetch(`${API}/api/jobs/${job!.id}/subtitle-srt`, { cache: "no-store" });
        if (!response.ok) throw new Error("Unduhan SRT gagal. Koreksi yang berhasil disimpan tetap tersedia.");
        const url = URL.createObjectURL(await response.blob());
        const link = window.document.createElement("a"); link.href = url; link.download = "subtitle.srt"; window.document.body.appendChild(link); link.click(); link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 10000);
      } else setNotice("Koreksi tersimpan. Kamu dapat membuka kembali pekerjaan ini melalui riwayat.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Koreksi atau ekspor belum berhasil. Draf tetap ada di halaman ini."); }
    finally { setPhase(""); }
  }
  function change(index: number, patch: Partial<Cue>) {
    setDocument(previous => ({ ...previous, segments: previous.segments.map((cue, at) => at === index ? { ...cue, ...patch } : cue) })); setNotice("");
  }
  function addCue() {
    const start = Math.round((player.current?.currentTime ?? time) * 1000) / 1000;
    const next = document.segments.find(cue => cue.start > start);
    if (activeCue(document.segments, start)) { setError("Waktu pemutar masih berada di dalam subtitle. Pilih jeda kosong atau sesuaikan waktunya dahulu."); return; }
    const end = Math.min(duration, next?.start ?? duration, start + 2);
    if (end - start < .04 || document.segments.length >= 2000) { setError("Tidak ada ruang untuk bagian baru pada waktu ini, atau batas bagian sudah tercapai."); return; }
    const cue = { start, end, text: "" }, segments = [...document.segments, cue].sort((a, b) => a.start - b.start);
    setDocument(previous => ({ ...previous, segments })); setSelected(segments.indexOf(cue)); setError("");
  }
  async function cancel(item: Job) {
    try { await request(`/api/jobs/${item.id}/cancel`, { method: "POST" }); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Pembatalan belum berhasil."); }
  }
  function jobStatus(item: Job | null, label: string) {
    if (!item) return null;
    return <section className="su-status" aria-label={label}><header><strong>{label}</strong><span>{item.state === "completed" ? "Selesai" : item.state === "failed" ? "Gagal" : item.state === "cancelled" ? "Dibatalkan" : item.state === "queued" ? "Dalam antrean" : "Sedang diproses"}</span></header><p role="status">{item.error || item.message}</p>{active(item) && <><progress max={1} value={item.progress} aria-label={`Progres ${label}`}/><button className="secondary-button" onClick={() => void cancel(item)}>Batalkan {label.toLowerCase()}</button></>}</section>;
  }
  const cue = document.segments[selected];
  return <StudioShell activeTool="video-studio" activeFeature="video-subtitle" category="Media" title="Subtitle otomatis" description="Dari ucapan menjadi subtitle. Periksa teks dan waktunya, lalu simpan SRT atau video bersubtitle." navDisabled={busy}>
    <div className="su-workspace">
      {error && <p className="error-box" role="alert">{error}</p>}{notice && <p className="su-notice" role="status">{notice}</p>}{phase && <p className="su-phase" role="status">{phase}</p>}
      {!result && <section className="su-setup" aria-label="Sumber dan bahasa"><label className="su-upload"><Upload size={24}/><strong>{source ? "Ganti video" : "Pilih video dengan ucapan"}</strong><span>MP4, MOV, MKV, AVI, WebM · Maks. 500 MB / 30 menit</span><input type="file" aria-label="Video untuk subtitle" accept=".mp4,.mov,.mkv,.avi,.webm" disabled={busy} onChange={event => { void upload(event.target.files?.[0]); event.target.value = ""; }}/></label><div className="su-language"><label>Bahasa ucapan<input list="su-languages" value={language} disabled={busy} onChange={event => setLanguage(event.target.value)}/></label><datalist id="su-languages">{languages.map(value => <option key={value} value={value}/>)}</datalist><p>Auto mendeteksi bahasa. Pilih bahasa tertentu bila diketahui. Subtitle mengikuti bahasa asli, tanpa penerjemahan.</p><button className="primary-button" disabled={!source || busy} onClick={() => void generate()}><Captions size={18}/>Buat subtitle otomatis</button></div></section>}
      {(source || result || exported) && <p className="su-source-name">{result?.source_name ?? source?.filename ?? exported?.source_name} · {timeLabel(duration)}</p>}
      {jobStatus(job, "Pembuatan subtitle")}
      {(sourceUrl || result) && <section className="su-editor" aria-label="Editor subtitle"><div className="su-video-column"><div className="su-video" ref={preview} style={{ aspectRatio: `${sourceWidth} / ${sourceHeight}`, maxWidth: `${600 * sourceWidth / sourceHeight}px` }}><video key={sourceUrl} ref={player} src={sourceUrl ? API + sourceUrl : undefined} controls playsInline preload="metadata" aria-label="Pratinjau video subtitle" onSeeked={event => setTime(event.currentTarget.currentTime)} onError={() => setPreviewError(true)}/>{currentCue && <div className={`su-caption${document.style.background ? " has-background" : ""}`} style={{ fontSize: `${Math.max(6, videoHeight * document.style.font_size / 100)}px`, fontFamily: fontReady ? "MyToolsSubtitle, Arial, sans-serif" : "Arial, sans-serif" }} aria-label="Subtitle pada waktu pemutar"><span dir="auto">{currentCue.text}</span></div>}</div><p className="su-preview-note">{!sourceUrl ? "Video sumber tidak tersedia. Kamu masih dapat memperbaiki dan mengunduh SRT." : previewError ? "Browser tidak dapat memutar codec sumber ini atau sumber sudah tidak tersedia. Teks dan waktu masih dapat diedit; periksa MP4 setelah ekspor." : "Putar video untuk memeriksa waktu subtitle. Klik Putar pada bagian yang ingin diperbaiki."}</p>{result && <fieldset className="su-style" disabled={busy}><legend>Tampilan subtitle</legend><label>Ukuran tulisan<select value={document.style.font_size} onChange={event => setDocument(previous => ({ ...previous, style: { ...previous.style, font_size: Number(event.target.value) } }))}><option value={3}>Kecil</option><option value={4}>Sedang</option><option value={5}>Besar</option><option value={6}>Sangat besar</option></select></label><label className="su-check"><input type="checkbox" checked={document.style.background} onChange={event => setDocument(previous => ({ ...previous, style: { ...previous.style, background: event.target.checked } }))}/>Latar hitam di belakang teks</label><small>Ukuran mengikuti tinggi video. Pratinjau browser dapat sedikit berbeda dari MP4; periksa hasil ekspor sebelum dibagikan.</small></fieldset>}</div>
        {result && <div className="su-text-column"><header><h2>Periksa subtitle</h2><span>{dirty ? "Ada perubahan belum disimpan" : "Koreksi tersimpan"}</span></header><div className="su-cue-list" aria-label="Daftar bagian subtitle">{document.segments.map((item, index) => <button type="button" className={`su-cue${selected === index ? " selected" : ""}${currentCue === item ? " playing" : ""}`} key={index} aria-pressed={selected === index} onClick={() => setSelected(index)}><span>{timeLabel(item.start)} — {timeLabel(item.end)}</span><b dir="auto">{item.text || "Tulis subtitle bagian ini…"}</b></button>)}</div><fieldset className="su-edit-fields" disabled={busy}><legend>{cue ? `Bagian ${selected + 1}` : "Bagian subtitle"}</legend>{cue && <><label>Teks subtitle<textarea value={cue.text} maxLength={280} rows={3} dir="auto" onChange={event => change(selected, { text: event.target.value })}/></label><div className="su-times"><label>Awal (detik)<input type="number" min={0} max={duration} step="0.01" value={Number.isFinite(cue.start) ? cue.start : ""} onChange={event => change(selected, { start: event.target.value === "" ? NaN : Number(event.target.value) })}/></label><label>Akhir (detik)<input type="number" min={0} max={duration} step="0.01" value={Number.isFinite(cue.end) ? cue.end : ""} onChange={event => change(selected, { end: event.target.value === "" ? NaN : Number(event.target.value) })}/></label></div><div className="su-inline-actions"><button className="secondary-button" disabled={previewError || !Number.isFinite(cue.start) || !Number.isFinite(cue.end) || cue.start < 0 || cue.end <= cue.start || cue.end > duration} onClick={() => { if (player.current) { player.current.currentTime = Math.max(0, cue.start); previewEnd.current = cue.end; void player.current.play().catch(() => setError("Pemutar belum dapat diputar. Gunakan kontrol video atau periksa MP4 hasil.")); } }}><Play size={15}/>Putar bagian</button><button className="secondary-button" onClick={() => { setDocument(previous => ({ ...previous, segments: previous.segments.filter((_, index) => index !== selected) })); setSelected(Math.max(0, selected - 1)); }}><Trash2 size={15}/>Hapus bagian</button></div></>}<button className="secondary-button" onClick={addCue}><Plus size={15}/>Tambah di waktu pemutar</button></fieldset></div>}
      </section>}
      {result && <section className="su-actions" aria-label="Simpan dan ekspor subtitle">{validation && <p className="su-validation" role="alert">{validation}</p>}<div><button className="secondary-button" disabled={busy || !!validation || !dirty} onClick={() => void saveOrExport("save")}><Save size={16}/>Simpan koreksi</button><button className="secondary-button" disabled={busy || !!validation} onClick={() => void saveOrExport("srt")}><Download size={16}/>Unduh SRT</button><button className="primary-button" disabled={busy || !!validation || !configuration?.burn_available || !fontReady || !sourceUrl} onClick={() => void saveOrExport("mp4")}><Captions size={16}/>Ekspor MP4 bersubtitle</button></div>{configuration?.message && <p>{configuration.message}</p>}<small>SRT menyimpan teks dan waktu. Tampilan tulisan diterapkan pada MP4, bukan pada file SRT.</small></section>}
      {jobStatus(exportJob, "Ekspor MP4")}
      {exported && <section className="su-result" aria-label="Hasil video bersubtitle"><h2>MP4 bersubtitle siap</h2>{outdated && <p className="su-notice">Perubahan terbaru belum masuk ke video ini. Ekspor ulang untuk menerapkannya.</p>}<video src={API + exported.files.result.url} controls playsInline aria-label="Hasil MP4 bersubtitle"/><a className="primary-button" href={API + exported.files.result.url + "?download=true"}><Download size={16}/>{outdated ? "Unduh MP4 versi sebelumnya" : "Unduh MP4 bersubtitle"}</a><a className="secondary-button" href={API + exported.files.srt.url + "?download=true"}>Unduh SRT versi MP4 ini</a></section>}
      {result && <a className="secondary-button" href={busy ? undefined : "/video-studio/subtitle/"} aria-disabled={busy || undefined}>Buat subtitle untuk video lain</a>}
      <p className="su-footnote">Diproses setelah video diunggah, bukan subtitle live. Model Whisper multilingual diunduh pada pemakaian pertama. Aksen, suara tidak jelas dan bahasa campuran dapat menghasilkan kesalahan; periksa teks serta waktunya. Sumber dan koreksi pekerjaan disimpan lokal dengan retensi tujuh hari; unduh hasil penting. MP4 dienkode ulang ke H.264/AAC, dimensi genap, tanpa metadata sumber.</p>
    </div>
  </StudioShell>;
}
