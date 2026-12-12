"""Real browser PNG pixel/metadata verification, UI failure and in-memory handoff tests.

Only generated images and synthetic API responses on an isolated static server.
"""
import io
import subprocess
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from PIL import Image, PngImagePlugin
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps/web/out"


class StaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def model_checks(stage):
    compiled = stage / "compiled"
    subprocess.run([str(ROOT / "apps/web/node_modules/.bin/tsc.cmd"), str(ROOT / "apps/web/features/privacy-redactor/redaction.ts"),
                    "--outDir", str(compiled), "--target", "ES2022", "--module", "commonjs", "--lib", "DOM,ES2022", "--skipLibCheck"], check=True, capture_output=True)
    checks = compiled / "checks.cjs"
    checks.write_text("""const assert=require('node:assert/strict');const {pixelRect,paintRedactions}=require('./privacy-redactor/redaction.js');
assert.deepEqual(pixelRect(20.9,30.9,10.1,5.1,100,100),{x:10,y:5,width:11,height:26});
assert.deepEqual(pixelRect(-20,-30,101,120,100,100),{x:0,y:0,width:100,height:100});
assert.equal(pixelRect(101,101,105,110,100,100),null);assert.equal(pixelRect(NaN,1,5,10,100,100),null);
const bitmap={width:100,height:100};assert.throws(()=>paintRedactions({},bitmap,Array(201).fill({x:0,y:0,width:1,height:1})),/200/);
for(const r of [{x:0,y:0,width:0,height:1},{x:99,y:1,width:2,height:1},{x:.1,y:0,width:1,height:1}])assert.throws(()=>paintRedactions({},bitmap,[r]),/tidak valid/);
console.log('Redaction geometry: outward rounding, reverse drag, bounds, invalid rectangles and mask count OK');
""", encoding="utf-8")
    result = subprocess.run(["node", str(checks)], capture_output=True, text=True, check=True)
    print(result.stdout.strip(), flush=True)


def main():
    assert (OUT / "sensor-data-pribadi/index.html").is_file(), "Run build:local first"
    stage = Path(tempfile.mkdtemp(prefix="mytools-redaction-")); print("Artifacts: " + str(stage), flush=True)
    model_checks(stage)
    pixels = np.random.default_rng(28).integers(0, 256, (240, 400, 4), dtype=np.uint8); pixels[:, :, 3] = 255
    pixels[200:, 300:, :] = [180, 40, 210, 0]
    image = Image.fromarray(pixels); info = PngImagePlugin.PngInfo(); info.add_text("private-note", "SYNTHETIC_PRIVATE_METADATA_DO_NOT_COPY")
    buffer = io.BytesIO(); image.save(buffer, "PNG", pnginfo=info); png = buffer.getvalue()
    fixture = stage / "source.png"; fixture.write_bytes(png)
    expected = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image)
    exif = Image.Exif(); exif[274] = 6
    rotated = stage / "orientation.jpg"; Image.new("RGB", (400, 240), "green").save(rotated, exif=exif)
    invalid = stage / "invalid.png"; invalid.write_bytes(b"not-an-image")
    source_copy = fixture.read_bytes(); errors = []; requests = []; external = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticHandler, directory=str(OUT)))
    threading.Thread(target=server.serve_forever, daemon=True).start(); url = f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as pw, pw.chromium.launch(channel="chrome", headless=True) as browser:
            context = browser.new_context(viewport={"width": 1440, "height": 1050}, accept_downloads=True)
            context.on("page", lambda p: (p.on("pageerror", lambda error: errors.append(str(error))), p.on("dialog", lambda d: d.accept())))
            def route_request(route):
                request = route.request; path = urlsplit(request.url).path; requests.append((request.method, path))
                if not request.url.startswith(url + "/"): external.append(request.url); route.abort(); return
                if path in ("/api/health", "/api/languages", "/api/jobs", "/api/session-token"):
                    route.fulfill(json={"jobs": [], "languages": ["Auto"], "token": "synthetic", "ready": True})
                elif path == "/api/uploads" and request.method == "POST":
                    route.fulfill(json={"id": "redaction-scan", "filename": "source.png", "preview_url": "/api/fixture.png", "details": {"width": 400, "height": 240, "size": len(png)}})
                elif path in ("/api/fixture.png", "/api/uploads/redaction-scan/scan-preview"): route.fulfill(body=png, content_type="image/png")
                elif path.startswith("/api/"): route.fulfill(status=404, json={"detail": "Synthetic missing file"})
                else: route.continue_()
            context.route("**/*", route_request)
            page = context.new_page(); page.goto(url + "/sensor-data-pribadi/")
            picker = page.get_by_label("Pilih gambar untuk disensor", exact=True)
            expect(picker).to_be_enabled(); picker.set_input_files(str(fixture)); expect(page.get_by_label("Pratinjau sensor", exact=True)).to_be_visible()
            page.locator(".rd-coordinates summary").click()
            def add(x, y, w, h):
                for label, value in [("Kiri (px)", x), ("Atas (px)", y), ("Lebar (px)", w), ("Tinggi (px)", h)]: page.get_by_label(label, exact=True).fill(str(value))
                page.get_by_role("button", name="Tambahkan area sensor", exact=True).click()
            add(20, 30, 150, 40)
            process = page.get_by_role("button", name="Buat & periksa hasil sensor", exact=True)
            process.click(); result = page.get_by_role("region", name="Hasil sensor", exact=True); expect(result).to_be_visible()
            assert result.get_by_role("link", name="Unduh PNG tersensor", exact=True).count() == 0
            result.get_by_role("checkbox").check()
            with page.expect_download() as pending: result.get_by_role("link", name="Unduh PNG tersensor", exact=True).click()
            output = stage / pending.value.suggested_filename; assert output.name == "gambar-tersensor.png"; pending.value.save_as(str(output))
            with Image.open(output) as redacted:
                actual = np.asarray(redacted.convert("RGBA")); assert actual.shape == (240, 400, 4)
                assert np.all(actual[30:70, 20:170] == [0, 0, 0, 255])
                assert np.array_equal(actual[100:180, 200:280], np.asarray(expected)[100:180, 200:280])
                assert np.all(actual[210:, 310:] == [255, 255, 255, 255])
                assert not redacted.getexif() and not redacted.info.get("private-note")
            assert b"SYNTHETIC_PRIVATE_METADATA_DO_NOT_COPY" not in output.read_bytes()
            assert fixture.read_bytes() == source_copy
            # New pointer edits invalidate an older downloadable result immediately.
            area = page.get_by_label("Area penandaan sensor", exact=True); area.scroll_into_view_if_needed(); bounds = area.bounding_box()
            page.mouse.move(bounds["x"] + bounds["width"] * .8, bounds["y"] + bounds["height"] * .8); page.mouse.down()
            expect(result).not_to_be_visible()
            page.mouse.move(bounds["x"] + bounds["width"] * .6, bounds["y"] + bounds["height"] * .6); page.mouse.up()
            expect(page.locator(".rd-editor-head")).to_contain_text("2/200")
            page.get_by_role("button", name="Urungkan", exact=True).click(); expect(page.locator(".rd-editor-head")).to_contain_text("1/200")
            page.get_by_role("button", name="Ulangi", exact=True).click(); expect(page.locator(".rd-editor-head")).to_contain_text("2/200")
            # Fail closed when PNG encoding fails or silently makes masks transparent/white.
            page.evaluate("() => { window.originalToBlob=HTMLCanvasElement.prototype.toBlob; }")
            for mode in ("null", "transparent", "white"):
                page.evaluate("""mode=>{HTMLCanvasElement.prototype.toBlob=function(callback,type,quality){if(mode==='null'){callback(null);return;}const fake=document.createElement('canvas');fake.width=this.width;fake.height=this.height;if(mode==='white'){const c=fake.getContext('2d');c.fillStyle='white';c.fillRect(0,0,fake.width,fake.height);}window.originalToBlob.call(fake,callback,type,quality);};}""", mode)
                process.click(); expect(page.locator('[role="alert"]:not(#__next-route-announcer__)')).to_be_visible(); expect(result).not_to_be_visible()
            page.evaluate("() => { HTMLCanvasElement.prototype.toBlob=window.originalToBlob; }")
            process.click(); expect(result).to_be_visible(); result.get_by_role("checkbox").check()
            # Invalid replacement must preserve the current editable source and areas.
            picker.set_input_files(str(invalid)); expect(page.locator('[role="alert"]:not(#__next-route-announcer__)')).to_be_visible(); expect(page.locator(".rd-editor-head")).to_contain_text("2/200")
            # Real browser touch events exercise capture and cancellation (no physical device).
            area.scroll_into_view_if_needed(); bounds = area.bounding_box(); touch = context.new_cdp_session(page)
            start = {"x": bounds["x"] + bounds["width"] * .1, "y": bounds["y"] + bounds["height"] * .45}
            end = {"x": bounds["x"] + bounds["width"] * .45, "y": bounds["y"] + bounds["height"] * .55}
            touch.send("Input.dispatchTouchEvent", {"type":"touchStart", "touchPoints":[start]})
            touch.send("Input.dispatchTouchEvent", {"type":"touchMove", "touchPoints":[end]})
            touch.send("Input.dispatchTouchEvent", {"type":"touchCancel", "touchPoints":[]})
            expect(page.locator(".rd-editor-head")).to_contain_text("2/200")
            touch.send("Input.dispatchTouchEvent", {"type":"touchStart", "touchPoints":[start]})
            touch.send("Input.dispatchTouchEvent", {"type":"touchMove", "touchPoints":[end]})
            touch.send("Input.dispatchTouchEvent", {"type":"touchEnd", "touchPoints":[]})
            expect(page.locator(".rd-editor-head")).to_contain_text("3/200"); touch.detach()
            process.click(); expect(result).to_be_visible()
            page.get_by_label("Perbesaran gambar sensor", exact=True).select_option("actual")
            assert page.locator(".rd-image").evaluate("n=>n.getBoundingClientRect().width") == 400
            page.screenshot(path=str(stage / "redaction-desktop.png"), full_page=True)
            for width in (320, 390, 768, 1024, 1440):
                page.set_viewport_size({"width": width, "height": 950}); assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), width
            page.set_viewport_size({"width": 390, "height": 900}); page.screenshot(path=str(stage / "redaction-mobile.png"), full_page=True)
            assert not any(method != "GET" for method, _ in requests), requests
            # EXIF orientation is decoded before both preview and rectangle coordinates.
            picker.set_input_files(str(rotated)); expect(page.locator(".rd-editor-head")).to_contain_text("240 × 400")
            add(0, 0, 240, 400); process.click(); expect(result).to_be_visible()
            result.get_by_role("checkbox").check()
            with page.expect_download() as pending: result.get_by_role("link", name="Unduh PNG tersensor", exact=True).click()
            full = stage / "full-mask.png"; pending.value.save_as(str(full))
            with Image.open(full) as all_black: assert np.all(np.asarray(all_black.convert("RGBA")) == [0, 0, 0, 255])
            print("Redaction: real PNG pixels/opacity, metadata removal, unchanged source, reverse drag, undo/redo, stale-result protection, encode/opacity failures, EXIF/full masks and 320–1440 layouts OK", flush=True)
            # Result transfer uses two same-origin tabs and no persistent storage/upload.
            origin = context.new_page(); origin.goto(url + "/image-studio/resize/")
            expect(origin.locator('input[type=file]').first).to_be_enabled(); origin.locator('input[type=file]').first.set_input_files(str(fixture)); origin.get_by_role("button", name="Buat hasil", exact=True).click()
            button = origin.get_by_role("button", name="Sensor data pribadi pada hasil ini", exact=True); expect(button).to_be_visible()
            before = len([r for r in requests if r[0] != "GET"])
            with origin.expect_popup() as popup: button.click()
            transferred = popup.value; expect(transferred.get_by_label("Pratinjau sensor", exact=True)).to_be_visible()
            assert transferred.locator("canvas").evaluate("n=>[n.width,n.height]") == [400, 240]
            assert "import=" not in transferred.url
            assert len([r for r in requests if r[0] != "GET"]) == before
            assert transferred.evaluate("localStorage.length+sessionStorage.length") == 0
            transferred.reload(); expect(transferred.get_by_role("heading", name="Bagikan gambar dengan data yang sudah ditutup.")).to_be_visible()
            origin.evaluate("window.open=()=>null"); button.click(); expect(origin.locator('[role="alert"]:not(#__next-route-announcer__)')).to_contain_text("diblokir")
            # Scanner forwards only the active preview; PDF and other pages stay untouched.
            scanner = context.new_page(); scanner.goto(url + "/scan-dokumen/"); scanner.locator('input[type=file]').first.set_input_files(str(fixture))
            forward = scanner.get_by_role("button", name="Sensor gambar pratinjau halaman aktif", exact=True); expect(forward).to_be_enabled(timeout=30000)
            with scanner.expect_popup() as popup: forward.click()
            expect(popup.value.get_by_label("Pratinjau sensor", exact=True)).to_be_visible()
            assert not errors, errors; assert not external, external
            assert not any(method == "POST" and path == "/api/jobs" for method, path in requests)
            print("Image Studio/scanner handoff: actual image, memory-only/no uploads, popup failure, reload privacy and no processing jobs/JS errors/external traffic OK", flush=True)
    finally:
        server.shutdown(); server.server_close()


if __name__ == "__main__":
    main()
