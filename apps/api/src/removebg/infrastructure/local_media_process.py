"""Shared bounded FFmpeg execution for the local audio/video studios."""
import subprocess
import time

import imageio_ffmpeg

from removebg.domain import Cancelled

MAX_MEDIA_OUTPUT_BYTES = 1024**3


def run_ffmpeg(arguments, target, duration, cancel, progress, kind, *, cwd=None):
    log = target.with_suffix(".log")
    status = target.with_suffix(".progress")
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
               *arguments, "-progress", str(status), str(target)]
    process = None
    started = time.monotonic()
    try:
        with log.open("wb") as errors:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), cwd=cwd)
            last_report = 0
            while process.poll() is None:
                if cancel.is_set():
                    raise Cancelled(f"Pemrosesan {kind} dibatalkan.")
                if time.monotonic() - started > 1200:
                    raise ValueError(f"Pemrosesan {kind} melebihi 20 menit. Coba sumber/potongan lebih pendek.")
                if target.exists() and target.stat().st_size > MAX_MEDIA_OUTPUT_BYTES:
                    raise ValueError(f"Hasil {kind} melebihi batas 1 GB. Pilih durasi/kualitas lebih kecil.")
                if log.stat().st_size > 1024**2:
                    raise ValueError(f"Terlalu banyak kesalahan saat membaca {kind}. Pilih sumber yang tidak rusak.")
                if time.monotonic() - last_report >= .5:
                    elapsed = 0
                    if status.exists():
                        with status.open("rb") as report:
                            report.seek(max(0, status.stat().st_size - 4096))
                            for line in report.read().decode("utf-8", errors="replace").splitlines():
                                if line.startswith("out_time_us="):
                                    try:
                                        elapsed = int(line.split("=", 1)[1]) / 1_000_000
                                    except ValueError:
                                        pass
                    progress(.05 + .85 * min(1, max(0, elapsed / duration)), f"Memproses {kind}…")
                    last_report = time.monotonic()
                cancel.wait(.1)
        if cancel.is_set():
            raise Cancelled(f"Pemrosesan {kind} dibatalkan.")
        if process.returncode:
            raise ValueError("Konversi gagal. Sumber mungkin rusak atau codec tidak didukung. Coba file lain.")
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        log.unlink(missing_ok=True)
        status.unlink(missing_ok=True)
