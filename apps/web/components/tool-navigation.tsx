import {
  ArrowDownToLine,
  AudioLines,
  ChartNoAxesCombined,
  ChevronDown,
  Clapperboard,
  Database,
  FilePenLine,
  FileSearch,
  FileStack,
  FileText,
  Film,
  ImagePlus,
  Mic,
  PenTool,
  Presentation,
  ScanLine,
  Scissors,
} from "lucide-react";

export type MediaTool = "video" | "photo" | "transcription" | "download";
export type ActiveToolId =
  | MediaTool
  | "decision-support"
  | "scraping"
  | "image-studio"
  | "pdf-studio"
  | "pdf-editor"
  | "ocr-studio"
  | "audio-studio"
  | "video-studio"
  | "document-scan"
  | "presentation";

type NavItem = {
  id: ActiveToolId | "signature";
  label: string;
  href: string;
  icon: typeof Clapperboard;
  mediaTool?: MediaTool;
};

const MEDIA_ITEMS: NavItem[] = [
  { id: "presentation", label: "Studio Presentasi", href: "/presentation-studio/", icon: Presentation },
  { id: "video-studio", label: "Video Studio", href: "/video-studio/", icon: Film },
  { id: "audio-studio", label: "Audio Studio", href: "/audio-studio/", icon: AudioLines },
  { id: "image-studio", label: "Image Studio", href: "/image-studio/", icon: ImagePlus },
  { id: "video", label: "Hapus latar video", href: "/?tool=video", icon: Clapperboard, mediaTool: "video" },
  { id: "photo", label: "Hapus latar foto", href: "/?tool=photo", icon: Scissors, mediaTool: "photo" },
  { id: "transcription", label: "Transkripsi", href: "/?tool=transcription", icon: Mic, mediaTool: "transcription" },
  { id: "download", label: "Unduh media", href: "/?tool=download", icon: ArrowDownToLine, mediaTool: "download" },
];

const DOCUMENT_ITEMS: NavItem[] = [
  { id: "pdf-studio", label: "PDF Studio", href: "/pdf-studio/", icon: FileStack },
  { id: "pdf-editor", label: "Isi & tanda tangan PDF", href: "/pdf-studio/editor/", icon: FilePenLine },
  { id: "signature", label: "Buat tanda tangan", href: "/pdf-studio/editor/?draw_signature=1#buat-tanda-tangan", icon: PenTool },
  { id: "document-scan", label: "Scan Dokumen", href: "/scan-dokumen/", icon: ScanLine },
  { id: "ocr-studio", label: "OCR Studio", href: "/ocr-studio/", icon: FileSearch },
];

const RESEARCH_ITEMS: NavItem[] = [
  { id: "decision-support", label: "Analisis & perbandingan", href: "/decision-support/", icon: ChartNoAxesCombined },
  { id: "scraping", label: "Scraping ulasan Shopee", href: "/scraping/", icon: Database },
];

const NAV_GROUPS = [
  { id: "media", label: "Produksi Media", icon: Clapperboard, items: MEDIA_ITEMS },
  { id: "document", label: "Dokumen", icon: FileText, items: DOCUMENT_ITEMS },
  { id: "research", label: "Riset & Data", icon: Database, items: RESEARCH_ITEMS },
] as const;

export function ToolNavigation({
  activeTool,
  onSelectTool,
  onNavigate,
  disabled = false,
}: {
  activeTool: ActiveToolId;
  onSelectTool?: (tool: MediaTool) => void;
  onNavigate?: () => void;
  disabled?: boolean;
}) {
  return (
    <nav className="tool-navigation" aria-label="Daftar alat kerja">
      {NAV_GROUPS.map((group) => {
        const GroupIcon = group.icon;
        return (
          <details key={group.id} className="tool-nav-group" open>
            <summary>
              <span className="tool-nav-group-label">
                <GroupIcon size={14} aria-hidden="true" />
                {group.label}
              </span>
              <ChevronDown className="tool-nav-chevron" size={14} aria-hidden="true" />
            </summary>
            <div className="tool-nav-items">
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = activeTool === item.id;
                const inner = (
                  <>
                    <span className="tool-nav-icon" aria-hidden="true">
                      <Icon size={15} />
                    </span>
                    <span className="tool-nav-text">{item.label}</span>
                  </>
                );

                if (item.mediaTool && onSelectTool) {
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`tool-nav-item${active ? " active" : ""}`}
                      aria-current={active ? "page" : undefined}
                      disabled={disabled}
                      onClick={() => {
                        onSelectTool(item.mediaTool!);
                        onNavigate?.();
                      }}
                    >
                      {inner}
                    </button>
                  );
                }

                return (
                  <a
                    key={item.id}
                    className={`tool-nav-item${active ? " active" : ""}`}
                    aria-current={active ? "page" : undefined}
                    href={item.href}
                    onClick={() => onNavigate?.()}
                  >
                    {inner}
                  </a>
                );
              })}
            </div>
          </details>
        );
      })}
    </nav>
  );
}
