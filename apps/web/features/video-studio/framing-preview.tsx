"use client";

import { Pause, Play } from "lucide-react";
import { type CSSProperties, type PointerEvent, type ReactNode, type RefObject, useEffect, useRef, useState } from "react";
import { type FramingSettings, type FramingSource, framingGeometry } from "./framing";

export function FramingPreview({ source, settings, onChange, videoRef, disabled, onError, children }: {
  source: FramingSource; settings: FramingSettings; onChange: (settings: FramingSettings) => void;
  videoRef: RefObject<HTMLVideoElement | null>; disabled: boolean; onError: (message: string) => void; children: ReactNode;
}) {
  const geo = framingGeometry(source, settings);
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef<{ id: number; clientX: number; clientY: number; x: number; y: number } | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    const update = () => { setPlaying(!video.paused); setCurrentTime(video.currentTime); setReady(video.readyState >= 1); };
    const events = ["play", "pause", "timeupdate", "loadedmetadata", "ended", "error"];
    events.forEach((event) => video.addEventListener(event, update)); update();
    return () => { events.forEach((event) => video.removeEventListener(event, update)); };
  }, [videoRef, source]);
  useEffect(() => { drag.current = null; }, [settings.ratio, settings.fit, disabled]);

  function changePosition(x: number, y: number) {
    videoRef.current?.pause();
    onChange({ ...settings, position_x: Math.max(0, Math.min(100, x)), position_y: Math.max(0, Math.min(100, y)) });
  }
  function pointerDown(event: PointerEvent<HTMLButtonElement>) {
    if (disabled || event.button !== 0) return;
    videoRef.current?.pause(); event.preventDefault(); event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { id: event.pointerId, clientX: event.clientX, clientY: event.clientY, x: settings.position_x, y: settings.position_y };
  }
  function pointerMove(event: PointerEvent<HTMLButtonElement>) {
    const active = drag.current, bounds = box.current?.getBoundingClientRect();
    if (!active || active.id !== event.pointerId || !bounds || disabled) return;
    const overflowX = (geo.source_width - geo.crop_width) / geo.crop_width * bounds.width;
    const overflowY = (geo.source_height - geo.crop_height) / geo.crop_height * bounds.height;
    changePosition(overflowX ? active.x - (event.clientX - active.clientX) / overflowX * 100 : active.x,
      overflowY ? active.y - (event.clientY - active.clientY) / overflowY * 100 : active.y);
  }
  async function togglePlayback() {
    const video = videoRef.current;
    if (!video) return;
    if (!video.paused) { video.pause(); return; }
    try { await video.play(); } catch { onError("Pratinjau belum bisa diputar. Periksa dukungan format sumber di browser ini."); }
  }
  const crop = settings.fit === "crop";
  const style = {
    width: `min(100%, ${440 * geo.width / geo.height}px)`, aspectRatio: `${geo.width}/${geo.height}`, background: settings.background,
    "--frame-width": `${(crop ? geo.source_width / geo.crop_width : geo.scaled_width / geo.width) * 100}%`,
    "--frame-height": `${(crop ? geo.source_height / geo.crop_height : geo.scaled_height / geo.height) * 100}%`,
    "--frame-left": `${(crop ? -geo.crop_x / geo.crop_width : geo.pad_x / geo.width) * 100}%`,
    "--frame-top": `${(crop ? -geo.crop_y / geo.crop_height : geo.pad_y / geo.height) * 100}%`,
  } as CSSProperties;

  return <div className="vs-framing">
    <div ref={box} className="vs-frame-viewport" style={style} data-geometry={JSON.stringify(geo)} aria-label="Pratinjau rasio video">
      {children}
      {crop && <button type="button" className="vs-crop-drag" aria-label="Geser crop; gunakan tombol panah untuk mengatur posisi" disabled={disabled}
        onPointerDown={pointerDown} onPointerMove={pointerMove} onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }} onLostPointerCapture={() => { drag.current = null; }}
        onKeyDown={(event) => {
          const step = event.shiftKey ? 10 : 1;
          const moves: Record<string, [number, number]> = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
          if (event.key === "Home") { event.preventDefault(); changePosition(50, 50); }
          else if (moves[event.key]) { event.preventDefault(); const [dx, dy] = moves[event.key]; changePosition(settings.position_x + dx, settings.position_y + dy); }
        }}><span className="vs-crop-guide" aria-hidden="true" /></button>}
    </div>
    <div className="vs-frame-playback"><button type="button" className="secondary-button" disabled={disabled || !ready} onClick={() => void togglePlayback()}>{playing ? <Pause size={14} /> : <Play size={14} />}{playing ? "Jeda sumber" : "Putar sumber"}</button><label><span>Posisi video (detik)</span><input type="range" aria-label="Posisi video rasio" min="0" max={source.duration} step="0.01" value={Math.min(source.duration, currentTime)} disabled={disabled || !ready} onChange={(event) => { const video = videoRef.current; if (video) { video.pause(); video.currentTime = Number(event.target.value); setCurrentTime(video.currentTime); } }} /></label><output>{currentTime.toFixed(2)} dtk</output></div>
    <small>{crop ? "Seret gambar untuk menggeser crop, gunakan tombol panah, atau atur penggeser posisi. Garis bantu tidak ikut diekspor." : "Seluruh gambar terlihat. Area kosong memakai warna latar pilihanmu."}</small>
  </div>;
}
