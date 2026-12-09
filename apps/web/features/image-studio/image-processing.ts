export const MAX_IMAGE_BYTES = 20 * 1024 * 1024;
export const MAX_IMAGE_PIXELS = 20_000_000;
export const MAX_IMAGE_EDGE = 8192;
export type ImageFormat = "image/png" | "image/jpeg" | "image/webp";
export const FORMATS = { "image/png": "PNG", "image/jpeg": "JPG", "image/webp": "WebP" } as const;

export function validateDimensions(width: number, height: number) {
  if (!Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1)
    throw new Error("Lebar dan tinggi harus berupa bilangan bulat minimal 1 piksel.");
  if (width > MAX_IMAGE_EDGE || height > MAX_IMAGE_EDGE || width * height > MAX_IMAGE_PIXELS)
    throw new Error("Gambar maksimal 20 megapiksel dan 8.192 piksel pada setiap sisi.");
}

// Check encoded dimensions before asking the browser to allocate a decoded image.
export function inspectImage(buffer: ArrayBuffer): ImageFormat {
  const data = new DataView(buffer);
  const bytes = new Uint8Array(buffer);
  const text = (offset: number, length: number) => String.fromCharCode(...bytes.subarray(offset, offset + length));
  const bad = () => { throw new Error("Isi gambar rusak atau formatnya tidak didukung. Gunakan PNG, JPG, atau WebP."); };
  const animation = () => { throw new Error("Gambar animasi belum didukung. Pilih PNG atau WebP yang tidak beranimasi."); };
  if (bytes.length < 12) return bad();
  if (bytes[0] === 137 && text(1, 7) === "PNG\r\n\x1a\n") {
    if (bytes.length < 33 || text(12, 4) !== "IHDR" || data.getUint32(8) !== 13) return bad();
    validateDimensions(data.getUint32(16), data.getUint32(20));
    for (let offset = 8; offset + 12 <= bytes.length;) {
      const size = data.getUint32(offset);
      if (offset + size + 12 > bytes.length) return bad();
      const kind = text(offset + 4, 4);
      if (kind === "acTL") return animation();
      if (kind === "IEND") return "image/png";
      offset += size + 12;
    }
    return bad();
  }
  if (bytes[0] === 255 && bytes[1] === 216) {
    let dimensions = false;
    for (let offset = 2; offset < bytes.length;) {
      if (bytes[offset++] !== 255) return bad();
      while (bytes[offset] === 255) offset++;
      const marker = bytes[offset++];
      if (marker === 218 || marker === 217) return dimensions ? "image/jpeg" : bad();
      if (marker === 1 || (marker >= 208 && marker <= 215)) continue;
      if (offset + 2 > bytes.length) return bad();
      const size = data.getUint16(offset);
      if (size < 2 || offset + size > bytes.length) return bad();
      if ([192, 193, 194, 195, 197, 198, 199, 201, 202, 203, 205, 206, 207].includes(marker)) {
        if (size < 8) return bad();
        validateDimensions(data.getUint16(offset + 5), data.getUint16(offset + 3));
        dimensions = true;
      }
      offset += size;
    }
    return bad();
  }
  if (text(0, 4) === "RIFF" && text(8, 4) === "WEBP") {
    const end = data.getUint32(4, true) + 8;
    if (end !== bytes.length) return bad();
    let dimensions = false;
    const uint24 = (at: number) => bytes[at] + bytes[at + 1] * 256 + bytes[at + 2] * 65536;
    for (let offset = 12; offset + 8 <= end;) {
      const size = data.getUint32(offset + 4, true);
      const start = offset + 8;
      if (start + size > end) return bad();
      const kind = text(offset, 4);
      if (kind === "ANIM" || kind === "ANMF") return animation();
      if (kind === "VP8X") {
        if (size !== 10) return bad();
        if (bytes[start] & 2) return animation();
        validateDimensions(uint24(start + 4) + 1, uint24(start + 7) + 1);
      } else if (kind === "VP8L") {
        if (size < 5 || bytes[start] !== 47) return bad();
        const bits = data.getUint32(start + 1, true);
        validateDimensions((bits & 16383) + 1, ((bits >>> 14) & 16383) + 1);
        dimensions = true;
      } else if (kind === "VP8 ") {
        if (size < 10 || text(start + 3, 3) !== "\x9d\x01\x2a") return bad();
        validateDimensions(data.getUint16(start + 6, true) & 16383, data.getUint16(start + 8, true) & 16383);
        dimensions = true;
      }
      offset = start + size + (size % 2);
    }
    return dimensions ? "image/webp" : bad();
  }
  return bad();
}

export async function decodeImage(file: File) {
  if (!file.size) throw new Error("File gambar kosong. Pilih file lain.");
  if (file.size > MAX_IMAGE_BYTES) throw new Error("Ukuran gambar maksimal 20 MB.");
  const mime = inspectImage(await file.arrayBuffer());
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(new Blob([file], { type: mime }), { imageOrientation: "from-image" });
  } catch {
    throw new Error("Gambar tidak dapat dibaca. File mungkin rusak atau tidak didukung browser ini.");
  }
  try { validateDimensions(bitmap.width, bitmap.height); }
  catch (error) { bitmap.close(); throw error; }
  return { bitmap, mime };
}

export async function renderImage(bitmap: ImageBitmap, width: number, height: number, format: ImageFormat, quality: number, background: string) {
  validateDimensions(width, height);
  if (!Object.hasOwn(FORMATS, format) || !Number.isFinite(quality) || quality < 1 || quality > 100 || !/^#[0-9a-f]{6}$/i.test(background))
    throw new Error("Pengaturan ekspor tidak valid. Periksa format, kualitas, dan warna latar.");
  const canvas = document.createElement("canvas");
  try {
    canvas.width = width; canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Browser tidak dapat menyiapkan editor gambar. Coba ukuran lebih kecil atau browser lain.");
    if (format === "image/jpeg") { context.fillStyle = background; context.fillRect(0, 0, width, height); }
    context.imageSmoothingEnabled = true;
    context.imageSmoothingQuality = "high";
    context.drawImage(bitmap, 0, 0, width, height);
    const blob = await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob((value) => value ? resolve(value) : reject(new Error("Ekspor gagal. Coba ukuran gambar lebih kecil.")), format, quality / 100);
    });
    if (blob.type !== format) throw new Error("Browser ini tidak mendukung ekspor " + FORMATS[format] + ". Pilih format lain.");
    return blob;
  } finally { canvas.width = 0; canvas.height = 0; }
}

export async function renderImageToTarget(bitmap: ImageBitmap, targetKB: number, background: string,
  cancelled: () => boolean, progress: (message: string) => void) {
  if (!Number.isInteger(targetKB) || targetKB < 1 || targetKB > 20000)
    throw new Error("Masukkan batas ukuran berupa bilangan bulat 1–20.000 KB.");
  const targetBytes = targetKB * 1000;
  let scale = 1, width = bitmap.width, height = bitmap.height;
  function check() { if (cancelled()) throw new DOMException("Pemrosesan dibatalkan.", "AbortError"); }
  async function encode(quality: number) {
    check(); progress(`Menyesuaikan foto ${width} × ${height} px…`);
    const blob = await renderImage(bitmap, width, height, "image/jpeg", quality, background);
    check();
    if (!blob.size) throw new Error("Hasil gambar kosong. Coba file atau browser lain.");
    return blob;
  }
  for (let attempt = 0; attempt < 12; attempt++) {
    const high = await encode(92);
    if (high.size <= targetBytes) return { blob: high, width, height, quality: 92, targetBytes };
    let best = await encode(65), bestQuality = 65;
    if (best.size <= targetBytes) {
      let low = 66, highQuality = 91;
      while (low <= highQuality) {
        const middle = Math.floor((low + highQuality) / 2);
        const candidate = await encode(middle);
        if (candidate.size <= targetBytes) { best = candidate; bestQuality = middle; low = middle + 1; }
        else highQuality = middle - 1;
      }
      return { blob: best, width, height, quality: bestQuality, targetBytes };
    }
    scale *= Math.min(.85, Math.sqrt(targetBytes / best.size) * .95);
    const nextWidth = Math.max(1, Math.round(bitmap.width * scale));
    const nextHeight = Math.max(1, Math.round(bitmap.height * scale));
    if (nextWidth === width && nextHeight === height) break;
    width = nextWidth; height = nextHeight;
  }
  throw new Error("Target ukuran belum tercapai. Naikkan batas KB atau pilih foto lain; hasil yang melebihi batas tidak disediakan.");
}

export function outputName(name: string, format: ImageFormat) {
  const stem = name.replace(/\.[^.]*$/, "").replace(/[<>:"/\\|?*\x00-\x1f]/g, "-").replace(/[. ]+$/, "").slice(0, 100) || "gambar";
  return stem + "-mytools." + ({ "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp" } as const)[format];
}

export function fileSize(bytes: number) {
  return bytes >= 1048576 ? (bytes / 1048576).toFixed(2) + " MB" : (bytes / 1024).toFixed(1) + " KB";
}
