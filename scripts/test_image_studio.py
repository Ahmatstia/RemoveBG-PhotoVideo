"""Browser regression tests against the static export; synthetic files, no live API.

Run npm run build first, then .venv/Scripts/python.exe scripts/test_image_studio.py.
Requires the existing Playwright/Pillow dependencies and installed Google Chrome.
"""
import struct
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from PIL import Image, ImageDraw, ImageOps
from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps/web/out"


class StaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def main():
    assert (OUT / "image-studio/index.html").is_file(), "Run npm run build first."
    artifacts = Path(tempfile.mkdtemp(prefix="mytools-image-studio-"))
    rgba = Image.new("RGBA", (120, 80), (0, 0, 0, 0))
    ImageDraw.Draw(rgba).rectangle((30, 20, 90, 60), fill=(210, 20, 50, 128))
    png = artifacts / "transparent.png"; rgba.save(png)
    for lossless in [False, True]:
        rgba.save(artifacts / f"alpha-{lossless}.webp", lossless=lossless)
    opaque = Image.fromarray(np.random.default_rng(7).integers(0, 256, (240, 320, 3), dtype=np.uint8))
    jpg = artifacts / "photo.jpg"; opaque.save(jpg, quality=95)
    large_jpg = artifacts / "large-photo.jpg"
    Image.fromarray(np.random.default_rng(18).integers(0, 256, (1600, 2400, 3), dtype=np.uint8)).save(large_jpg, quality=97)
    large_original = large_jpg.read_bytes()
    assert len(large_original) > 500_000
    opaque.save(artifacts / "opaque.webp")
    exif = Image.Exif(); exif[274] = 6
    rotated = artifacts / "rotated.jpg"; opaque.save(rotated, exif=exif, quality=95)
    for ext in ["png", "webp"]:
        rgba.save(artifacts / f"animated.{ext}", save_all=True,
                  append_images=[Image.new("RGBA", rgba.size, "blue")], duration=100, loop=0)
    # A header-only boundary fixture verifies rejection before any image decode.
    huge = bytearray(png.read_bytes()); huge[16:24] = struct.pack(">II", 5000, 5000)
    (artifacts / "oversized-dimensions.png").write_bytes(huge)
    Image.new("RGB", (8193, 1), "red").save(artifacts / "wide.png")
    Image.new("RGBA", (5000, 4000), (0, 0, 0, 0)).save(artifacts / "20mp.png")

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticHandler, directory=str(OUT)))
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    requests = []; errors = []
    fixture = {"id": "photo-fixture", "kind": "photo", "state": "completed", "progress": 1,
               "message": "Selesai", "error": None, "logs": [], "created_at": 1,
               "started_at": 1, "finished_at": 2, "progress_updated_at": 2,
               "result": {"files": {"result": {"url": "/api/jobs/photo-fixture/files/result", "filename": "tanpa-latar.png"}}}}
    try:
        with sync_playwright() as pw, pw.chromium.launch(channel="chrome", headless=True) as browser:
            context = browser.new_context(viewport={"width": 1440, "height": 1000})

            def route_request(route):
                request = route.request; address = urlsplit(request.url)
                requests.append((request.method, address.path))
                if not request.url.startswith(url + "/"):
                    raise AssertionError("Unexpected external request: " + address.netloc)
                assert request.method == "GET", "Image Studio must not upload local image data"
                if address.path == "/api/jobs": route.fulfill(json={"jobs": []})
                elif address.path == "/api/jobs/photo-fixture": route.fulfill(json=fixture)
                elif address.path == "/api/jobs/photo-fixture/files/result": route.fulfill(body=png.read_bytes(), content_type="image/png")
                elif address.path == "/api/health": route.fulfill(json={"gpu": "test", "ready": True})
                elif address.path == "/api/languages": route.fulfill(json={"languages": ["Auto", "Indonesian"]})
                elif address.path.startswith("/api/"): route.fulfill(status=404, json={"detail": "Synthetic missing result"})
                else: route.continue_()

            context.route("**/*", route_request)
            context.add_init_script("""(() => {
              window.__urls = new Set(); window.__bitmaps = new Set(); window.__decodes = 0;
              const createURL=URL.createObjectURL.bind(URL), revokeURL=URL.revokeObjectURL.bind(URL);
              URL.createObjectURL=(blob)=>{const value=createURL(blob);window.__urls.add(value);return value;};
              URL.revokeObjectURL=(value)=>{window.__urls.delete(value);revokeURL(value);};
              const decode=window.createImageBitmap.bind(window);
              window.createImageBitmap=async (...args)=>{
                window.__decodes++; const bitmap=await decode(...args);window.__bitmaps.add(bitmap);
                const close=bitmap.close.bind(bitmap);bitmap.close=()=>{window.__bitmaps.delete(bitmap);close();};
                if(window.__delayDecode) { window.__delayDecode=false;await new Promise(resolve=>window.__releaseDecode=resolve); }
                return bitmap;
              };
              window.__toBlob=HTMLCanvasElement.prototype.toBlob;
            })();""")
            page = context.new_page()
            page.on("dialog", lambda dialog: dialog.accept()); page.set_default_timeout(20000)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(url + "/image-studio/resize/")
            picker = page.get_by_label("Pilih gambar", exact=True)
            process = page.get_by_role("button", name="Buat hasil", exact=True)
            assert process.is_disabled()

            def choose(path):
                expect(picker).to_be_enabled()
                picker.set_input_files(str(path))
                process.wait_for(state="visible")
                page.wait_for_function("!document.querySelector('.is-settings fieldset').disabled")
                assert not page.locator(".is-error").count(), page.locator(".is-error").all_text_contents()

            def output(name):
                process.click()
                link = page.locator(".is-result a"); link.wait_for()
                with page.expect_download() as download: link.click()
                target = artifacts / name; download.value.save_as(str(target))
                with Image.open(target) as image:
                    image.load()
                    selected = page.get_by_label("Format hasil").input_value()
                    assert image.format == {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}[selected]
                    assert download.value.suggested_filename.endswith({"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}[selected])
                    return image.copy()

            choose(png)
            page.get_by_label("Lebar (px)").fill("60")
            assert page.get_by_label("Tinggi (px)").input_value() == "40"
            image = output("resized.png")
            assert image.size == (60, 40) and image.getpixel((0, 0))[3] == 0
            assert 120 <= image.getpixel((30, 20))[3] <= 132
            page.get_by_label("Format hasil").select_option("image/webp")
            assert not page.locator(".is-result a").count(), "Changed settings must invalidate the download"
            image = output("converted.webp")
            assert image.size == (60, 40) and image.getpixel((0, 0))[3] == 0
            page.get_by_label("Format hasil").select_option("image/jpeg")
            page.get_by_label("Warna latar JPG", exact=True).fill("#00ff00")
            image = output("flattened.jpg")
            assert image.mode == "RGB" and image.size == (60, 40)
            assert image.getpixel((0, 0))[1] >= 240 and image.getpixel((0, 0))[0] <= 20
            page.get_by_label("Jaga rasio aspek").uncheck()
            page.get_by_label("Tinggi (px)").fill("25")
            assert output("unlocked.jpg").size == (60, 25)
            print("Resize, locked/unlocked ratio, PNG/WebP alpha, JPG background, real downloads OK", flush=True)

            for width in ["0", "1.5", "9000", ""]:
                page.get_by_label("Lebar (px)").fill(width); process.click()
                page.locator(".is-error").wait_for()
                assert not page.locator(".is-result a").count()
            choose(jpg)
            quality = page.get_by_label("Kualitas", exact=True)
            quality.focus(); quality.press("End"); output("high.jpg")
            quality.focus(); quality.press("Home"); output("low.jpg")
            assert (artifacts / "low.jpg").stat().st_size < (artifacts / "high.jpg").stat().st_size
            print("Invalid dimensions and actual compression sizes OK", flush=True)

            choose(rotated)
            assert page.get_by_label("Lebar (px)").input_value() == "240"
            assert page.get_by_label("Tinggi (px)").input_value() == "320"
            page.get_by_label("Format hasil").select_option("image/png")
            image = output("oriented.png")
            with Image.open(rotated) as original:
                expected = ImageOps.exif_transpose(original)
                assert np.max(np.abs(np.asarray(image.convert("RGB")).astype(int) - np.asarray(expected).astype(int))) <= 3
            for path in [artifacts / "opaque.webp", artifacts / "alpha-False.webp", artifacts / "alpha-True.webp"]:
                choose(path); output("webp-input.webp")
            print("EXIF orientation and lossy/lossless/extended WebP inputs OK", flush=True)

            for path in [artifacts / "animated.png", artifacts / "animated.webp", artifacts / "oversized-dimensions.png", artifacts / "wide.png"]:
                before = page.evaluate("window.__decodes")
                expect(picker).to_be_enabled()
                picker.set_input_files(str(path)); page.locator(".is-error").wait_for()
                assert page.evaluate("window.__decodes") == before
            for name, content in [("empty.png", b""), ("fake.png", b"not an image"),
                                  ("truncated.png", png.read_bytes()[:40]), ("large.png", bytes(20 * 1024 * 1024 + 1))]:
                picker.set_input_files({"name": name, "mimeType": "image/png", "buffer": content})
                page.locator(".is-error").wait_for()
                assert not page.locator(".is-result a").count()
            print("Animated, empty, corrupt, oversized byte/dimension inputs rejected safely OK", flush=True)

            choose(png)
            page.evaluate("() => { HTMLCanvasElement.prototype.toBlob=function(callback){callback(null)}; }")
            process.click(); page.get_by_role("alert").filter(has_text="Ekspor gagal").wait_for()
            page.evaluate("() => { HTMLCanvasElement.prototype.toBlob=function(callback){window.__toBlob.call(this,callback,'image/png')}; }")
            page.get_by_label("Format hasil").select_option("image/webp"); process.click()
            page.get_by_role("alert").filter(has_text="tidak mendukung ekspor").wait_for()
            page.evaluate("() => { HTMLCanvasElement.prototype.toBlob=window.__toBlob; }")
            print("Encoder failure and unsupported format fallback handled without wrong extension OK", flush=True)

            page.evaluate("() => { window.__urlFactory=URL.createObjectURL;URL.createObjectURL=()=>{throw new Error('synthetic unavailable preview')}; }")
            picker.set_input_files(str(png))
            page.locator(".is-error").filter(has_text="Preview belum dapat dibuat").wait_for()
            assert page.evaluate("window.__bitmaps.size") == 1
            page.evaluate("() => { URL.createObjectURL=window.__urlFactory; }")
            choose(artifacts / "20mp.png")
            assert output("20mp-output.png").size == (5000, 4000)
            print("Preview-allocation failure cleanup and real 20MP image roundtrip OK", flush=True)

            page.evaluate("window.__delayDecode=true")
            picker.set_input_files(str(png)); page.wait_for_function("typeof window.__releaseDecode==='function'")
            choose(jpg)
            page.evaluate("window.__releaseDecode()")
            page.wait_for_function("window.__bitmaps.size===1 && window.__urls.size===1")
            assert "photo.jpg" in page.locator(".is-source-name").inner_text()
            page.evaluate("() => { HTMLCanvasElement.prototype.toBlob=function(callback,type,quality){window.__toBlob.call(this,blob=>window.__releaseEncode=()=>callback(blob),type,quality)}; }")
            process.click(); page.wait_for_function("typeof window.__releaseEncode==='function'")
            page.get_by_role("button", name="Hapus & mulai ulang").click()
            page.evaluate("window.__releaseEncode()")
            page.wait_for_function("window.__bitmaps.size===0 && window.__urls.size===0")
            assert process.is_disabled() and not page.locator(".is-result a").count()
            page.evaluate("() => { HTMLCanvasElement.prototype.toBlob=window.__toBlob; }")
            print("Replacement/reset races and bitmap/object URL cleanup OK", flush=True)

            page.goto(url + "/?job=photo-fixture")
            page.get_by_role("button", name="Lihat hasil").click()
            page.get_by_role("link", name="Resize di Image Studio").click()
            page.get_by_role("img", name="Gambar asli", exact=True).wait_for()
            assert "tanpa-latar.png" in page.locator(".is-source-name").inner_text()
            image = output("handoff.png"); assert image.getpixel((0, 0))[3] == 0
            page.screenshot(path=str(artifacts / "desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.get_by_role("button", name="Buka daftar alat", exact=True).click()
            assert page.get_by_role("dialog", name="Navigasi alat kerja", exact=True).get_by_role("link", name="Ringkasan Image Studio", exact=True).is_visible()
            page.get_by_role("button", name="Tutup daftar alat", exact=True).click()
            page.screenshot(path=str(artifacts / "mobile.png"), full_page=True)
            page.goto(url + "/image-studio/?photo_job=missing")
            page.get_by_role("alert").filter(has_text="tidak tersedia").wait_for()
            choose(png); output("recovered.png")

            page.set_viewport_size({"width": 1440, "height": 1000})
            page.locator(".studio-sidebar").get_by_role("link", name="Kompres foto ke batas KB", exact=True).click()
            assert "/image-studio/kompres/" in page.url
            target_process = page.get_by_role("button", name="Kecilkan foto", exact=True)

            def target_choose(path):
                expect(picker).to_be_enabled()
                picker.set_input_files(str(path))
                page.wait_for_function("!document.querySelector('.is-settings fieldset').disabled")
                assert path.name in page.locator(".is-source-name").inner_text()
                assert not page.locator(".is-error").count(), page.locator(".is-error").all_text_contents()

            def target_output(kb, filename):
                target_process.click()
                link = page.get_by_role("link", name="Unduh JPG", exact=True); link.wait_for(timeout=60000)
                assert f"Batas {kb} KB terpenuhi" in page.locator(".is-result").inner_text()
                with page.expect_download() as download:
                    link.click()
                path = artifacts / filename; download.value.save_as(str(path))
                assert 0 < path.stat().st_size <= kb * 1000, (path.stat().st_size, kb)
                with Image.open(path) as image:
                    image.load(); assert image.format == "JPEG" and image.mode == "RGB"
                    assert image.getexif().get(274, 1) == 1
                    return image.copy()

            target_choose(large_jpg)
            image = target_output(500, "target-500kb.jpg")
            assert image.width < 2400 and image.height < 1600
            assert abs(image.height - image.width * 1600 / 2400) <= 1
            assert page.evaluate("window.__urls.size===2 && window.__bitmaps.size===1")
            for kb in [200, 100]:
                page.get_by_role("button", name=f"{kb} KB", exact=True).click()
                assert not page.locator(".is-result a").count()
                image = target_output(kb, f"target-{kb}kb.jpg")
                assert abs(image.height - image.width * 1600 / 2400) <= 1
            print("Automatic 500/200/100 KB: actual JPEG downloads below decimal byte limits, resize and ratio OK", flush=True)

            target_choose(jpg)
            page.get_by_label("Maksimal ukuran (KB)", exact=True).fill("60")
            image = target_output(60, "target-quality-search.jpg")
            assert image.size == (320, 240), "Quality search should preserve dimensions when sufficient"
            target_choose(rotated)
            page.get_by_role("button", name="500 KB", exact=True).click()
            assert target_output(500, "target-oriented.jpg").size == (240, 320)
            target_choose(png)
            image = target_output(500, "target-transparent.jpg")
            assert image.getpixel((0, 0))[0] >= 245 and image.getpixel((0, 0))[1] >= 245
            assert image.size == (120, 80)
            for value in ["0", "-1", "1.5", "20001", ""]:
                page.get_by_label("Maksimal ukuran (KB)", exact=True).fill(value)
                target_process.click()
                page.locator(".is-error").filter(has_text="bilangan bulat").wait_for()
                assert not page.locator(".is-result a").count()
            page.get_by_label("Maksimal ukuran (KB)", exact=True).fill("500")
            target_choose(large_jpg)
            page.evaluate("() => { window.__targetEncodes=0; HTMLCanvasElement.prototype.toBlob=function(callback){window.__targetEncodes++;callback(new Blob([new Uint8Array(700000)],{type:'image/jpeg'}));}; }")
            target_process.click(); page.locator(".is-error").filter(has_text="Target ukuran belum tercapai").wait_for(timeout=60000)
            assert not page.locator(".is-result a").count()
            assert page.evaluate("window.__targetEncodes") <= 24
            page.evaluate("() => { HTMLCanvasElement.prototype.toBlob=window.__toBlob; }")
            print("Quality-only search, EXIF orientation, white transparency background, invalid/unreachable target bounds OK", flush=True)

            page.evaluate("() => { HTMLCanvasElement.prototype.toBlob=function(callback,type,quality){window.__toBlob.call(this,blob=>window.__releaseTarget=()=>callback(blob),type,quality)}; }")
            target_process.click(); page.wait_for_function("typeof window.__releaseTarget==='function'")
            page.get_by_role("button", name="Hapus & mulai ulang", exact=True).click()
            page.evaluate("window.__releaseTarget()")
            page.wait_for_function("window.__bitmaps.size===0 && window.__urls.size===0")
            assert not page.locator(".is-result a").count()
            page.evaluate("() => { HTMLCanvasElement.prototype.toBlob=window.__toBlob; }")
            target_choose(large_jpg)
            target_output(500, "target-final.jpg")
            page.screenshot(path=str(artifacts / "target-desktop.png"), full_page=True)
            for width in [1440, 1024, 768, 390, 320]:
                page.set_viewport_size({"width": width, "height": 900})
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
            page.set_viewport_size({"width": 390, "height": 844})
            page.screenshot(path=str(artifacts / "target-mobile.png"), full_page=True)
            page.reload()
            target_process.wait_for()
            assert target_process.is_disabled() and not page.locator(".is-result a").count()
            assert page.get_by_label("Maksimal ukuran (KB)", exact=True).input_value() == "500"
            assert large_jpg.read_bytes() == large_original
            print("Target reset/cancel cleanup, byte-verified 500KB result, mobile 320–1440 and target-mode reload OK", flush=True)
            assert not errors, errors
            assert not any(method != "GET" for method, _ in requests)
            print("Background-removal handoff, mobile navigation/layout, missing result recovery, no uploads/JS errors OK", flush=True)
            print("Artifacts: " + str(artifacts), flush=True)
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=5)


if __name__ == "__main__":
    main()
