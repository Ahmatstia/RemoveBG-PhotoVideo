"""Trim and compress SDR videos locally, without altering the original."""
import math
import re
import shutil
import uuid
from pathlib import Path

import av

from removebg.application.service import safe_name
from removebg.config import OUTPUTS, prepare_dirs
from removebg.domain import Cancelled
from removebg.infrastructure.local_media_process import MAX_MEDIA_OUTPUT_BYTES, run_ffmpeg

MAX_VIDEO_STUDIO_BYTES = 500 * 1024**2
MAX_DURATION = 30 * 60
INPUT_OPTIONS = {"protocol_whitelist": "file,pipe", "format_whitelist": "mov,matroska,webm,avi"}
PRESETS = {"small": (28, 1280, 720, 128), "balanced": (23, 1920, 1080, 160), "quality": (20, 1920, 1080, 192)}
FRAMING_RATIOS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}


def inspect_video_studio_upload(path, *, output=False):
    path = Path(path)
    if not 0 < path.stat().st_size <= (MAX_MEDIA_OUTPUT_BYTES if output else MAX_VIDEO_STUDIO_BYTES):
        raise ValueError("Video tidak boleh kosong dan maksimal 500 MB.")
    try:
        with av.open(str(path), options=INPUT_OPTIONS) as container:
            stream = next((s for s in container.streams.video if not s.disposition & s.disposition.attached_pic), None)
            if stream is None:
                raise ValueError("File ini tidak memiliki trek video yang dapat diproses.")
            width, height = stream.codec_context.width, stream.codec_context.height
            if not 2 <= width <= 3840 or not 2 <= height <= 3840 or width * height > 8_294_400:
                raise ValueError("Video maksimal 4K (8,3 MP), 3.840 piksel per sisi, dan minimal 2×2 piksel.")
            duration = float(stream.duration * stream.time_base) if stream.duration is not None and stream.time_base else float(container.duration or 0) / av.time_base
            fps = float(stream.average_rate or stream.base_rate or 0)
            if not math.isfinite(duration) or not .1 <= duration <= MAX_DURATION + (.25 if output else 0):
                raise ValueError("Durasi video harus terbaca, minimal 0,1 detik dan maksimal 30 menit.")
            if not math.isfinite(fps) or not 1 <= fps <= 60.01:
                raise ValueError("Frame rate video harus terbaca dan berada pada 1–60 fps.")
            frame = next(container.decode(stream), None)
            if frame is None:
                raise ValueError("Video tidak berisi frame yang dapat dibaca.")
            if frame.color_trc in {16, 18} or frame.color_primaries == 9:
                raise ValueError("Video HDR/BT.2020 belum didukung. Ekspor salinan SDR terlebih dahulu agar warna tetap sesuai.")
            rotation = frame.rotation % 360
            if rotation not in {0, 90, 180, 270}:
                raise ValueError("Rotasi video harus 0°, 90°, 180° atau 270°.")
            aspect_ratio = stream.sample_aspect_ratio or 1
            sar = float(aspect_ratio)
            if not math.isfinite(sar) or not .25 <= sar <= 4 or width * sar > 3840:
                raise ValueError("Rasio piksel video tidak didukung atau tampilan melebihi 3.840 piksel.")
            display_width, display_height = round(width * sar), height
            if rotation in {90, 270}:
                display_width, display_height = display_height, display_width
            normalized_width, normalized_height = max(2, int(width * aspect_ratio) // 2 * 2), height // 2 * 2
            if rotation in {90, 270}:
                normalized_width, normalized_height = normalized_height, normalized_width
            audio = next(iter(container.streams.audio), None)
            if audio and (not 1 <= audio.codec_context.channels <= 8 or not 8000 <= audio.codec_context.sample_rate <= 192000):
                raise ValueError("Trek audio harus memiliki 1–8 kanal dan sample rate 8–192 kHz.")
            return {"width": display_width, "height": display_height, "duration": duration, "fps": fps,
                    "rotation": rotation, "has_audio": audio is not None, "size": path.stat().st_size,
                    "normalized_width": normalized_width, "normalized_height": normalized_height}
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("Video tidak dapat dibaca. Pilih MP4/MOV/MKV/AVI/WebM yang tidak rusak.") from error


def validate_video_studio_job(payload, item):
    operation, preset = payload.get("operation"), payload.get("preset", "balanced")
    if not isinstance(operation, str) or operation not in {"trim", "compress", "reframe"}:
        raise ValueError("Pilih Potong video, Kompres video, atau Rasio & crop.")
    if not isinstance(preset, str) or preset not in PRESETS:
        raise ValueError("Pilih preset kompresi yang tersedia.")
    duration = item["details"]["duration"]
    start, end = payload.get("start", 0), payload.get("end", duration)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not math.isfinite(v)) for v in (start, end)):
        raise ValueError("Waktu awal dan akhir harus berupa detik yang valid.")
    if not 0 <= start < end <= duration or end - start < max(.1, 1 / item["details"]["fps"]):
        raise ValueError("Rentang harus di dalam sumber dan minimal 0,1 detik atau satu frame (mana yang lebih panjang).")
    if operation != "trim" and (start != 0 or end != duration):
        raise ValueError("Pemilihan rentang waktu hanya tersedia pada Potong video.")
    if operation == "reframe":
        framing_settings(payload)
    return float(start), float(end), preset


def framing_settings(payload):
    ratio, fit = payload.get("ratio"), payload.get("fit")
    if not isinstance(ratio, str) or ratio not in FRAMING_RATIOS or not isinstance(fit, str) or fit not in {"crop", "pad"}:
        raise ValueError("Pilih rasio 9:16/16:9/1:1/4:5 dan mode crop/latar yang tersedia.")
    x, y = payload.get("position_x", 50), payload.get("position_y", 50)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100 for v in (x, y)):
        raise ValueError("Posisi crop harus berupa angka 0–100.")
    background = payload.get("background", "#000000")
    if not isinstance(background, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", background):
        raise ValueError("Warna latar harus berupa warna RGB enam digit, misalnya #000000.")
    return {"ratio": ratio, "fit": fit, "position_x": float(x), "position_y": float(y), "background": background.lower()}


def framing_geometry(details, settings):
    """Integer/even-pixel layout, mirrored by the browser framing preview."""
    sw, sh = details["normalized_width"], details["normalized_height"]
    width, height = FRAMING_RATIOS[settings["ratio"]]
    cw, ch, cx, cy, px, py = sw, sh, 0, 0, 0, 0
    if settings["fit"] == "crop":
        cw = max(2, min(sw, (sh * width // height) // 2 * 2))
        ch = max(2, min(sh, (sw * height // width) // 2 * 2))
        cx = int((sw - cw) * settings["position_x"] / 100) // 2 * 2
        cy = int((sh - ch) * settings["position_y"] / 100) // 2 * 2
        scaled_width, scaled_height = width, height
    else:
        scale = min(width / sw, height / sh)
        scaled_width, scaled_height = max(2, int(sw * scale) // 2 * 2), max(2, int(sh * scale) // 2 * 2)
        px, py = (width - scaled_width) // 4 * 2, (height - scaled_height) // 4 * 2
    return {"source_width": sw, "source_height": sh, "width": width, "height": height,
            "crop_width": cw, "crop_height": ch, "crop_x": cx, "crop_y": cy,
            "scaled_width": scaled_width, "scaled_height": scaled_height, "pad_x": px, "pad_y": py}


def _encode(item, target, operation, preset, start, duration, cancel, progress, framing=None):
    command = []
    for key, value in INPUT_OPTIONS.items():
        command.extend(["-" + key, value])
    # Square pixels, even dimensions and FFmpeg autorotation preserve phone-video orientation.
    filters = ["scale='max(2,trunc(iw*sar/2)*2)':'max(2,trunc(ih/2)*2)'", "setsar=1"]
    crf, long_side, short_side, audio_rate = PRESETS[preset] if operation == "compress" else (18, 0, 0, 192)
    if operation == "compress":
        filters.append(f"scale='if(gte(iw,ih),min(iw,{long_side}),min(iw,{short_side}))':'if(gte(iw,ih),min(ih,{short_side}),min(ih,{long_side}))':force_original_aspect_ratio=decrease:force_divisible_by=2")
        filters.append("setsar=1")
    if framing:
        # Normalize before rotating, then crop before scaling to keep intermediate frames bounded.
        command.extend(["-noautorotate", "-display_rotation:V:0", "0"])
        rotation = item["details"]["rotation"]
        geo = framing_geometry(item["details"], framing)
        nw, nh = geo["source_width"], geo["source_height"]
        if rotation in {90, 270}:
            nw, nh = nh, nw
        filters = [f"scale={nw}:{nh}", "setsar=1", *{0: [], 90: ["transpose=cclock"], 180: ["hflip", "vflip"], 270: ["transpose=clock"]}[rotation]]
        if framing["fit"] == "crop":
            filters.append(f"crop={geo['crop_width']}:{geo['crop_height']}:{geo['crop_x']}:{geo['crop_y']}:exact=1")
        filters.append(f"scale={geo['scaled_width']}:{geo['scaled_height']}")
        if framing["fit"] == "pad":
            filters.append(f"pad={geo['width']}:{geo['height']}:{geo['pad_x']}:{geo['pad_y']}:color=0x{framing['background'][1:]}")
        filters.append("setsar=1")
    command.extend(["-i", str(item["path"]), "-ss", str(start), "-t", str(duration), "-map", "0:V:0", "-map", "0:a:0?",
                    "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1", "-vf", ",".join(filters),
                    "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p", "-threads", "2",
                    "-c:a", "aac", "-b:a", f"{audio_rate}k", "-ac", "2", "-ar", "48000", "-movflags", "+faststart"])
    run_ffmpeg(command, target, duration, cancel, progress, "video")


def run_video_studio(item, payload, cancel, progress):
    start, end, preset = validate_video_studio_job(payload, item)
    framing = framing_settings(payload) if payload["operation"] == "reframe" else None
    if cancel.is_set():
        raise Cancelled("Pemrosesan video dibatalkan.")
    prepare_dirs()
    if shutil.disk_usage(OUTPUTS).free < MAX_MEDIA_OUTPUT_BYTES + 256 * 1024**2:
        raise ValueError("Sediakan minimal 1,25 GB ruang disk kosong untuk hasil dan cadangan.")
    folder = OUTPUTS / ("video-studio-" + uuid.uuid4().hex)
    folder.mkdir()
    try:
        target = folder / (safe_name(Path(item["filename"]).stem, "video") + "-hasil.mp4")
        if framing:
            _encode(item, target, payload["operation"], preset, start, end - start, cancel, progress, framing)
        else:
            _encode(item, target, payload["operation"], preset, start, end - start, cancel, progress)
        progress(.95, "Memeriksa hasil video…")
        details = inspect_video_studio_upload(target, output=True)
        if abs(details["duration"] - (end - start)) > max(.15, 2 / item["details"]["fps"]):
            raise ValueError("Durasi hasil tidak sesuai pilihan. Sumber mungkin terpotong atau rusak; hasil tidak disimpan.")
        if details["has_audio"] != item["details"]["has_audio"]:
            raise ValueError("Trek audio hasil tidak sesuai sumber; hasil tidak disimpan.")
        geometry = framing_geometry(item["details"], framing) if framing else None
        if geometry and ((details["width"], details["height"]) != (geometry["width"], geometry["height"]) or details["rotation"] != 0):
            raise ValueError("Rasio/orientasi hasil tidak sesuai pilihan; hasil tidak disimpan.")
        if cancel.is_set():
            raise Cancelled("Pemrosesan video dibatalkan.")
        input_bytes, output_bytes = item["details"]["size"], target.stat().st_size
        return {"path": target, "operation": payload["operation"], "preset": preset, "source_name": item["filename"],
                "start": start, "end": end, "source_duration": item["details"]["duration"], **details,
                "input_bytes": input_bytes, "output_bytes": output_bytes, "saved_percent": (1 - output_bytes / input_bytes) * 100,
                "framing": framing, "framing_geometry": geometry,
                "note": "MP4 H.264/AAC, maksimal stereo 48 kHz; trek video/audio pertama, tanpa transparansi/subtitle/metadata sumber. Enkode ulang tidak meningkatkan kualitas sumber. Potongan mengikuti presisi frame."}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
