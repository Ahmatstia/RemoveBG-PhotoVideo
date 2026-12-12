"""Real Audio Studio browser/API regression with synthetic media and an isolated npm start.

Run npm run build in apps/web, then .venv/Scripts/python.exe -B scripts/test_audio_studio.py.
The user's running application and data are never touched.
"""
import os
import shutil
import socket
import subprocess
import tempfile
import time
import wave
from pathlib import Path

import av
import imageio_ffmpeg
import numpy as np
import requests
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    assert (ROOT / "apps/web/out/audio-studio/index.html").is_file(), "Build the web app first."
    stage = Path(tempfile.mkdtemp(prefix="mytools-audio-studio-"))
    web = stage / "apps/web"; web.mkdir(parents=True)
    for name in ["run.ps1", "apps/web/package.json"]:
        shutil.copy2(ROOT / name, stage / name)
    shutil.copytree(ROOT / "apps/api/src/removebg", stage / "apps/api/src/removebg", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "apps/web/out", web / "out")
    (stage / ".venv").symlink_to(ROOT / ".venv", target_is_directory=True)
    scratch = stage / "temp"; scratch.mkdir()
    source = stage / "dua-nada.wav"
    samples = np.concatenate([np.sin(2 * np.pi * f * np.arange(48000) / 48000) for f in (440, 880)])
    with wave.open(str(source), "wb") as target:
        target.setnchannels(1); target.setsampwidth(2); target.setframerate(48000)
        target.writeframes((samples * 12000).astype("<i2").tobytes())
    original = source.read_bytes()
    video = stage / "video.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=teal:s=64x64:r=10:d=2",
                    "-i", str(source), "-c:a", "aac", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-t", "2", str(video)], check=True, capture_output=True)
    longer = stage / "cancel-test.flac"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=600",
                    "-c:a", "flac", str(longer)], check=True, capture_output=True)
    bad = stage / "broken.wav"; bad.write_bytes(b"synthetic invalid media")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0)); port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "MYTOOLS_PORT": str(port), "MYTOOLS_OPEN_BROWSER": "0", "TMP": str(scratch), "TEMP": str(scratch),
           "PYTHONPATH": str(stage / "apps/api/src"), "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1"}
    errors = []; external = []
    with (stage / "startup.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(stage / "run.ps1"), "-Mode", "Use"], cwd=web, env=env, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            deadline = time.monotonic() + 150
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise AssertionError((stage / "startup.log").read_text(encoding="utf-8"))
                try:
                    if requests.get(url + "/api/health", timeout=2).ok:
                        break
                except requests.RequestException:
                    pass
                time.sleep(1)
            else:
                raise AssertionError("Isolated npm start did not become ready: " + str(stage))
            print("Isolated npm start + FastAPI + Audio Studio static export OK", flush=True)
            with sync_playwright() as pw, pw.chromium.launch(channel="chrome", headless=True) as browser:
                context = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
                def route(request):
                    if request.request.url.startswith((url + "/", "blob:", "data:")):
                        request.continue_()
                    else:
                        external.append(request.request.url); request.abort()
                context.route("**/*", route)
                page = context.new_page(); page.set_default_timeout(25000)
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("dialog", lambda dialog: dialog.accept())
                page.goto(url + "/audio-studio/video-ke-audio/")

                def tool(label):
                    if page.locator(".studio-sidebar").is_visible():
                        page.locator(".studio-sidebar").get_by_role("link", name=label, exact=True).click()
                    else:
                        page.get_by_role("button",name="Buka daftar alat",exact=True).click()
                        page.get_by_role("dialog",name="Navigasi alat kerja",exact=True).get_by_role("link",name=label,exact=True).click()

                def upload(path):
                    expect(page.get_by_label("File audio atau video", exact=True)).to_be_enabled()
                    page.get_by_label("File audio atau video", exact=True).set_input_files(str(path))
                    expect(page.locator(".as-source-info b")).to_have_text(path.name)
                    expect(page.get_by_label("File audio atau video", exact=True)).to_be_enabled()
                    assert not page.locator(".as-error[role=alert]").count()

                def output(button, output_format):
                    page.get_by_role("button", name=button, exact=True).click()
                    page.wait_for_function("['Audio selesai','Pemrosesan gagal','Dibatalkan'].includes(document.querySelector('.as-status b')?.textContent)", timeout=90000)
                    assert page.locator(".as-status b").inner_text() == "Audio selesai", page.locator(".as-status").inner_text()
                    page.locator(".as-result a").wait_for()
                    page.wait_for_function("document.querySelector('.as-result audio')?.readyState >= 1")
                    assert not page.locator(".as-result .as-error").count()
                    with page.expect_download() as download:
                        page.get_by_role("link", name="Unduh " + output_format.upper(), exact=True).click()
                    path = stage / ("result-" + str(time.time_ns()) + "." + output_format)
                    download.value.save_as(str(path))
                    with av.open(str(path)) as media:
                        assert len(media.streams.audio) == 1 and not media.streams.video
                    return path

                upload(video)
                page.wait_for_function("document.querySelector('.as-source-info audio')?.readyState >= 1")
                output("Ambil audio dari video", "mp3")
                completed_url = page.url
                page.reload(); page.locator(".as-result a").wait_for()
                assert "job=" in page.url
                print("Video upload -> native source preview -> MP3 -> playable result -> real download -> reload OK", flush=True)

                tool("Potong audio"); upload(source)
                page.wait_for_function("document.querySelector('.as-source-info audio')?.readyState >= 1")
                page.get_by_label("Awal (detik)", exact=True).fill("1.175")
                page.get_by_label("Akhir (detik)", exact=True).fill("1")
                expect(page.get_by_role("button", name="Simpan potongan audio", exact=True)).to_be_disabled()
                page.locator(".as-source-info audio").evaluate("audio => { audio.currentTime = 1.175; }")
                page.get_by_role("button", name="Awal dari pemutar", exact=True).click()
                assert float(page.get_by_label("Awal (detik)", exact=True).input_value()) == 1.175
                page.get_by_label("Akhir (detik)", exact=True).fill("1.825")
                page.get_by_label("Format audio", exact=True).select_option("wav")
                cut = output("Simpan potongan audio", "wav")
                with wave.open(str(cut), "rb") as audio:
                    assert audio.getnframes() == 31200
                    data = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
                    frequency = np.fft.rfftfreq(data.size, 1 / 48000)[np.argmax(np.abs(np.fft.rfft(data)))]
                    assert abs(frequency - 880) < 2
                print("Fractional trim duration/sample count + correct 880 Hz segment + invalid range + player position OK", flush=True)

                for output_format in ("m4a", "flac"):
                    tool("Konversi audio"); upload(source)
                    page.get_by_label("Format audio", exact=True).select_option(output_format)
                    output("Konversi audio", output_format)
                tool("Konversi audio"); upload(source)
                page.get_by_label("Format audio", exact=True).select_option("mp3")
                page.get_by_label("Bitrate", exact=True).select_option("320")
                page.get_by_label("Format audio", exact=True).select_option("m4a")
                assert page.get_by_label("Bitrate", exact=True).input_value() == "256"
                output("Konversi audio", "m4a")
                print("M4A/FLAC encoding, native output previews, downloads and MP3-to-AAC bitrate adjustment OK", flush=True)

                tool("Video ke audio"); upload(source)
                expect(page.get_by_role("button", name="Ambil audio dari video", exact=True)).to_be_disabled()
                tool("Konversi audio"); upload(source)
                expect(page.get_by_label("File audio atau video", exact=True)).to_be_enabled()
                page.get_by_label("File audio atau video", exact=True).set_input_files(str(bad))
                page.locator(".as-error[role=alert]").wait_for()
                assert page.locator(".as-source-info b").inner_text() == source.name
                upload(source)
                page.get_by_label("Format audio", exact=True).select_option("m4a")
                output("Konversi audio", "m4a")
                assert not errors, errors

                tool("Konversi audio"); upload(longer)
                page.get_by_label("Format audio", exact=True).select_option("mp3")
                page.get_by_role("button", name="Konversi audio", exact=True).click()
                page.get_by_role("button", name="Batalkan pemrosesan", exact=True).click()
                expect(page.locator(".as-status b")).to_have_text("Dibatalkan", timeout=30000)
                assert not page.locator(".as-result").count()
                assert longer.is_file()
                print("Actual browser cancel -> FFmpeg termination -> cancelled status -> no result OK", flush=True)

                page.goto(completed_url)
                page.locator(".as-result a").wait_for()
                page.locator(".as-result audio").evaluate("audio => audio.play()")
                page.wait_for_function("!document.querySelector('.as-result audio').paused")
                page.locator(".as-result audio").evaluate("audio => audio.pause()")
                page.screenshot(path=str(stage / "audio-desktop.png"), full_page=True)
                for width in [1440, 1024, 768, 390, 320]:
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
                page.set_viewport_size({"width": 390, "height": 844})
                page.screenshot(path=str(stage / "audio-mobile.png"), full_page=True)
                page.goto(url + "/audio-studio/konversi/?job=missing-synthetic-job")
                page.locator(".as-error[role=alert]").wait_for()
                tool("Konversi audio"); upload(source)
                def missing_file(route):
                    response = route.fetch()
                    data = response.json()
                    data["result"]["files"] = {}
                    route.fulfill(response=response, json=data)
                context.route("**/api/jobs/" + completed_url.split("job=")[1], missing_file)
                page.goto(completed_url)
                page.locator(".as-error[role=alert]").filter(has_text="tidak tersedia di disk").wait_for()
                assert not page.locator(".as-result").count()
                context.unroute("**/api/jobs/" + completed_url.split("job=")[1], missing_file)
                assert not errors, errors
                assert not external, external
                assert source.read_bytes() == original
                print("Source protection, bad-file recovery, wrong-source guard, history, missing-job recovery, widths 320–1440, no JS errors/external traffic OK", flush=True)
                print("Artifacts: " + str(stage), flush=True)
        finally:
            if process.poll() is None:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


if __name__ == "__main__":
    main()
