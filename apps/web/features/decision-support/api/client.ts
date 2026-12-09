import type { Annotation, AnnotationQueue, Category, ImportPreview, ModelStatus, Product, ProductDetail, SentimentReport } from "../types";

import { API, apiFetch } from "@/local-api";
const ROOT = "/api/v1/decision-support";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(API + ROOT + path, init);
  const value = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(value.detail || "Permintaan gagal.");
  return value as T;
}

export type ProductIdentity = { category: string; brand: string; model: string };

function upload(file: File, identity: ProductIdentity) {
  const form = new FormData();
  form.append("file", file);
  for (const [key, value] of Object.entries(identity)) form.append(key, value);
  return form;
}

export const listCategories = () => request<{ categories: Category[] }>("/categories", { cache: "no-store" });
export const listProducts = (category: string, search: string, offset: number) =>
  request<{ products: Product[]; total: number; has_more: boolean }>(`/products?${new URLSearchParams({ category, search, offset: String(offset) })}`, { cache: "no-store" });

export const getProduct = (id: number) => request<ProductDetail>(`/products/${id}`, { cache: "no-store" });
export const getModelStatus = (category?: string) => request<ModelStatus>("/model" + (category ? "?" + new URLSearchParams({ category }) : ""));

export const previewImport = (file: File, identity: ProductIdentity) =>
  request<ImportPreview>("/imports/preview", { method: "POST", body: upload(file, identity) });

export const commitImport = (file: File, identity: ProductIdentity) =>
  request<ImportPreview & { products_added: number; reviews_added: number; prices_added: number }>("/imports", { method: "POST", body: upload(file, identity) });

export async function loadShopeeCsv(jobId: string, signal: AbortSignal) {
  const path = `/api/jobs/${encodeURIComponent(jobId)}`;
  const response = await apiFetch(API + path, { cache: "no-store", signal });
  if (!response.ok) throw new Error("Hasil Shopee sudah tidak tersedia. Pilih CSV yang pernah diunduh.");
  const job = await response.json();
  if (job.kind !== "scraping" || !["completed", "partial"].includes(job.state) || !job.result?.files?.csv) {
    throw new Error("Pekerjaan ini belum memiliki hasil CSV Shopee yang selesai.");
  }
  const csv = await apiFetch(API + path + "/files/csv", { cache: "no-store", signal });
  if (!csv.ok) throw new Error("CSV hasil Shopee sudah tidak tersedia. Pilih CSV dari komputer.");
  const blob = await csv.blob();
  if (blob.size > 20 * 1024 * 1024) throw new Error("Ukuran CSV maksimal 20 MB.");
  return new File([blob], job.result.files.csv.filename, { type: "text/csv" });
}

export const analyzeReviews = (category: string) =>
  request<{ reviews_analyzed: number; aspect_predictions: number }>("/analyze?" + new URLSearchParams({ category }), { method: "POST" });

export const getAnnotationQueue = (category: string, offset: number, includeReviewed: boolean) =>
  request<AnnotationQueue>("/annotations?" + new URLSearchParams({
    category, offset: String(offset), include_reviewed: String(includeReviewed),
  }), { cache: "no-store" });

export const saveAnnotation = (id: number, annotations: Annotation[]) =>
  request("/reviews/" + id + "/annotations", {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirmed: true, annotations }),
  });

export const saveCategoryAspects = (category: string, aspects: Record<string, string>) =>
  request("/categories/" + encodeURIComponent(category) + "/aspects", {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ aspects }),
  });

export const annotationExportUrl = API + ROOT + "/annotations/export";

export const getSentimentReport = (id: number) =>
  request<SentimentReport>("/products/" + id + "/sentiment", { cache: "no-store" });
export const analyzeProductSentiment = (id: number) =>
  request<SentimentReport>("/products/" + id + "/sentiment", { method: "POST" });
export const sentimentExportUrl = (id: number) => API + ROOT + "/products/" + id + "/sentiment/export";
