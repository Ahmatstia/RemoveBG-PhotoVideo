import { API, apiFetch } from "@/local-api";

export async function scanResultFile(id: string, signal: AbortSignal): Promise<File> {
  if (!/^[a-f0-9]{32}$/.test(id)) throw new Error("Identitas hasil scan tidak valid.");
  const status = await apiFetch(API + "/api/jobs/" + id, { signal, cache: "no-store" });
  const job = await status.json().catch(() => ({}));
  if (!status.ok || job.kind !== "document-scan" || job.state !== "completed" || !job.result?.files?.result) throw new Error("PDF hasil scan tidak tersedia. Buka Scan Dokumen atau pilih PDF dari perangkat.");
  if (job.result.output_bytes > 25 * 1048576) throw new Error("PDF scan melebihi 25 MB. Unduh dan kompres di PDF Studio sebelum melanjutkan.");
  const response = await apiFetch(API + "/api/jobs/" + id + "/files/result", { signal, cache: "no-store" });
  if (!response.ok) throw new Error("PDF hasil scan tidak dapat dibuka. Pilih file dari perangkat.");
  if (Number(response.headers.get("Content-Length")) > 25 * 1048576) throw new Error("PDF scan melebihi 25 MB. Unduh dan kompres di PDF Studio sebelum melanjutkan.");
  const blob = await response.blob();
  if (!blob.size || blob.size > 25 * 1048576) throw new Error("PDF scan kosong atau melebihi 25 MB. Unduh dan kompres sebelum melanjutkan.");
  return new File([blob], "dokumen-scan.pdf", { type: "application/pdf" });
}
