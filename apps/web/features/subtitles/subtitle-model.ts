export type Cue = { start: number; end: number; text: string };
export type SubtitleStyle = { font_size: number; background: boolean };
export type SubtitleDocument = { segments: Cue[]; style: SubtitleStyle };
export const DEFAULT_SUBTITLE_STYLE: SubtitleStyle = { font_size: 4, background: true };

export function documentError(document: SubtitleDocument, duration: number): string {
  if (!document.segments.length || document.segments.length > 2000) return "Subtitle harus berisi 1–2.000 bagian.";
  let previous = 0;
  for (const [index, cue] of document.segments.entries()) {
    if (![cue.start, cue.end].every(Number.isFinite) || cue.start < 0 || cue.end > duration || cue.end - cue.start < .039) return `Periksa waktu bagian ${index + 1}: minimal 0,04 detik dan berada di dalam video.`;
    if (cue.start < previous - .0001) return `Waktu bagian ${index + 1} bertumpuk atau tidak berurutan.`;
    if (!cue.text.trim() || cue.text.length > 280 || cue.text.split("\n").length > 3 || /[\u0000-\u0009\u000b-\u001f\u007f-\u009f\u2028\u2029]/u.test(cue.text)) return `Periksa teks bagian ${index + 1}: isi 1–280 karakter, maksimal tiga baris.`;
    previous = cue.end;
  }
  return "";
}

export function activeCue(cues: Cue[], time: number): Cue | undefined {
  return cues.find(cue => cue.start <= time && time < cue.end);
}

export function timeLabel(seconds: number): string {
  if (!Number.isFinite(seconds)) return "—";
  const value = Math.round(seconds * 1000);
  return `${Math.floor(value / 60000).toString().padStart(2, "0")}:${Math.floor(value % 60000 / 1000).toString().padStart(2, "0")}.${(value % 1000).toString().padStart(3, "0")}`;
}
