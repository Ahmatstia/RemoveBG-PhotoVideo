import {
  ArrowDownToLine,
  AudioLines,
  ChartNoAxesCombined,
  ChevronDown,
  Clapperboard,
  Database,
  FileText,
  ImagePlus,
} from "lucide-react";

export type MediaTool = "video" | "photo" | "transcription" | "download";
type Tool = { id: MediaTool; label: string; icon: typeof Clapperboard };

const mediaTools: Tool[] = [
  { id: "video", label: "Hapus latar video", icon: Clapperboard },
  { id: "photo", label: "Hapus latar foto", icon: ImagePlus },
  { id: "transcription", label: "Transkripsi", icon: AudioLines },
  { id: "download", label: "Unduh media", icon: ArrowDownToLine },
];

export function ToolNavigation({
  activeTool,
  onSelectTool,
  disabled = false,
}: {
  activeTool: MediaTool | "decision-support" | "scraping" | "image-studio" | "pdf-studio" | "ocr-studio" | "audio-studio" | "video-studio" | "document-scan" | "presentation";
  onSelectTool?: (tool: MediaTool) => void;
  disabled?: boolean;
}) {
  return (
    <nav className="tool-navigation" aria-label="Kategori alat">
      <div className="nav-label">Alat kerja</div>
      <details className="tool-nav-group" open>
        <summary><span><Clapperboard size={15} /> Produksi Media</span><ChevronDown className="tool-nav-chevron" size={15} /></summary>
        <div className="tool-nav-items">
          <a className={`tool-nav-item${activeTool === "presentation" ? " active" : ""}`} aria-current={activeTool === "presentation" ? "page" : undefined} href="/presentation-studio/"><span className="tool-nav-icon"><Clapperboard size={15}/></span>Studio Presentasi</a>
          <a className={`tool-nav-item${activeTool === "video-studio" ? " active" : ""}`} aria-current={activeTool === "video-studio" ? "page" : undefined} href="/video-studio/">
            <span className="tool-nav-icon"><Clapperboard size={15} /></span>Video Studio
          </a>
          <a className={`tool-nav-item${activeTool === "audio-studio" ? " active" : ""}`} aria-current={activeTool === "audio-studio" ? "page" : undefined} href="/audio-studio/">
            <span className="tool-nav-icon"><AudioLines size={15} /></span>Audio Studio
          </a>
          <a className={`tool-nav-item${activeTool === "image-studio" ? " active" : ""}`} aria-current={activeTool === "image-studio" ? "page" : undefined} href="/image-studio/">
            <span className="tool-nav-icon"><ImagePlus size={15} /></span>Image Studio
          </a>
          {mediaTools.map(({ id, label, icon: Icon }) => {
            const active = activeTool === id;
            const content = <><span className="tool-nav-icon"><Icon size={15} /></span>{label}</>;
            return onSelectTool ? (
              <button key={id} type="button" className={`tool-nav-item${active ? " active" : ""}`} aria-current={active ? "page" : undefined} disabled={disabled} onClick={() => onSelectTool(id)}>{content}</button>
            ) : (
              <a key={id} className={`tool-nav-item${active ? " active" : ""}`} aria-current={active ? "page" : undefined} href={`/?tool=${id}`}>{content}</a>
            );
          })}
        </div>
      </details>
      <details className="tool-nav-group" open>
        <summary><span><FileText size={15} /> Dokumen</span><ChevronDown className="tool-nav-chevron" size={15} /></summary>
        <div className="tool-nav-items"><a className="tool-nav-item" href="/pdf-studio/editor/?draw_signature=1#buat-tanda-tangan"><span className="tool-nav-icon"><FileText size={15} /></span>Buat tanda tangan</a><a className={`tool-nav-item${activeTool === "document-scan" ? " active" : ""}`} aria-current={activeTool === "document-scan" ? "page" : undefined} href="/scan-dokumen/"><span className="tool-nav-icon"><FileText size={15} /></span>Scan Dokumen</a><a className={`tool-nav-item${activeTool === "pdf-studio" ? " active" : ""}`} aria-current={activeTool === "pdf-studio" ? "page" : undefined} href="/pdf-studio/"><span className="tool-nav-icon"><FileText size={15} /></span>PDF Studio</a><a className={`tool-nav-item${activeTool === "ocr-studio" ? " active" : ""}`} aria-current={activeTool === "ocr-studio" ? "page" : undefined} href="/ocr-studio/"><span className="tool-nav-icon"><FileText size={15} /></span>OCR Studio</a></div>
      </details>
      <details className="tool-nav-group" open>
        <summary><span><Database size={15} /> Riset &amp; Data</span><ChevronDown className="tool-nav-chevron" size={15} /></summary>
        <div className="tool-nav-items">
          <a className={`tool-nav-item${activeTool === "decision-support" ? " active" : ""}`} aria-current={activeTool === "decision-support" ? "page" : undefined} href="/decision-support">
            <span className="tool-nav-icon"><ChartNoAxesCombined size={15} /></span>Analisis &amp; perbandingan
          </a>
          <a className={`tool-nav-item${activeTool === "scraping" ? " active" : ""}`} aria-current={activeTool === "scraping" ? "page" : undefined} href="/scraping">
            <span className="tool-nav-icon"><Database size={15} /></span>Scraping ulasan Shopee
          </a>
        </div>
      </details>
    </nav>
  );
}
