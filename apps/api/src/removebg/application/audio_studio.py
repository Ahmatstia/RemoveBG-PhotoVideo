"""Bounded local audio conversion. No source files are modified."""
import math
import shutil
import uuid
from pathlib import Path

import av

from removebg.config import OUTPUTS, prepare_dirs
from removebg.domain import Cancelled
from removebg.application.service import safe_name
from removebg.infrastructure.local_media_process import run_ffmpeg

MAX_AUDIO_BYTES = 500 * 1024**2
MAX_DURATION = 2 * 60 * 60
MAX_OUTPUT_BYTES = 1024**3
FORMATS = {"mp3": "libmp3lame", "wav": "pcm_s16le", "m4a": "aac", "flac": "flac"}
OPERATIONS = {"extract", "trim", "convert"}
# Only self-contained media demuxers; playlists and network protocols are excluded.
INPUT_OPTIONS = {"protocol_whitelist": "file,pipe", "format_whitelist": "mov,mp3,wav,flac,ogg,matroska,webm,aac,asf,avi"}


def inspect_audio_upload(path, *, output=False):
    path = Path(path)
    if not 0 < path.stat().st_size <= (MAX_OUTPUT_BYTES if output else MAX_AUDIO_BYTES):
        raise ValueError("File audio/video tidak boleh kosong dan maksimal 500 MB.")
    try:
        with av.open(str(path), options=INPUT_OPTIONS) as container:
            stream = next(iter(container.streams.audio), None)
            if stream is None:
                raise ValueError("File ini tidak memiliki trek audio. Pilih audio atau video yang bersuara.")
            duration = float(stream.duration * stream.time_base) if stream.duration is not None and stream.time_base else float(container.duration or 0) / av.time_base
            if not output and container.format.name in {"aac", "mp3"}:
                # Raw/VBR bitrate estimates can be minutes off; scan packets without decoding samples.
                ticks = 0
                for packet in container.demux(stream):
                    ticks += packet.duration or 0
                    if ticks * stream.time_base > MAX_DURATION:
                        raise ValueError("Durasi audio maksimal 2 jam.")
                duration = float(ticks * stream.time_base)
            rate = stream.codec_context.sample_rate
            channels = stream.codec_context.channels
            if not math.isfinite(duration) or not 0 < duration <= MAX_DURATION + (.25 if output else 0):
                raise ValueError("Durasi audio harus dapat dibaca dan maksimal 2 jam.")
            if not rate or not 8000 <= rate <= 192000 or not channels or not 1 <= channels <= 8:
                raise ValueError("Audio harus memiliki 1–8 kanal dan sample rate 8–192 kHz.")
            return {"duration": duration, "sample_rate": rate, "channels": channels,
                    "has_video": any(not (video.disposition & video.disposition.attached_pic) for video in container.streams.video),
                    "codec": stream.codec_context.name, "size": path.stat().st_size}
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("Audio/video tidak dapat dibaca. File mungkin rusak atau formatnya tidak didukung.") from error


def validate_audio_job(payload, item):
    operation = payload.get("operation")
    output_format = payload.get("format")
    if not isinstance(operation, str) or operation not in OPERATIONS or not isinstance(output_format, str) or output_format not in FORMATS:
        raise ValueError("Pilih operasi dan format audio yang tersedia.")
    if operation == "extract" and not item["details"]["has_video"]:
        raise ValueError("Video ke audio membutuhkan file video yang memiliki trek audio.")
    duration = item["details"]["duration"]
    start, end = payload.get("start", 0), payload.get("end", duration)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or (isinstance(value, float) and not math.isfinite(value)) for value in (start, end)):
        raise ValueError("Waktu awal dan akhir harus berupa detik yang valid.")
    if not 0 <= start < end <= duration or end - start < .1:
        raise ValueError("Potongan minimal 0,1 detik; waktu akhir harus sesudah awal dan tidak melebihi durasi sumber.")
    if operation != "trim" and (start != 0 or end != duration):
        raise ValueError("Pemilihan rentang waktu hanya tersedia pada Potong audio.")
    bitrate = payload.get("bitrate", 192)
    if isinstance(bitrate, bool) or not isinstance(bitrate, int) or bitrate not in {128, 192, 256, 320} or (output_format == "m4a" and bitrate == 320):
        raise ValueError("Pilih bitrate 128/192/256 kbps, atau 320 kbps untuk MP3.")
    channels = min(item["details"]["channels"], 2)
    if output_format == "wav" and (end - start) * channels * 48000 * 2 > MAX_OUTPUT_BYTES:
        raise ValueError("Hasil WAV akan melebihi 1 GB. Potong durasi atau pilih MP3/M4A/FLAC.")
    return float(start), float(end), channels, bitrate


def _convert(source, target, start, duration, channels, bitrate, cancel, progress):
    command = []
    for name, value in INPUT_OPTIONS.items():
        command.extend(["-" + name, value])
    # Decode to the selected position: byte/bitrate seeking is inaccurate for raw AAC/VBR.
    command.extend(["-i", str(source), "-ss", str(start), "-t", str(duration), "-map", "0:a:0", "-vn", "-sn", "-dn",
                    "-map_metadata", "-1", "-map_chapters", "-1", "-ac", str(channels), "-ar", "48000", "-c:a", FORMATS[target.suffix[1:]]])
    if target.suffix in {".mp3", ".m4a"}:
        command.extend(["-b:a", f"{bitrate}k"])
    if target.suffix == ".m4a":
        command.extend(["-movflags", "+faststart"])
    command.extend(["-threads", "2"])
    run_ffmpeg(command, target, duration, cancel, progress, "audio")


def run_audio_studio(item, payload, cancel, progress):
    start, end, channels, bitrate = validate_audio_job(payload, item)
    if cancel.is_set():
        raise Cancelled("Pemrosesan audio dibatalkan.")
    prepare_dirs()
    if shutil.disk_usage(OUTPUTS).free < 256 * 1024**2 + min(MAX_OUTPUT_BYTES, int((end - start) * channels * 48000 * 2)):
        raise ValueError("Ruang disk belum cukup untuk hasil dan cadangan 256 MB. Kosongkan ruang lalu coba lagi.")
    folder = OUTPUTS / ("audio-" + uuid.uuid4().hex)
    folder.mkdir()
    try:
        stem = safe_name(Path(item["filename"]).stem, "audio")
        target = folder / f"{stem}-hasil.{payload['format']}"
        _convert(item["path"], target, start, end - start, channels, bitrate, cancel, progress)
        progress(.95, "Memeriksa hasil audio…")
        if cancel.is_set():
            raise Cancelled("Pemrosesan audio dibatalkan.")
        if not target.is_file() or not 0 < target.stat().st_size <= MAX_OUTPUT_BYTES:
            raise ValueError("Hasil audio kosong atau melebihi 1 GB.")
        details = inspect_audio_upload(target, output=True)
        if abs(details["duration"] - (end - start)) > .25:
            raise ValueError("Durasi hasil tidak sesuai pilihan. Sumber mungkin terpotong atau rusak; hasil tidak disimpan.")
        if cancel.is_set():
            raise Cancelled("Pemrosesan audio dibatalkan.")
        return {"path": target, "source_name": item["filename"], "operation": payload["operation"], "format": payload["format"],
                "start": start, "end": end, "duration": details["duration"], "source_duration": item["details"]["duration"],
                "output_bytes": target.stat().st_size, "sample_rate": 48000, "channels": channels,
                "bitrate": bitrate if payload["format"] in {"mp3", "m4a"} else None,
                "note": "Hasil menggunakan 48 kHz, maksimal stereo. Konversi tidak meningkatkan kualitas sumber. Metadata sumber tidak disalin."}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
