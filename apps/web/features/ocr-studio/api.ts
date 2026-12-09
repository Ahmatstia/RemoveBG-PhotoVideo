import { API, apiFetch } from "@/local-api";

export type OcrPage = { page: number; text: string; width: number; height: number; preview_key: string; blocks: { text: string; confidence: number }[] };
export type OcrDocument = { pages: OcrPage[]; language: "id" | "en"; engine: string; source_name: string };
export type OcrUpload = { id: string; filename: string; preview_url: string; details: { pages: number; format: string; size: number } };
export type OcrJob = { id: string; kind: string; state: string; progress: number; message: string; error?: string; result?: { pages: number; characters: number; text_pages: number; language: "id" | "en"; note: string; engine: string; files: Record<string, { filename: string }> } };

export class ApiError extends Error { constructor(message: string, public status: number) { super(message); } }
export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(API + path, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(typeof data.detail === "string" ? data.detail : "Permintaan OCR gagal. Coba lagi.", response.status);
  return data;
}

export async function loadOcrDocument(id: string, signal: AbortSignal) {
  const [data, saved] = await Promise.all([
    request<OcrDocument>("/api/jobs/" + id + "/files/json", { signal, cache: "no-store" }),
    request<{ texts: string[] | null }>("/api/jobs/" + id + "/ocr-corrections", { signal, cache: "no-store" }),
  ]);
  if (!data || !Array.isArray(data.pages) || !data.pages.length || data.pages.length > 20 || !data.pages.every((page) =>
    Number.isInteger(page.page) && page.page > 0 && typeof page.text === "string" && typeof page.preview_key === "string" && /^page_[0-9]+$/.test(page.preview_key)))
    throw new Error("Data hasil OCR tidak valid. Buka kembali pekerjaan atau ulangi OCR.");
  if (saved.texts !== null && (!Array.isArray(saved.texts) || saved.texts.length !== data.pages.length || !saved.texts.every((text) => typeof text === "string")))
    throw new Error("Koreksi tersimpan tidak sesuai dengan dokumen. Teks asli tetap tersedia untuk diunduh.");
  return { data, texts: saved.texts ?? data.pages.map((page) => page.text), hasSaved: saved.texts !== null };
}
