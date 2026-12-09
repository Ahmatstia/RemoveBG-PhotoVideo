import { API, apiFetch } from "@/local-api";

export type PageSize = { width: number; height: number };
export type Uploaded = { id: string; filename: string; preview_url: string; details: { format: "pdf" | "signature"; size: number; pages?: number; page_sizes?: PageSize[]; width?: number; height?: number } };
export type FontConfig = { family: string; font_url: string; advances: Record<string, number>; padding_ratio: number; baseline_ratio: number; line_height_ratio: number };
type Base = { id: string; page: number; x: number; y: number };
export type EditorElement = Base & ({ type: "text"; text: string; font_size: number; color: string } | { type: "signature"; width: number });
export type EditorJob = { id: string; kind: string; state: string; progress: number; message: string; error?: string; result?: { pages: number; elements: number; edited_pages: number[]; preview_page: number; note: string; files: Record<string, { filename: string }> } };
export class ApiError extends Error { constructor(message: string, public status: number) { super(message); } }
export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(API + path, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(typeof data.detail === "string" ? data.detail : "Permintaan editor PDF gagal. Coba lagi.", response.status);
  return data;
}
export function elementBox(element: EditorElement, page: PageSize, signature: Uploaded | null, font: FontConfig) {
  if (element.type === "signature") {
    if (!signature) return { width: .2, height: .1, error: "Pilih PNG tanda tangan." };
    return { width: element.width, height: element.width * page.width * signature.details.height! / signature.details.width! / page.height, error: "" };
  }
  let error = "";
  if (!Number.isFinite(element.font_size) || element.font_size < 6 || element.font_size > 96) error = "Ukuran teks harus 6–96 pt.";
  const size = Math.max(6, Math.min(96, element.font_size || 6));
  const lines = element.text.split("\n");
  if (!element.text.trim() || element.text.length > 500 || lines.length > 10) error = "Teks harus berisi 1–500 karakter dan maksimal 10 baris.";
  const widths = lines.map((line) => Array.from(line).reduce((sum, ch) => {
    const advance = font.advances[String(ch.codePointAt(0))];
    if (advance === undefined) error = "Ada karakter yang belum didukung font editor. Gunakan huruf Latin/Indonesia dan tanda baca umum.";
    return sum + (advance ?? 0);
  }, 0) / 1000 * size);
  return { width: (Math.max(0, ...widths) + 2 * font.padding_ratio * size) / page.width,
    height: lines.length * font.line_height_ratio * size / page.height, error };
}
export function fitElement(element: EditorElement, page: PageSize, signature: Uploaded | null, font: FontConfig): EditorElement {
  const box = elementBox(element, page, signature, font);
  return { ...element, x: Math.max(0, Math.min(Math.max(0, 1 - box.width), element.x)), y: Math.max(0, Math.min(Math.max(0, 1 - box.height), element.y)) };
}
