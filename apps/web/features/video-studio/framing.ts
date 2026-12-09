export const FRAMING_RATIOS = { "9:16": [1080, 1920], "16:9": [1920, 1080], "1:1": [1080, 1080], "4:5": [1080, 1350] } as const;
export type FramingSettings = { ratio: keyof typeof FRAMING_RATIOS; fit: "crop" | "pad"; position_x: number; position_y: number; background: string };
export const DEFAULT_FRAMING: FramingSettings = { ratio: "9:16", fit: "crop", position_x: 50, position_y: 50, background: "#000000" };
export type FramingSource = { normalized_width: number; normalized_height: number; duration: number };

// Match the server's even-pixel crop/padding so the preview shows the exported region.
export function framingGeometry(source: FramingSource, settings: FramingSettings) {
  const sw = source.normalized_width, sh = source.normalized_height;
  const [width, height] = FRAMING_RATIOS[settings.ratio];
  let cw = sw, ch = sh, cx = 0, cy = 0, px = 0, py = 0, scaledWidth = width as number, scaledHeight = height as number;
  if (settings.fit === "crop") {
    cw = Math.max(2, Math.min(sw, Math.floor(Math.floor(sh * width / height) / 2) * 2));
    ch = Math.max(2, Math.min(sh, Math.floor(Math.floor(sw * height / width) / 2) * 2));
    cx = Math.floor(Math.floor((sw - cw) * settings.position_x / 100) / 2) * 2;
    cy = Math.floor(Math.floor((sh - ch) * settings.position_y / 100) / 2) * 2;
  } else {
    const scale = Math.min(width / sw, height / sh);
    scaledWidth = Math.max(2, Math.floor(Math.floor(sw * scale) / 2) * 2);
    scaledHeight = Math.max(2, Math.floor(Math.floor(sh * scale) / 2) * 2);
    px = Math.floor((width - scaledWidth) / 4) * 2;
    py = Math.floor((height - scaledHeight) / 4) * 2;
  }
  return { source_width: sw, source_height: sh, width, height, crop_width: cw, crop_height: ch,
    crop_x: cx, crop_y: cy, scaled_width: scaledWidth, scaled_height: scaledHeight, pad_x: px, pad_y: py };
}
