"""Local speech subtitles, editable timed text, and bounded libass MP4 export."""
import json
import math
import os
import shutil
import subprocess
import textwrap
import unicodedata
import uuid
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
import av

from removebg.application.service import safe_name
from removebg.application.video_studio import INPUT_OPTIONS, inspect_video_studio_upload
from removebg.config import OUTPUTS, prepare_dirs
from removebg.domain import Cancelled
from removebg.infrastructure.local_media_process import MAX_MEDIA_OUTPUT_BYTES, run_ffmpeg

MAX_SEGMENTS = 2000
DEFAULT_STYLE = {"font_size": 4, "background": True}


def inspect_subtitle_upload(path):
    details = inspect_video_studio_upload(path)
    with av.open(str(path), options=INPUT_OPTIONS) as container:
        video = next(stream for stream in container.streams.video if not stream.disposition & stream.disposition.attached_pic)
        frame = next(container.decode(video))
        start = float(frame.pts * frame.time_base) if frame.pts is not None and frame.time_base else 0
        container_start = float(container.start_time or 0) / av.time_base
        if not math.isfinite(start) or abs(start) > .05 or abs(container_start) > .05:
            raise ValueError("Timeline video tidak dimulai dari nol. Buat salinan melalui Potong video (awal 0), lalu gunakan salinan itu agar subtitle tetap sinkron.")
    return details


def language_name(value):
    from transformers.models.whisper.tokenization_whisper import LANGUAGES
    if not isinstance(value, str):
        raise ValueError("Pilih bahasa ucapan yang tersedia atau Auto.")
    clean = value.strip().lower()
    if clean in {"auto", "otomatis"}:
        return "Auto"
    name = LANGUAGES.get(clean, clean)
    if name not in LANGUAGES.values():
        raise ValueError("Bahasa ucapan tidak didukung. Pilih dari daftar atau Auto.")
    return name


def subtitle_font():
    candidates = [(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/arial.ttf", "Arial"),
                  (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), "DejaVu Sans")]
    for path, family in candidates:
        if path.is_file():
            return path, family
    raise ValueError("Font subtitle belum tersedia. Pasang Arial pada Windows untuk pratinjau dan ekspor MP4.")


@lru_cache(maxsize=1)
def subtitle_config():
    try:
        subtitle_font()
        result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-h", "filter=ass"],
                                capture_output=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        available = result.returncode == 0 and b"shaping" in result.stdout
        return {"font_available": True, "burn_available": available,
                "message": "" if available else "FFmpeg ini belum mendukung subtitle libass. SRT tetap dapat diunduh."}
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        return {"font_available": False, "burn_available": False, "message": str(error)}


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_document(document, duration):
    if not isinstance(document, dict):
        raise ValueError("Dokumen subtitle tidak valid.")
    segments = document.get("segments")
    style = document.get("style", DEFAULT_STYLE)
    if not isinstance(segments, list) or not 1 <= len(segments) <= MAX_SEGMENTS:
        raise ValueError(f"Subtitle harus berisi 1–{MAX_SEGMENTS} bagian.")
    if not isinstance(style, dict) or style.get("font_size") not in (3, 4, 5, 6) or isinstance(style.get("font_size"), bool) or not isinstance(style.get("background"), bool):
        raise ValueError("Pilih ukuran tulisan dan latar subtitle yang tersedia.")
    cleaned, previous = [], 0
    for index, segment in enumerate(segments, 1):
        if not isinstance(segment, dict):
            raise ValueError(f"Bagian {index} tidak valid.")
        start, end, text = segment.get("start"), segment.get("end"), segment.get("text")
        if not number(start) or not number(end) or not 0 <= start < end <= duration or end - start < .039:
            raise ValueError(f"Waktu bagian {index} harus berada di dalam video, minimal 0,04 detik.")
        if start < previous - .0001:
            raise ValueError(f"Bagian {index} bertumpuk atau tidak berurutan. Sesuaikan waktu awal/akhirnya.")
        if not isinstance(text, str) or not text.strip() or len(text) > 280 or text.count("\n") > 2:
            raise ValueError(f"Teks bagian {index} harus berisi 1–280 karakter dan maksimal tiga baris.")
        if any(unicodedata.category(char) == "Cc" and char != "\n" for char in text) or "\u2028" in text or "\u2029" in text:
            raise ValueError(f"Teks bagian {index} mengandung karakter kontrol yang tidak didukung.")
        cleaned.append({"start": round(start, 3), "end": min(round(end, 3), math.floor(duration * 1000) / 1000), "text": text.strip()})
        previous = end
    return {"segments": cleaned, "style": {"font_size": int(style["font_size"]), "background": style["background"]}}


def automatic_segments(words, duration):
    groups, current = [], []
    def flush():
        if current:
            text = "".join(word["text"] for word in current).strip()
            text = "\n".join(textwrap.wrap(text, 42, break_long_words=False, break_on_hyphens=False))
            groups.append({"start": current[0]["start"], "end": current[-1]["end"], "text": text})
            current.clear()
    previous = 0
    for word in words:
        if not isinstance(word, dict) or not number(word.get("start")) or not number(word.get("end")):
            continue
        text = str(word.get("text") or "")
        if not text.strip():
            continue
        start = max(previous, min(duration, word["start"]))
        end = min(duration, max(start + .04, word["end"]))
        if end - start < .039:
            continue
        if current and (start - current[-1]["end"] >= .8 or end - current[0]["start"] > 5 or len("".join(w["text"] for w in current) + text) > 80):
            flush()
        current.append({"start": start, "end": end, "text": text})
        previous = end
        if text.rstrip().endswith((".", "?", "!", "؟", "。", "！", "？")):
            flush()
    flush()
    return validate_document({"segments": groups, "style": DEFAULT_STYLE}, duration)


def timecode(seconds, ass=False):
    units = round(seconds * (100 if ass else 1000))
    hours, units = divmod(units, 360000 if ass else 3600000)
    minutes, units = divmod(units, 6000 if ass else 60000)
    secs, units = divmod(units, 100 if ass else 1000)
    return f"{hours}:{minutes:02d}:{secs:02d}.{units:02d}" if ass else f"{hours:02d}:{minutes:02d}:{secs:02d},{units:03d}"


def srt_text(document):
    return "\n\n".join(f"{index}\n{timecode(cue['start'])} --> {timecode(cue['end'])}\n{cue['text']}" for index, cue in enumerate(document["segments"], 1)) + "\n"


def ass_text(document, details, family):
    width, height = details["normalized_width"], details["normalized_height"]
    font_size = max(6, height * document["style"]["font_size"] / 100)
    outline = max(1, height / 500)
    border = 3 if document["style"]["background"] else 1
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{family},{font_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,{border},{outline},0,2,{round(width*.05)},{round(width*.05)},{round(height*.06)},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for cue in document["segments"]:
        # libass literal braces; word joiner prevents a typed backslash becoming an ASS command.
        text = cue["text"].replace("\\", "\\\u2060").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N")
        lines.append(f"Dialogue: 0,{timecode(cue['start'], True)},{timecode(cue['end'], True)},Default,,0,0,0,,{text}")
    return header + "\n".join(lines) + "\n"


def check_cancel(cancel):
    if cancel.is_set():
        raise Cancelled("Pemrosesan subtitle dibatalkan.")


def generate_subtitles(item, language, cancel, progress):
    from removebg.application.transcription import transcribe_wav, MODEL_ID
    from removebg.infrastructure.models import release_gpu
    check_cancel(cancel)
    language = language_name(language)
    details = inspect_subtitle_upload(item["path"])
    if not details["has_audio"]:
        raise ValueError("Video ini tidak memiliki suara. Pilih video dengan ucapan.")
    prepare_dirs()
    if shutil.disk_usage(OUTPUTS).free < details["size"] + 512 * 1024**2:
        raise ValueError("Ruang disk belum cukup untuk salinan sumber dan audio sementara (minimal ukuran sumber + 512 MB).")
    folder = OUTPUTS / ("subtitles-" + uuid.uuid4().hex); folder.mkdir()
    work = folder / "work"; work.mkdir()
    try:
        source = folder / ("source" + Path(item["path"]).suffix.lower())
        progress(.03, "Menyimpan salinan video untuk editor subtitle…")
        shutil.copyfile(item["path"], source); check_cancel(cancel)
        wav = work / "audio.wav"
        options = [option for key, value in INPUT_OPTIONS.items() for option in ("-" + key, value)]
        run_ffmpeg([*options, "-i", str(source), "-map", "0:a:0", "-vn", "-t", str(details["duration"]),
                    "-af", "aresample=async=1:first_pts=0,apad", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le"], wav, details["duration"], cancel,
                   lambda value, message: progress(.05 + .2 * value, message), "audio subtitle")
        result = transcribe_wav(wav, work, item["filename"], "", language, "ucapan", lambda v, m: progress(.25 + .65 * v, m), cancel)
        raw = json.loads(Path(result["json"]).read_text(encoding="utf-8"))
        document = automatic_segments([word for sentence in raw["sentences"] for word in sentence["words"]], details["duration"])
        (folder / "subtitle.srt").write_text(srt_text(document), encoding="utf-8")
        (folder / "subtitle.json").write_text(json.dumps(document, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        check_cancel(cancel)
        progress(.98, "Subtitle siap diperiksa dan dikoreksi.")
        return {"operation": "transcribe", "source_name": item["filename"], "language": language, "model": MODEL_ID,
                **details, "document": document, "files": {"source": source, "srt": folder / "subtitle.srt", "json": folder / "subtitle.json"}}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
        release_gpu()


def export_subtitles(item, document, source_job_id, cancel, progress):
    check_cancel(cancel)
    details = inspect_subtitle_upload(item["path"])
    if min(details["normalized_width"], details["normalized_height"]) < 64:
        raise ValueError("Resolusi terlalu kecil untuk subtitle terbaca pada MP4 (minimal 64 piksel per sisi). Unduh SRT atau gunakan video beresolusi lebih besar.")
    document = validate_document(document, details["duration"])
    if not subtitle_config()["burn_available"]:
        raise ValueError(subtitle_config()["message"])
    font, family = subtitle_font()
    prepare_dirs()
    if shutil.disk_usage(OUTPUTS).free < MAX_MEDIA_OUTPUT_BYTES + 256 * 1024**2:
        raise ValueError("Sediakan minimal 1,25 GB ruang disk kosong untuk ekspor MP4.")
    folder = OUTPUTS / ("subtitle-export-" + uuid.uuid4().hex); folder.mkdir()
    work = folder / "work"; work.mkdir()
    try:
        fonts = work / "fonts"; fonts.mkdir(); shutil.copyfile(font, fonts / font.name)
        (work / "captions.ass").write_text(ass_text(document, details, family), encoding="utf-8-sig")
        target = folder / (safe_name(Path(item["filename"]).stem, "video") + "-subtitle.mp4")
        options = [option for key, value in INPUT_OPTIONS.items() for option in ("-" + key, value)]
        filters = "scale='max(2,trunc(iw*sar/2)*2)':'max(2,trunc(ih/2)*2)',setsar=1,ass=filename=captions.ass:fontsdir=fonts:shaping=complex"
        run_ffmpeg([*options, "-i", str(Path(item["path"]).resolve()), "-map", "0:V:0", "-map", "0:a:0?", "-sn", "-dn",
                    "-map_metadata", "-1", "-map_chapters", "-1", "-vf", filters, "-c:v", "libx264", "-crf", "20", "-preset", "medium",
                    "-pix_fmt", "yuv420p", "-threads", "2", "-af", "aresample=async=1:first_pts=0,apad", "-t", str(details["duration"]),
                    "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000", "-movflags", "+faststart"],
                   target, details["duration"], cancel, progress, "video subtitle", cwd=work)
        output = inspect_video_studio_upload(target, output=True)
        if (abs(output["duration"] - details["duration"]) > max(.15, 2 / details["fps"]) or output["has_audio"] != details["has_audio"]
                or (output["width"], output["height"]) != (details["normalized_width"], details["normalized_height"]) or output["rotation"] != 0):
            raise ValueError("Durasi, audio, atau dimensi hasil tidak sesuai sumber. MP4 tidak disimpan.")
        check_cancel(cancel)
        (folder / "subtitle.srt").write_text(srt_text(document), encoding="utf-8")
        return {"operation": "export", "source_job_id": source_job_id, "source_name": item["filename"], **output,
                "document": document, "files": {"result": target, "srt": folder / "subtitle.srt"}}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
