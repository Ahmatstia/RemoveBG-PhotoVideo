"use client";
import { useEffect, useState } from "react";
import { StudioShell } from "@/components/studio-shell";
import { ToolCatalog } from "./tool-catalog";
import { type StudioId, type ToolCategory } from "./catalog";
import { CATEGORIES, operationHref, studioFeatures, studioOverview } from "./hierarchy";
import { API, apiFetch } from "@/local-api";

export function CatalogLanding({ category }: { category?: ToolCategory }) {
  const [filter, setFilter] = useState<ToolCategory | "Semua">(category ?? "Semua");
  return <StudioShell allNavigation={!category} category={category} title={category ? CATEGORIES[category].title : "Apa yang ingin kamu kerjakan?"} description={category ? "Pilih studio atau alat yang sesuai dengan pekerjaanmu." : "Pilih kategori, studio, atau cari langsung fitur yang kamu butuhkan."}>
    <ToolCatalog blocked={false} category={filter} onCategoryChange={setFilter} fixedCategory={!!category} hideIntro/>
  </StudioShell>;
}
export default function StudioLanding({ studio }: { studio: StudioId }) {
  const overview = studioOverview(studio);
  const [notice, setNotice] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    let path: string | undefined;
    if (studio === "image" && params.get("mode") === "target") path = "/image-studio/kompres/";
    else if (studio === "image" && params.has("photo_job")) path = "/image-studio/resize/";
    else if (studio === "video" && params.has("presentation_job")) path = "/video-studio/potong/";
    else if (studio === "presentation" && (params.has("job") || params.has("practice"))) path = params.get("practice") === "1" ? "/presentation-studio/latihan/" : "/presentation-studio/rekam/";
    if (path) { window.location.replace(path + window.location.search); return; }
    const id = params.get("job");
    if (!id || !["video", "audio", "pdf"].includes(studio)) return;
    const abort = new AbortController(); let timer: ReturnType<typeof setTimeout>;
    const restore = async () => {
      try {
        const response = await apiFetch(API + "/api/jobs/" + encodeURIComponent(id), { signal: abort.signal, cache: "no-store" });
        if (!response.ok) throw new Error("Pekerjaan sudah tidak tersedia. Pilih fitur untuk memulai lagi.");
        const job = await response.json(); if (abort.signal.aborted) return;
        const expected = studio === "video" ? "video-studio" : studio === "audio" ? "audio" : "pdf";
        if (job.kind !== expected) throw new Error("Pekerjaan ini berasal dari studio lain.");
        const operation = job.result?.operation;
        const destination = operation ? operationHref(studio as "video" | "audio" | "pdf", operation) : undefined;
        if (destination) { window.location.replace(destination + "?job=" + encodeURIComponent(id)); return; }
        if (["queued", "running"].includes(job.state)) {
          setNotice(job.message || "Pekerjaan masih berjalan. Halaman hasil dibuka setelah siap."); timer = setTimeout(restore, 1000);
        } else { setFailed(job.state === "failed"); setNotice(job.error || job.message || "Pekerjaan berakhir tanpa hasil. Pilih fitur untuk memulai lagi."); }
      } catch (reason) { if (!abort.signal.aborted) { setFailed(true); setNotice(reason instanceof Error ? reason.message : "Riwayat belum dapat dibuka."); } }
    };
    void restore(); return () => { abort.abort(); clearTimeout(timer); };
  }, [studio]);
  const activeTool = ({ video: "video-studio", image: "image-studio", audio: "audio-studio", pdf: "pdf-studio", presentation: "presentation" } as const)[studio];
  return <StudioShell activeTool={activeTool} activeFeature={overview.id} category={overview.category} title={overview.title} description="Pilih satu fitur. Setiap fitur memiliki halaman sendiri; gunakan sidebar untuk berpindah pekerjaan.">
    {notice && <p className={failed ? "error-box" : "field-hint"} role={failed ? "alert" : "status"}>{notice}</p>}
    <div className="tc-results" aria-label={`Pilihan fitur ${overview.title}`}>{studioFeatures(studio).map(tool => <article className="tc-tool" key={tool.id}><a className="tc-open" href={tool.href}><h2>{tool.title}</h2><p>{tool.description}</p><span>Buka {tool.title.toLowerCase()}</span></a></article>)}</div>
  </StudioShell>;
}
