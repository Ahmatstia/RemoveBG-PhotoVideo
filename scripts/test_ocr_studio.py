"""OCR Studio browser regression using real cached models and an isolated API.

Run npm run build, then .venv/Scripts/python.exe -B scripts/test_ocr_studio.py.
Model assets must already be cached in models/easyocr (run OCR once per language).
"""
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def scan(text):
    image = Image.new("RGB", (1400, 400), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 48)
    draw.text((50, 60), text, font=font, fill="black")
    draw.text((50, 160), "Bahasa Indonesia dan English 12345", font=font, fill="black")
    return image


def main():
    assert (ROOT / "apps/web/out/ocr-studio/index.html").is_file(), "Build the web app first."
    for name in ["craft_mlt_25k.pth", "latin_g2.pth", "english_g2.pth"]:
        assert (ROOT / "models/easyocr" / name).is_file(), "Cache the official OCR models first."
    stage = Path(tempfile.mkdtemp(prefix="mytools-ocr-studio-"))
    web = stage / "apps/web"; web.mkdir(parents=True)
    for name in ["run.ps1", "apps/web/package.json"]: shutil.copy2(ROOT / name, stage / name)
    shutil.copytree(ROOT / "apps/api/src/removebg", stage / "apps/api/src/removebg", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "apps/web/out", web / "out")
    (stage / ".venv").symlink_to(ROOT / ".venv", target_is_directory=True)
    (stage / "models").mkdir()
    (stage / "models/easyocr").symlink_to(ROOT / "models/easyocr", target_is_directory=True)
    scratch = stage / "temp"; scratch.mkdir()
    image = stage / "ocr-source.png"; scan("MYTOOLS OCR TEST").save(image)
    original_bytes = image.read_bytes()
    pdf = stage / "scan.pdf"
    scan("HALAMAN SATU").save(pdf, "PDF", save_all=True, append_images=[scan("HALAMAN DUA")], resolution=150)
    assert not any(page.extract_text().strip() for page in PdfReader(pdf).pages), "Fixture must be a scan without a text layer."
    blank = stage / "blank.png"; Image.new("RGB", (600, 300), "white").save(blank)
    broken = stage / "broken.png"; broken.write_bytes(b"synthetic invalid image")
    with socket.socket() as listener: listener.bind(("127.0.0.1", 0)); port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "MYTOOLS_PORT": str(port), "MYTOOLS_OPEN_BROWSER": "0", "TMP": str(scratch), "TEMP": str(scratch),
           "PYTHONPATH": str(stage / "apps/api/src"), "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1"}
    errors = []; external = []
    with (stage / "startup.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen([shutil.which("npm.cmd"), "start"], cwd=web, env=env, stdout=log, stderr=log,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for _ in range(150):
                if process.poll() is not None: raise RuntimeError((stage / "startup.log").read_text())
                try:
                    if requests.get(url + "/api/health", timeout=3).ok: break
                except requests.RequestException: pass
                time.sleep(1)
            else: raise RuntimeError("Isolated OCR API startup timed out")
            print("Isolated production npm start / real OCR API OK", flush=True)
            with sync_playwright() as pw, pw.chromium.launch(channel="chrome", headless=True) as browser:
                context = browser.new_context(viewport={"width": 1440, "height": 1000}, permissions=["clipboard-read", "clipboard-write"])
                def network(route):
                    if route.request.url.startswith((url + "/", "blob:", "data:")): route.continue_()
                    else: external.append(route.request.url); route.abort()
                context.route("**/*", network)
                page = context.new_page(); page.set_default_timeout(25000)
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url + "/ocr-studio/")
                picker = page.get_by_label("Pilih sumber OCR", exact=True)
                start = page.get_by_role("button", name="Mulai OCR", exact=True)
                editor = page.locator("#ocr-text")
                assert start.is_disabled()

                def upload(path):
                    page.wait_for_function("!document.querySelector('.oc-upload input').disabled")
                    picker.set_input_files(str(path))
                    try:
                        page.wait_for_function("document.querySelector('.oc-source-meta') || document.querySelector('.oc-error')")
                    except Exception:
                        print("Upload UI diagnostic: " + page.url + " / errors=" + repr(errors) + " / " + page.locator("body").inner_text(), flush=True)
                        page.screenshot(path=str(stage / "upload-failure.png"), full_page=True)
                        raise
                    assert page.locator(".oc-source-meta").count(), page.locator(".oc-main").inner_text()
                    page.wait_for_function("!document.querySelector('.oc-upload input').disabled")
                    assert not page.locator(".oc-error").count(), page.locator(".oc-error").all_text_contents()

                def run():
                    start.click()
                    page.wait_for_function("document.querySelector('#ocr-text') || document.querySelector('.oc-error')", timeout=180000)
                    assert editor.count(), page.locator(".oc-main").inner_text()
                    assert not page.locator(".oc-error").count(), page.locator(".oc-error").all_text_contents()
                    return page.url.split("job=")[1]

                upload(image)
                photo_id = run()
                text = editor.input_value()
                assert "MYTOOLS OCR TEST" in text and "12345" in text, text
                original = requests.get(url + f"/api/jobs/{photo_id}/files/json", timeout=10).content
                corrected = "Koreksi cafe: bahasa Indonesia dan English 12345"
                editor.fill(corrected)
                assert picker.is_disabled()
                page.get_by_role("button", name="Simpan koreksi", exact=True).click()
                page.get_by_text("Koreksi tersimpan di PC ini.", exact=True).wait_for()
                page.reload(); editor.wait_for()
                assert editor.input_value() == corrected
                assert requests.get(url + f"/api/jobs/{photo_id}/files/json", timeout=10).content == original
                page.get_by_role("button", name="Salin halaman", exact=True).click()
                page.get_by_text("Teks halaman disalin.", exact=True).wait_for()
                assert page.evaluate("navigator.clipboard.readText()") == corrected
                with page.expect_download() as download: page.get_by_role("button", name="Unduh TXT", exact=True).click()
                result = stage / "corrected.txt"; download.value.save_as(str(result))
                assert corrected in result.read_text(encoding="utf-8")
                print("Real Indonesian image OCR -> correction persistence/reload -> original evidence unchanged -> clipboard/TXT OK", flush=True)

                def fail_save(route): route.fulfill(status=507, json={"detail": "Gangguan disk sintetis; koreksi belum tersimpan."})
                page.route("**/ocr-corrections", lambda route: fail_save(route) if route.request.method == "PUT" else route.continue_())
                editor.fill("Unsent correction remains editable")
                page.get_by_role("button", name="Simpan koreksi", exact=True).click()
                page.locator(".oc-error").filter(has_text="Gangguan disk sintetis").wait_for()
                assert editor.input_value() == "Unsent correction remains editable"
                with page.expect_download() as download: page.get_by_role("button", name="Unduh TXT", exact=True).click()
                pending = stage / "pending.txt"; download.value.save_as(str(pending))
                assert "Unsent correction" in pending.read_text()
                page.unroute("**/ocr-corrections")
                page.get_by_role("button", name="Simpan koreksi", exact=True).click()
                page.get_by_text("Koreksi tersimpan di PC ini.", exact=True).wait_for()
                page.get_by_role("button", name="Pulihkan teks OCR asli", exact=True).click()
                assert editor.input_value() == text
                page.get_by_role("button", name="Buang perubahan", exact=True).click()
                assert editor.input_value() == "Unsent correction remains editable"
                print("Failed save preserves editor/export and retries safely; restore/discard does not overwrite original OCR OK", flush=True)

                token = requests.get(url + "/api/session-token", timeout=10).json()["token"]
                with pdf.open("rb") as source:
                    probe = requests.post(url + "/api/uploads", headers={"X-MyTools-Token": token}, data={"kind": "ocr"}, files={"file": (pdf.name, source, "application/pdf")}, timeout=25)
                assert probe.status_code == 200, probe.text
                requests.delete(url + "/api/uploads/" + probe.json()["id"], headers={"X-MyTools-Token": token}, timeout=10).raise_for_status()
                print("PDF upload/preview after real image OCR and corrections OK", flush=True)
                upload(pdf)
                page.get_by_label("Bahasa", exact=False).select_option("en")
                page.get_by_label("Halaman PDF", exact=False).fill("2,1")
                pdf_id = run()
                assert "HALAMAN DUA" in editor.input_value(), editor.input_value()
                assert page.get_by_role("img", name="Sumber OCR halaman 2", exact=True).is_visible()
                page.get_by_label("Halaman hasil", exact=False).select_option("1")
                assert "HALAMAN SATU" in editor.input_value(), editor.input_value()
                page.reload(); editor.wait_for()
                assert "HALAMAN DUA" in editor.input_value()
                page.screenshot(path=str(stage / "ocr-desktop.png"), full_page=True)
                for width in [1024, 768, 390, 320]:
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
                page.set_viewport_size({"width": 390, "height": 844})
                page.screenshot(path=str(stage / "ocr-mobile.png"), full_page=True)
                print("Real English OCR on two-page PDF scan, selected order 2,1, per-page previews and mobile layouts OK", flush=True)

                upload(blank); run()
                assert editor.input_value() == ""
                assert page.get_by_role("button", name="Salin halaman", exact=True).is_disabled()
                page.get_by_text("Tidak ada teks terdeteksi", exact=False).wait_for()
                editor.fill("Manual correction on blank page")
                page.get_by_role("button", name="Simpan koreksi", exact=True).click()
                page.get_by_text("Koreksi tersimpan di PC ini.", exact=True).wait_for()
                picker.set_input_files(str(broken))
                page.locator(".oc-error").wait_for()
                assert editor.input_value() == "Manual correction on blank page"
                page.goto(url + "/ocr-studio/?job=missing")
                page.locator(".oc-error").wait_for()
                upload(image)
                assert not errors, errors
                assert not external, external
                assert image.read_bytes() == original_bytes
                print("Blank-page handling, corrupt/missing source recovery, sources unchanged and no external browser traffic/JS errors OK", flush=True)
                print("Artifacts: " + str(stage), flush=True)
        finally:
            if process.poll() is None:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


if __name__ == "__main__":
    main()
