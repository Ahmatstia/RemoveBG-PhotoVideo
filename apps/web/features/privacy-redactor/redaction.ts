import { validateDimensions } from "../image-studio/image-processing";

export type RedactionRect = { x: number; y: number; width: number; height: number };
export const MAX_REDACTIONS = 200;
export function pixelRect(x1: number, y1: number, x2: number, y2: number, width: number, height: number): RedactionRect | null {
  validateDimensions(width, height);
  if (![x1, y1, x2, y2].every(Number.isFinite)) return null;
  const left = Math.max(0, Math.floor(Math.min(x1, x2))), top = Math.max(0, Math.floor(Math.min(y1, y2)));
  const right = Math.min(width, Math.ceil(Math.max(x1, x2))), bottom = Math.min(height, Math.ceil(Math.max(y1, y2)));
  return right > left && bottom > top ? { x: left, y: top, width: right - left, height: bottom - top } : null;
}
export function paintRedactions(canvas: HTMLCanvasElement, bitmap: ImageBitmap, rectangles: readonly RedactionRect[]) {
  validateDimensions(bitmap.width, bitmap.height);
  if (rectangles.length > MAX_REDACTIONS) throw new Error(`Maksimal ${MAX_REDACTIONS} area sensor.`);
  for (const r of rectangles) {
    if (![r.x, r.y, r.width, r.height].every(Number.isInteger) || r.x < 0 || r.y < 0 || r.width < 1 || r.height < 1 || r.x + r.width > bitmap.width || r.y + r.height > bitmap.height)
      throw new Error("Area sensor tidak valid. Tandai ulang bagian gambar.");
  }
  canvas.width = bitmap.width; canvas.height = bitmap.height;
  const ctx = canvas.getContext("2d", { alpha: false });
  if (!ctx) throw new Error("Browser tidak dapat menyiapkan gambar. Coba gambar lebih kecil.");
  ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bitmap, 0, 0);
  ctx.fillStyle = "#000000";
  // Integer bounds cover every touched source pixel, without a transparent/antialiased edge.
  for (const r of rectangles) ctx.fillRect(r.x, r.y, r.width, r.height);
}
export async function exportRedacted(bitmap: ImageBitmap, rectangles: readonly RedactionRect[]): Promise<Blob> {
  if (!rectangles.length) throw new Error("Tandai minimal satu area sebelum membuat hasil.");
  const canvas = document.createElement("canvas");
  try {
    paintRedactions(canvas, bitmap, rectangles);
    const blob = await new Promise<Blob>((resolve, reject) => canvas.toBlob(value => value ? resolve(value) : reject(new Error("Ekspor PNG gagal. Draf tetap tersedia; coba lagi.")), "image/png"));
    if (!blob.size || blob.type !== "image/png") throw new Error("Browser tidak menghasilkan PNG yang valid.");
    canvas.width = 0; canvas.height = 0;
    // Verify the actual encoded file, not only the preview canvas.
    const decoded = await createImageBitmap(blob);
    try {
      if (decoded.width !== bitmap.width || decoded.height !== bitmap.height) throw new Error("Dimensi hasil berubah. Unduhan diblokir.");
      const check = document.createElement("canvas"), mask = document.createElement("canvas");
      try {
        check.width = mask.width = decoded.width; check.height = mask.height = Math.min(64, decoded.height);
        const ctx = check.getContext("2d", { willReadFrequently: true });
        const expected = mask.getContext("2d", { alpha: false, willReadFrequently: true });
        if (!ctx || !expected) throw new Error("Hasil belum dapat diverifikasi.");
        // Verify the union once in strips: overlapping/full-image masks cannot multiply pixel work.
        for (let y = 0; y < decoded.height; y += 64) {
          const height = Math.min(64, decoded.height - y);
          const active = rectangles.filter(r => r.y < y + height && r.y + r.height > y);
          if (!active.length) continue;
          expected.fillStyle = "white"; expected.fillRect(0, 0, mask.width, mask.height);
          expected.fillStyle = "black";
          for (const r of active) expected.fillRect(r.x, r.y - y, r.width, r.height);
          ctx.clearRect(0, 0, check.width, check.height);
          ctx.drawImage(decoded, 0, y, decoded.width, height, 0, 0, decoded.width, height);
          const pixels = ctx.getImageData(0, 0, check.width, height).data;
          const covered = expected.getImageData(0, 0, mask.width, height).data;
          for (let i = 0; i < pixels.length; i += 4) {
            if (covered[i] === 0 && (pixels[i] !== 0 || pixels[i + 1] !== 0 || pixels[i + 2] !== 0 || pixels[i + 3] !== 255))
              throw new Error("Sensor hasil tidak menutup penuh. Unduhan diblokir; coba lagi.");
          }
        }
      } finally { check.width = mask.width = 0; check.height = mask.height = 0; }
    } finally { decoded.close(); }
    return blob;
  } finally { canvas.width = 0; canvas.height = 0; }
}
