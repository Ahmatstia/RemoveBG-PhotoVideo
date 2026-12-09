"use client";

import { ArrowDown, ArrowLeft, ArrowUp, Download, FileText, ShieldCheck, Trash2, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { API, apiFetch } from "@/local-api";
import { ToolNavigation } from "@/components/tool-navigation";
import "./pdf-studio.css";

const TOOLS = [
  ["merge", "Gabung PDF", "Satukan beberapa PDF sesuai urutan file."],
  ["split", "Pisah PDF", "Satu file per halaman atau per rentang, dalam ZIP."],
  ["extract", "Ambil halaman", "Simpan halaman pilihan sebagai satu PDF."],
  ["organize", "Atur urutan", "Susun ulang seluruh halaman PDF."],
  ["delete", "Hapus halaman", "Buang halaman yang tidak diperlukan."],
  ["rotate", "Putar halaman", "Putar semua atau sebagian halaman."],
  ["compress", "Kompres PDF", "Optimasi struktur dan pilihan kualitas gambar."],
  ["images-to-pdf", "Gambar ke PDF", "Satukan JPG, PNG, dan WebP menjadi PDF."],
  ["pdf-to-images", "PDF ke gambar", "Ekspor halaman ke PNG/JPG dalam ZIP."],
] as const;
type Operation = typeof TOOLS[number][0];
type Uploaded = { id: string; filename: string; preview_url: string; details: { pages: number; size: number; format: string } };
type Job = { id: string; kind: string; state: string; progress: number; message: string; error?: string; result?: { operation: Operation; pages: number; input_bytes: number; output_bytes: number; note: string; files: Record<string, { filename: string }> } };
const size = (bytes: number) => bytes >= 1048576 ? `${(bytes / 1048576).toFixed(2)} MB` : `${(bytes / 1024).toFixed(1)} KB`;
class ApiError extends Error { constructor(message: string, public status: number) { super(message); } }
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(API + path, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(typeof data.detail === "string" ? data.detail : "Permintaan PDF gagal. Coba lagi.", response.status);
  return data;
}

export default function PdfStudioPage() {
  const [operation, setOperation] = useState<Operation>("merge");
  const [files, setFiles] = useState<Uploaded[]>([]);
  const [pages, setPages] = useState("");
  const [rotation, setRotation] = useState(90);
  const [compression, setCompression] = useState("lossless");
  const [dpi, setDpi] = useState(120);
  const [imageFormat, setImageFormat] = useState("png");
  const [job, setJob] = useState<Job | null>(null);
  const [uploading, setUploading] = useState("");
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const staged = useRef<Uploaded[]>([]);
  const version = useRef(0);
  const picker = useRef<HTMLInputElement>(null);
  const active = !!job && ["queued", "running"].includes(job.state);
  const busy = active || !!uploading || starting;
  const tool = TOOLS.find((item) => item[0] === operation)!;
  const many = operation === "merge" || operation === "images-to-pdf";
  const selectedPages = ["split", "extract", "organize", "delete", "rotate", "pdf-to-images"].includes(operation);

  function discard(items: Uploaded[]) { items.forEach((item) => { void request("/api/uploads/" + item.id, { method: "DELETE" }).catch(() => {}); }); }
  useEffect(() => () => { version.current++; discard(staged.current); }, []);
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("job");
    if (!id) return;
    const current = version.current;
    const controller = new AbortController();
    request<Job>("/api/jobs/" + encodeURIComponent(id), { signal: controller.signal }).then((restored) => {
      if (current !== version.current) return;
      if (restored.kind !== "pdf") throw new Error("Pekerjaan ini bukan hasil PDF Studio.");
      setJob(restored);
      if (restored.result?.operation && TOOLS.some((item) => item[0] === restored.result?.operation)) setOperation(restored.result.operation);
    }).catch((reason) => { if (!controller.signal.aborted && current === version.current) setError(reason.message); });
    return () => controller.abort();
  }, []);
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.state)) return;
    let mounted = true;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const snapshot = await request<Job>("/api/jobs/" + encodeURIComponent(job!.id), { cache: "no-store" });
        if (!mounted) return;
        setJob(snapshot); setError("");
        if (snapshot.result?.operation && TOOLS.some((item) => item[0] === snapshot.result?.operation)) setOperation(snapshot.result.operation);
        if (["queued", "running"].includes(snapshot.state)) timer = setTimeout(poll, 800);
      } catch (reason) {
        if (mounted && reason instanceof ApiError && reason.status === 404) {
          setJob((current) => current ? { ...current, state: "failed", error: "Pekerjaan sudah tidak tersedia. Pilih ulang file untuk memulai lagi." } : null);
          return;
        }
        if (mounted) { setError(reason instanceof Error ? reason.message : "Status belum dapat dimuat. Memeriksa kembali…"); timer = setTimeout(poll, 2500); }
      }
    }
    void poll();
    return () => { mounted = false; clearTimeout(timer); };
  }, [job?.id, job?.state]);

  function selectTool(value: Operation) {
    window.history.replaceState(null, "", "/pdf-studio/");
    version.current++; discard(staged.current); staged.current = [];
    setFiles([]); setJob(null); setOperation(value); setPages(""); setError("");
    if (picker.current) picker.current.value = "";
  }

  async function upload(chosen: FileList | null) {
    if (!chosen?.length || busy) return;
    const incoming = Array.from(chosen);
    if ((!many && files.length + incoming.length > 1) || files.length + incoming.length > 10) { setError(many ? "Maksimal 10 file. Hapus file yang tidak diperlukan." : "Operasi ini memakai satu PDF. Hapus file sebelumnya untuk menggantinya."); return; }
    if (incoming.some((file) => !file.size || file.size > 25 * 1048576) || incoming.reduce((sum, file) => sum + file.size, files.reduce((sum, file) => sum + file.details.size, 0)) > 100 * 1048576) { setError("File tidak boleh kosong; maksimal 25 MB per file dan 100 MB total."); return; }
    const current = ++version.current;
    window.history.replaceState(null, "", "/pdf-studio/");
    setError(""); setJob(null);
    const added: Uploaded[] = [];
    try {
      for (let index = 0; index < incoming.length; index++) {
        setUploading(`Memeriksa file ${index + 1}/${incoming.length}…`);
        const form = new FormData(); form.append("kind", "pdf"); form.append("file", incoming[index]);
        const result = await request<Uploaded>("/api/uploads", { method: "POST", body: form });
        if (current !== version.current) { discard([...added, result]); return; }
        added.push(result);
      }
      staged.current = [...staged.current, ...added]; setFiles(staged.current);
    } catch (reason) {
      discard(added);
      if (current === version.current) setError(reason instanceof Error ? reason.message : "File tidak dapat dibaca.");
    } finally { if (current === version.current) setUploading(""); }
  }

  function remove(index: number) {
    const next = [...files]; const [deleted] = next.splice(index, 1);
    discard([deleted]); staged.current = next; setFiles(next); setError("");
  }
  function move(index: number, delta: number) {
    const next = [...files]; [next[index], next[index + delta]] = [next[index + delta], next[index]];
    staged.current = next; setFiles(next);
  }
  async function start() {
    if (busy || !files.length) return;
    setStarting(true); setError("");
    const form = new FormData(); form.append("payload", JSON.stringify({ kind: "pdf", operation, upload_ids: files.map((file) => file.id), pages, rotation, compression, dpi, image_format: imageFormat }));
    try {
      const accepted = await request<Job>("/api/jobs", { method: "POST", body: form });
      staged.current = []; setFiles([]); setJob(accepted);
      window.history.replaceState(null, "", "/pdf-studio/?" + new URLSearchParams({ job: accepted.id }));
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Pekerjaan belum dapat dimulai."); }
    finally { setStarting(false); }
  }

  return <div className="ps-shell">
    <header className="ps-top"><a href="/"><ArrowLeft size={15} />Kembali ke MyTools</a><span><ShieldCheck size={15} />Pemrosesan lokal di PC ini</span></header>
    <div className="mobile-nav"><ToolNavigation activeTool="pdf-studio" /></div>
    <div className="ps-layout"><aside className="sidebar"><ToolNavigation activeTool="pdf-studio" /><div className="sidebar-tip"><strong>Dokumen tetap lokal</strong>File diproses oleh aplikasi di PC ini. Hasil mengikuti retensi pekerjaan tujuh hari.</div></aside>
      <main className="ps-main"><header className="ps-heading"><h1>PDF Studio</h1><p>Rapikan dokumen, atur halaman, dan ubah format. Pilih alat, tambahkan file, lalu periksa hasilnya.</p></header>
        <nav className="ps-tools" aria-label="Alat PDF"><a className="ps-editor-link" href="/pdf-studio/editor/?draw_signature=1#buat-tanda-tangan"><b>Buat tanda tangan</b><span>Gambar dengan mouse/jari, unduh PNG transparan.</span></a><a className="ps-editor-link" href="/pdf-studio/editor/"><b>Isi & tanda tangan</b><span>Tambahkan teks, tanggal, dan PNG tanda tangan.</span></a>{TOOLS.map(([key, label, description]) => <button key={key} type="button" aria-pressed={operation === key} disabled={busy} onClick={() => selectTool(key)}><b>{label}</b><span>{description}</span></button>)}</nav>
        <div className="ps-workspace">
          <section className="ps-input" aria-labelledby="pdf-input-title"><h2 id="pdf-input-title">{tool[1]}</h2><p>{tool[2]}</p>
            <label className="ps-upload"><Upload size={22} /><b>{many ? "Pilih file atau tambahkan lagi" : "Pilih satu PDF"}</b><span>{operation === "images-to-pdf" ? "JPG, PNG, WebP; transparansi menjadi putih" : "PDF biasa tanpa password atau formulir interaktif"}</span><input ref={picker} aria-label="Pilih file PDF Studio" type="file" disabled={busy} multiple={many} accept={operation === "images-to-pdf" ? ".jpg,.jpeg,.png,.webp" : ".pdf"} onChange={(event) => { void upload(event.target.files); event.target.value = ""; }} /></label>
            <p className="ps-limit">Maks. 25 MB/file, 100 MB total, 10 file, dan 200 halaman/job. Gambar maks. 20 MP.</p>
            {uploading && <p role="status">{uploading}</p>}
            <ol className="ps-files">{files.map((file, index) => <li key={file.id}><img src={API + file.preview_url} alt={`Preview ${file.filename}`} /><div><b>{file.filename}</b><span>{file.details.pages} halaman · {size(file.details.size)}</span></div><div className="ps-file-actions"><button aria-label={`Naikkan ${file.filename}`} disabled={busy || !index} onClick={() => move(index, -1)}><ArrowUp size={14} /></button><button aria-label={`Turunkan ${file.filename}`} disabled={busy || index === files.length - 1} onClick={() => move(index, 1)}><ArrowDown size={14} /></button><button aria-label={`Hapus ${file.filename}`} disabled={busy} onClick={() => remove(index)}><Trash2 size={14} /></button></div></li>)}</ol>
            <fieldset disabled={busy} className="ps-options"><legend>Pengaturan</legend>
              {selectedPages && <label>{operation === "split" ? "Rentang bagian" : operation === "organize" ? "Urutan halaman" : operation === "delete" ? "Halaman yang dihapus" : "Pilihan halaman"}<input value={pages} onChange={(event) => setPages(event.target.value)} maxLength={2000} placeholder={operation === "organize" ? "3,1,2" : "1-3,5,7"} /><small>{operation === "split" ? "Setiap bagian dipisahkan koma, misalnya 1-3,4-6. Kosongkan untuk satu file per halaman." : operation === "organize" ? "Tuliskan seluruh halaman tepat sekali sesuai urutan baru. Kosong = urutan asli." : operation === "delete" ? "Isi nomor/rentang yang dihapus; minimal satu halaman harus tersisa." : "Nomor halaman mulai dari 1. Kosong = semua halaman."}</small></label>}
              {operation === "organize" && files.length === 1 && <button type="button" className="secondary-button" onClick={() => setPages(Array.from({ length: files[0].details.pages }, (_, index) => files[0].details.pages - index).join(","))}>Balik urutan halaman</button>}
              {operation === "rotate" && <label>Putaran<select value={rotation} onChange={(event) => setRotation(Number(event.target.value))}><option value={90}>90° searah jarum jam</option><option value={180}>180°</option><option value={270}>270° searah jarum jam</option></select></label>}
              {operation === "compress" && <label>Mode kompresi<select value={compression} onChange={(event) => setCompression(event.target.value)}><option value="lossless">Tanpa penurunan kualitas gambar</option><option value="balanced">Seimbang — turunkan kualitas gambar tertentu</option></select><small>Teks tetap berupa teks. Hasil bergantung pada isi PDF; jika optimasi lebih besar, file asli diberikan.</small></label>}
              {operation === "images-to-pdf" && <p>Satu gambar per halaman, urutan mengikuti daftar file. Orientasi foto dikoreksi; area transparan diisi putih.</p>}
              {operation === "pdf-to-images" && <><label>Format gambar<select value={imageFormat} onChange={(event) => setImageFormat(event.target.value)}><option value="png">PNG</option><option value="jpg">JPG</option></select></label><label>Resolusi<select value={dpi} onChange={(event) => setDpi(Number(event.target.value))}>{[72, 120, 150, 200].map((value) => <option key={value} value={value}>{value} DPI</option>)}</select><small>Maks. 16 MP/halaman dan 80 MP total render. Pilih sebagian halaman atau turunkan DPI untuk dokumen besar.</small></label></>}
            </fieldset>
            <button type="button" className="primary-button" disabled={busy || !files.length} onClick={() => void start()}><FileText size={16} />{starting ? "Menyiapkan…" : "Proses " + tool[1]}</button>
            {error && <p className="ps-error" role="alert">{error}</p>}
          </section>
          <section className="ps-output" aria-labelledby="pdf-result-title"><h2 id="pdf-result-title">Hasil & unduhan</h2>
            {!job ? <div className="ps-empty"><FileText size={42} strokeWidth={1} /><h3>Dokumen siap dirapikan.</h3><p>File asli tidak ditimpa. Preview halaman pertama dan tautan unduh muncul setelah pemrosesan selesai.</p></div> : <>
              <div role="status" className="ps-job"><b>{job.state === "completed" ? "Selesai" : job.state === "cancelled" ? "Dibatalkan" : job.state === "failed" ? "Gagal" : "Memproses"}</b><p>{job.message}</p><progress aria-label="Progres PDF" max={1} value={job.progress} />{active && <button type="button" className="secondary-button" onClick={() => { void request("/api/jobs/" + job.id + "/cancel", { method: "POST" }).catch((reason) => setError(reason.message)); }}>Batalkan proses</button>}</div>
              {job.error && <p className="ps-error" role="alert">{job.error}</p>}
              {job.state === "completed" && job.result && <div className="ps-result">
                {job.result.files.preview && <figure className="ps-preview-figure"><img className="ps-result-preview" src={API + "/api/jobs/" + job.id + "/files/preview"} alt="Preview halaman pertama hasil" /><figcaption>Preview halaman pertama hasil. Unduh file untuk memeriksa seluruh halaman.</figcaption></figure>}
                <div className="ps-stats"><span><b>{job.result.pages}</b> halaman hasil</span><span>{size(job.result.input_bytes)} → <b>{size(job.result.output_bytes)}</b></span></div>
                <p>{job.result.note}</p>
                {job.result.files.result && <a className="primary-button" href={API + "/api/jobs/" + job.id + "/files/result?download=1"}><Download size={16} />Unduh {job.result.files.result.filename.endsWith(".zip") ? "ZIP" : "PDF"}</a>}
                <small>Untuk proses berikutnya, pilih ulang file sumber. Unggahan sementara dibersihkan setelah pekerjaan selesai.</small>
              </div>}
            </>}
            <p className="ps-footnote">Perubahan dapat memengaruhi bookmark, lampiran, atau fitur PDF khusus. Dokumen terkunci dan formulir/tanda tangan digital belum didukung. PDF ke Word/Excel, OCR, dan pengeditan isi teks belum termasuk alat ini.</p>
          </section>
        </div>
      </main>
    </div>
  </div>;
}
