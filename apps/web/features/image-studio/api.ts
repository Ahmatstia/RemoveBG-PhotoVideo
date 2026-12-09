import { API, apiFetch } from "@/local-api";
import { MAX_IMAGE_BYTES } from "./image-processing";

export async function loadPhotoResult(jobId: string, signal: AbortSignal) {
  const path = API + "/api/jobs/" + encodeURIComponent(jobId);
  const jobResponse = await apiFetch(path, { cache: "no-store", signal });
  if (!jobResponse.ok) throw new Error("Hasil foto sudah tidak tersedia. Pilih gambar yang pernah diunduh.");
  const job = await jobResponse.json();
  if (job.kind !== "photo" || job.state !== "completed" || !job.result?.files?.result)
    throw new Error("Pekerjaan ini belum memiliki hasil hapus latar foto yang selesai.");
  const response = await apiFetch(path + "/files/result", { cache: "no-store", signal });
  if (!response.ok || !response.body) throw new Error("File hasil foto tidak tersedia. Pilih gambar dari komputer.");
  const reader = response.body.getReader();
  const parts: Uint8Array<ArrayBuffer>[] = [];
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > MAX_IMAGE_BYTES) throw new Error("Hasil foto melebihi batas Image Studio, maksimal 20 MB.");
      parts.push(new Uint8Array(value));
    }
  } finally { await reader.cancel().catch(() => {}); reader.releaseLock(); }
  return new File(parts, job.result.files.result.filename || "hasil-foto.png", { type: "image/png" });
}
