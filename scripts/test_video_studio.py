"""Real Video Studio UI/API checks on synthetic files in an isolated npm start.

Build apps/web, then run .venv/Scripts/python.exe -B scripts/test_video_studio.py.
Only the test-owned server is stopped; the user's application/data are untouched.
"""
import io
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import av
import imageio_ffmpeg
import numpy as np
import requests
from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def ffmpeg(arguments):
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-nostdin", "-y", *map(str, arguments)], check=True, capture_output=True)


def main():
    assert (ROOT / "apps/web/out/video-studio/index.html").is_file(), "Build the web app first."
    stage = Path(tempfile.mkdtemp(prefix="mytools-video-studio-"))
    web = stage / "apps/web"; web.mkdir(parents=True)
    for name in ["run.ps1", "apps/web/package.json"]:
        shutil.copy2(ROOT / name, stage / name)
    shutil.copytree(ROOT / "apps/api/src/removebg", stage / "apps/api/src/removebg", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "apps/web/out", web / "out")
    (stage / ".venv").symlink_to(ROOT / ".venv", target_is_directory=True)
    scratch = stage / "temp"; scratch.mkdir()
    source = stage / "red-blue.mp4"
    ffmpeg(["-f", "lavfi", "-i", "color=red:s=320x180:r=20:d=1.5", "-f", "lavfi", "-i", "color=blue:s=320x180:r=20:d=1.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=1.5",
            "-filter_complex", "[0:v][2:a][1:v][3:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", source])
    original = source.read_bytes()
    silent = stage / "silent.mp4"
    ffmpeg(["-f", "lavfi", "-i", "color=teal:s=160x96:r=20:d=1", "-c:v", "libx264", "-crf", "45", silent])
    longer = stage / "cancel-test.mp4"
    ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=120", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "35", longer])
    bad = stage / "broken.mp4"; bad.write_bytes(b"synthetic invalid video")
    grid_image = np.zeros((160, 240, 3), dtype=np.uint8)
    grid_image[:, :, 0] = np.linspace(0, 255, 240, dtype=np.uint8)[None, :]
    grid_image[:, :, 1] = np.linspace(0, 255, 160, dtype=np.uint8)[:, None]
    grid_image[:, :, 2] = 50
    grid_png = stage / "spatial.png"; Image.fromarray(grid_image).save(grid_png)
    spatial = stage / "spatial.mp4"
    ffmpeg(["-loop", "1", "-i", grid_png, "-t", "1", "-r", "10", "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", spatial])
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
            print("Isolated npm start + FastAPI + Video Studio static export OK", flush=True)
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
                page.goto(url + "/video-studio/potong/")
                expect(page.locator(".vs-invalid")).to_have_count(0)

                def tool(label):
                    if page.locator(".studio-sidebar").is_visible():
                        page.locator(".studio-sidebar").get_by_role("link", name=label, exact=True).click()
                    else:
                        page.get_by_role("button",name="Buka daftar alat",exact=True).click()
                        page.get_by_role("dialog",name="Navigasi alat kerja",exact=True).get_by_role("link",name=label,exact=True).click()

                def upload(path):
                    expect(page.get_by_label("File Video Studio", exact=True)).to_be_enabled()
                    page.get_by_label("File Video Studio", exact=True).set_input_files(str(path))
                    expect(page.locator(".vs-source-info b")).to_have_text(path.name)
                    expect(page.get_by_label("File Video Studio", exact=True)).to_be_enabled()
                    assert not page.locator(".vs-error[role=alert]").count()

                def output(button):
                    page.get_by_role("button", name=button, exact=True).click()
                    page.wait_for_function("['Video selesai','Pemrosesan gagal','Dibatalkan'].includes(document.querySelector('.vs-status b')?.textContent)", timeout=90000)
                    assert page.locator(".vs-status b").inner_text() == "Video selesai", page.locator(".vs-status").inner_text()
                    page.locator(".vs-result a").wait_for()
                    page.wait_for_function("document.querySelector('.vs-result video')?.readyState >= 1")
                    assert not page.locator(".vs-result .vs-error").count()
                    with page.expect_download() as download:
                        page.get_by_role("link", name="Unduh MP4", exact=True).click()
                    path = stage / ("result-" + str(time.time_ns()) + ".mp4")
                    download.value.save_as(str(path))
                    with av.open(str(path)) as media:
                        assert media.streams.video[0].codec_context.name == "h264"
                    return path

                upload(source)
                page.wait_for_function("document.querySelector('.vs-source-info video')?.readyState >= 1")
                page.get_by_label("Awal (detik)", exact=True).fill("1.75")
                page.get_by_label("Akhir (detik)", exact=True).fill("1")
                expect(page.get_by_role("button", name="Simpan potongan video", exact=True)).to_be_disabled()
                page.locator(".vs-source-info video").evaluate("video => { video.currentTime = 1.75; }")
                page.get_by_role("button", name="Awal dari pemutar", exact=True).click()
                assert float(page.get_by_label("Awal (detik)", exact=True).input_value()) == 1.75
                page.get_by_label("Akhir (detik)", exact=True).fill("2.4")
                page.get_by_role("button", name="Putar potongan", exact=True).click()
                expect(page.get_by_role("button", name="Hentikan pratinjau", exact=True)).to_be_visible()
                page.wait_for_function("document.querySelector('.vs-source-info video').paused && document.querySelector('.vs-source-info video').currentTime >= 2.39")
                assert page.locator(".vs-source-info video").evaluate("video => video.currentTime") < 2.55
                cut = output("Simpan potongan video")
                with av.open(str(cut)) as media:
                    frames = list(media.decode(video=0)); assert len(frames) == 13
                    for frame in frames:
                        color = frame.to_ndarray(format="rgb24").mean(axis=(0, 1))
                        assert color[2] > 200 and color[0] < 30
                completed_url = page.url
                page.reload(); page.locator(".vs-result a").wait_for()
                page.locator(".vs-result video").evaluate("video => video.play()")
                page.wait_for_function("!document.querySelector('.vs-result video').paused")
                page.locator(".vs-result video").evaluate("video => video.pause()")
                print("Real source/selection preview -> exact 13 blue frames -> MP4 download/playback -> reload OK", flush=True)

                page.evaluate("async () => { window.oldVideoStudioResult = document.querySelector('.vs-result video'); await window.oldVideoStudioResult.play(); }")
                tool("Kompres video")
                page.wait_for_function("typeof window.oldVideoStudioResult==='undefined' || (window.oldVideoStudioResult.paused && window.oldVideoStudioResult.getAttribute('src') === null)")
                for preset in ("small", "balanced", "quality"):
                    tool("Kompres video"); upload(source)
                    page.get_by_label("Preset kompresi", exact=True).select_option(preset)
                    output("Kompres video")
                    assert page.locator(".vs-saving,.vs-warning").count() == 1
                print("Three actual compression presets -> file size comparison -> playable MP4 downloads OK", flush=True)

                tool("Kompres video"); upload(silent)
                result = output("Kompres video")
                with av.open(str(result)) as media:
                    assert not media.streams.audio
                if page.locator(".vs-warning").count():
                    assert "lebih besar" in page.locator(".vs-warning").inner_text()
                print("Silent video retained without adding an audio track; actual savings/size warning OK", flush=True)

                tool("Potong video"); upload(source)
                expect(page.get_by_label("File Video Studio", exact=True)).to_be_enabled()
                page.get_by_label("File Video Studio", exact=True).set_input_files(str(bad))
                page.locator(".vs-error[role=alert]").wait_for()
                assert page.locator(".vs-source-info b").inner_text() == source.name
                upload(source); output("Simpan potongan video")
                tool("Kompres video"); upload(longer)
                page.get_by_role("button", name="Kompres video", exact=True).click()
                page.get_by_role("button", name="Batalkan pemrosesan", exact=True).click()
                expect(page.locator(".vs-status b")).to_have_text("Dibatalkan", timeout=30000)
                assert not page.locator(".vs-result").count() and longer.is_file()
                print("Invalid-file recovery and real browser cancellation of FFmpeg OK", flush=True)

                tool("Rasio & crop"); upload(spatial)
                page.wait_for_function("document.querySelector('.vs-source-info video')?.readyState >= 2")
                page.locator(".vs-source-info video").evaluate("video => { video.currentTime = .1; }")
                page.wait_for_function("!document.querySelector('.vs-source-info video').seeking")
                drag = page.get_by_role("button", name="Geser crop; gunakan tombol panah untuk mengatur posisi", exact=True)
                drag.press("ArrowRight")
                assert float(page.get_by_label("Posisi horizontal", exact=True).input_value()) == 51
                drag.press("Home")
                bounds = drag.bounding_box(); x = bounds["x"] + bounds["width"] / 2; y = bounds["y"] + bounds["height"] / 2
                page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x - 40, y, steps=5); page.mouse.up()
                assert float(page.get_by_label("Posisi horizontal", exact=True).input_value()) > 50
                page.get_by_role("button", name="Pusatkan crop", exact=True).click()
                touch = context.new_cdp_session(page)
                touch.send("Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 1})
                touch.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
                touch.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x - 35, "y": y}]})
                touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
                assert float(page.get_by_label("Posisi horizontal", exact=True).input_value()) > 50
                touch.send("Emulation.setTouchEmulationEnabled", {"enabled": False})
                touch.detach()
                page.get_by_role("button", name="Putar sumber", exact=True).click()
                expect(page.get_by_role("button", name="Jeda sumber", exact=True)).to_be_visible()
                page.get_by_role("button", name="Jeda sumber", exact=True).click()
                print("Ratio preview: keyboard, mouse drag, real touch drag, reset and playback OK", flush=True)

                def compare_preview_download(path, preview_bytes, expected_geometry):
                    job_id = page.url.split("job=")[1]
                    job = requests.get(url + "/api/jobs/" + job_id, timeout=10).json()
                    assert job["result"]["framing_geometry"] == expected_geometry
                    preview = np.asarray(Image.open(io.BytesIO(preview_bytes)).convert("RGB"))
                    with av.open(str(path)) as media:
                        frame = next(media.decode(video=0)).to_ndarray(format="rgb24")
                    expected = np.asarray(Image.fromarray(frame).resize((preview.shape[1], preview.shape[0]), Image.Resampling.BICUBIC))
                    # Avoid the preview-only thirds grid and outer border.
                    fractions = [.1, .2, .4, .5, .6, .8, .9]
                    yy = [int(f * (preview.shape[0] - 1)) for f in fractions]
                    xx = [int(f * (preview.shape[1] - 1)) for f in fractions]
                    error = np.abs(preview[np.ix_(yy, xx)].astype(float) - expected[np.ix_(yy, xx)].astype(float)).mean()
                    assert error < 10, (error, expected_geometry)

                for index, ratio in enumerate(["9:16", "16:9", "1:1", "4:5"]):
                    if index:
                        tool("Rasio & crop"); upload(spatial)
                    page.get_by_label("Rasio video", exact=True).select_option(ratio)
                    page.wait_for_function("document.querySelector('.vs-source-info video')?.readyState >= 2")
                    page.locator(".vs-source-info video").evaluate("video => { video.currentTime = .1; }")
                    page.wait_for_function("!document.querySelector('.vs-source-info video').seeking")
                    horizontal = page.get_by_label("Posisi horizontal", exact=True)
                    vertical = page.get_by_label("Posisi vertikal", exact=True)
                    if horizontal.is_enabled():
                        horizontal.press("End")
                    if vertical.is_enabled():
                        vertical.press("Home")
                    viewport = page.locator(".vs-frame-viewport")
                    geometry = json.loads(viewport.get_attribute("data-geometry"))
                    preview_bytes = viewport.screenshot()
                    if ratio == "9:16":
                        page.screenshot(path=str(stage / "ratio-desktop.png"), full_page=True)
                        for width in [1024, 768, 390, 320]:
                            page.set_viewport_size({"width": width, "height": 900})
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
                        page.set_viewport_size({"width": 390, "height": 844})
                        page.screenshot(path=str(stage / "ratio-mobile.png"), full_page=True)
                        page.set_viewport_size({"width": 1440, "height": 1000})
                    result = output("Ekspor rasio video")
                    compare_preview_download(result, preview_bytes, geometry)
                    page.reload(); page.locator(".vs-result a").wait_for()
                    assert page.get_by_label("Rasio video", exact=True).input_value() == ratio
                print("Four ratios: actual CSS preview pixels match MP4 output; crop geometry/positions/reload OK", flush=True)

                tool("Rasio & crop"); upload(spatial)
                page.get_by_label("Rasio video", exact=True).select_option("9:16")
                page.get_by_label("Cara menyesuaikan", exact=True).select_option("pad")
                page.get_by_label("Warna latar", exact=True).evaluate("input => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, '#285a9e'); input.dispatchEvent(new Event('input', {bubbles:true})); input.dispatchEvent(new Event('change', {bubbles:true})); }")
                expect(page.locator(".vs-framing-settings small").filter(has_text="#285A9E")).to_be_visible()
                page.wait_for_function("document.querySelector('.vs-source-info video')?.readyState >= 2")
                page.locator(".vs-source-info video").evaluate("video => { video.currentTime = .1; }")
                page.wait_for_function("!document.querySelector('.vs-source-info video').seeking")
                viewport = page.locator(".vs-frame-viewport")
                geometry = json.loads(viewport.get_attribute("data-geometry"))
                preview_bytes = viewport.screenshot()
                result = output("Ekspor rasio video")
                compare_preview_download(result, preview_bytes, geometry)
                page.reload(); page.locator(".vs-result a").wait_for()
                assert page.get_by_label("Cara menyesuaikan", exact=True).input_value() == "pad"
                assert page.get_by_label("Warna latar", exact=True).input_value() == "#285a9e"
                print("Whole-image padding: custom color, CSS preview/export match and saved settings OK", flush=True)

                page.goto(completed_url); page.locator(".vs-result a").wait_for()
                page.wait_for_function("document.querySelector('.vs-result video')?.readyState >= 2")
                page.locator(".vs-result video").evaluate("video => { video.currentTime = .1; }")
                page.wait_for_function("!document.querySelector('.vs-result video').seeking && document.querySelector('.vs-result video').readyState >= 2")
                page.screenshot(path=str(stage / "video-desktop.png"), full_page=True)
                for width in [1440, 1024, 768, 390, 320]:
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
                page.set_viewport_size({"width": 390, "height": 844})
                page.screenshot(path=str(stage / "video-mobile.png"), full_page=True)
                page.goto(url + "/video-studio/potong/?job=missing-synthetic-job")
                page.locator(".vs-error[role=alert]").wait_for()
                tool("Kompres video"); upload(source)
                def missing_file(route):
                    response = route.fetch(); data = response.json()
                    data["result"]["files"] = {}; route.fulfill(response=response, json=data)
                pattern = "**/api/jobs/" + completed_url.split("job=")[1]
                context.route(pattern, missing_file)
                page.goto(completed_url)
                page.locator(".vs-error[role=alert]").filter(has_text="tidak tersedia di disk").wait_for()
                assert not page.locator(".vs-result").count()
                context.unroute(pattern, missing_file)
                assert not errors, errors
                assert not external, external
                assert source.read_bytes() == original
                print("Missing job/result recovery, source unchanged, viewport 320–1440, no external traffic/JS errors OK", flush=True)
                print("Artifacts: " + str(stage), flush=True)
        finally:
            if process.poll() is None:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


if __name__ == "__main__":
    main()
