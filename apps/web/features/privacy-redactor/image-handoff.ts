import { MAX_IMAGE_BYTES } from "../image-studio/image-processing";

// Transfer stays between two same-origin tabs; no URL payload, upload or persistent storage.
export function openRedactionImage(blob: Blob) {
  if (!blob.size || blob.size > MAX_IMAGE_BYTES) throw new Error("Gambar sensor harus berukuran 1 byte–20 MB. Pilih gambar lebih kecil.");
  const id = crypto.randomUUID();
  const child = window.open(`/sensor-data-pribadi/#import=${id}`, "_blank");
  if (!child) throw new Error("Tab sensor diblokir browser. Izinkan pop-up untuk MyTools, lalu coba lagi.");
  const cleanup = () => { window.removeEventListener("message", receive); clearTimeout(timer); };
  const receive = (event: MessageEvent) => {
    if (event.origin !== window.location.origin || event.source !== child || event.data?.type !== "mytools-redaction-ready" || event.data.id !== id) return;
    child.postMessage({ type: "mytools-redaction-image", id, blob }, window.location.origin);
    cleanup();
  };
  const timer = window.setTimeout(cleanup, 60000);
  window.addEventListener("message", receive);
}
