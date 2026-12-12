"""End-to-end PDF Studio test using an isolated copy and real local API.

Run npm run build, then .venv/Scripts/python.exe -B scripts/test_pdf_studio.py.
Only synthetic inputs are uploaded; the running user application is untouched.
"""
import io
import os
import shutil
import socket
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

import requests
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def fixture_pdf(path, widths, prefix):
    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")}))
    for index, width in enumerate(widths):
        page = writer.add_blank_page(width=width, height=320)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject(); stream.set_data(f"0.1 0.5 0.4 rg 20 30 100 100 re f BT /F1 18 Tf 20 270 Td ({prefix} {index + 1}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)


def main():
    assert (ROOT / "apps/web/out/pdf-studio/index.html").is_file(), "Build the web app first."
    stage = Path(tempfile.mkdtemp(prefix="mytools-pdf-studio-"))
    web = stage / "apps/web"; web.mkdir(parents=True)
    for name in ["run.ps1", "apps/web/package.json"]:
        shutil.copy2(ROOT / name, stage / name)
    shutil.copytree(ROOT / "apps/api/src/removebg", stage / "apps/api/src/removebg", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "apps/web/out", web / "out")
    (stage / ".venv").symlink_to(ROOT / ".venv", target_is_directory=True)
    scratch = stage / "temp"; scratch.mkdir()
    first = stage / "a.pdf"; second = stage / "b.pdf"
    fixture_pdf(first, [240, 250, 260], "Alpha"); fixture_pdf(second, [210, 220], "Beta")
    original = first.read_bytes()
    png = stage / "photo.png"; Image.new("RGBA", (200, 100), (200, 20, 30, 128)).save(png)
    jpg = stage / "photo.jpg"; Image.new("RGB", (100, 200), "blue").save(jpg)
    bad = stage / "broken.pdf"; bad.write_bytes(b"synthetic invalid PDF")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0)); port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "MYTOOLS_PORT": str(port), "MYTOOLS_OPEN_BROWSER": "0", "TMP": str(scratch), "TEMP": str(scratch),
           "PYTHONPATH": str(stage / "apps/api/src"), "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1"}
    errors = []; external = []
    with (stage / "startup.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(stage / "run.ps1"), "-Mode", "Use"], cwd=web, env=env, stdout=log, stderr=log,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for _ in range(150):
                if process.poll() is not None: raise RuntimeError((stage / "startup.log").read_text())
                try:
                    if requests.get(url + "/api/health", timeout=3).ok: break
                except requests.RequestException: pass
                time.sleep(1)
            else: raise RuntimeError("Isolated API startup timed out")
            print("production npm start / FastAPI / static PDF Studio route OK", flush=True)
            with sync_playwright() as pw, pw.chromium.launch(channel="chrome", headless=True) as browser:
                context = browser.new_context(viewport={"width": 1440, "height": 1000})

                def network(route):
                    if route.request.url.startswith((url + "/", "blob:", "data:")): route.continue_()
                    else: external.append(route.request.url); route.abort()
                context.route("**/*", network)
                page = context.new_page(); page.set_default_timeout(25000)
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("dialog", lambda dialog: dialog.accept())
                page.goto(url + "/pdf-studio/")
                assert page.locator(".tc-tool").count() == 11

                def tool(label):
                    if page.locator(".studio-sidebar").is_visible():
                        page.locator(".studio-sidebar").get_by_role("link", name=label, exact=True).click()
                    else:
                        page.get_by_role("button",name="Buka daftar alat",exact=True).click()
                        page.get_by_role("dialog",name="Navigasi alat kerja",exact=True).get_by_role("link",name=label,exact=True).click()

                def upload(paths):
                    expect(page.get_by_label("Pilih file PDF Studio", exact=True)).to_be_enabled()
                    page.get_by_label("Pilih file PDF Studio", exact=True).set_input_files([str(path) for path in paths])
                    page.wait_for_function("!document.querySelector('.ps-upload input').disabled")
                    expect(page.locator(".ps-files li")).to_have_count(len(paths))

                def output(label, name):
                    page.get_by_role("button", name="Proses " + label, exact=True).click()
                    page.wait_for_function("['Selesai','Gagal','Dibatalkan'].includes(document.querySelector('.ps-job b')?.textContent)", timeout=90000)
                    assert page.locator(".ps-job b").inner_text() == "Selesai", page.locator(".ps-output").inner_text()
                    page.locator(".ps-result a").wait_for(timeout=90000)
                    with page.expect_download() as download: page.locator(".ps-result a").click()
                    path = stage / name; download.value.save_as(str(path))
                    assert not page.locator(".ps-error").count(), page.locator(".ps-error").all_text_contents()
                    return path

                tool("Gabung PDF"); upload([first, second])
                page.get_by_role("button", name="Naikkan b.pdf", exact=True).click()
                merged = output("Gabung PDF", "merged.pdf")
                assert [p.extract_text().strip() for p in PdfReader(merged).pages] == ["Beta 1", "Beta 2", "Alpha 1", "Alpha 2", "Alpha 3"]
                assert "job=" in page.url
                page.reload(); page.locator(".ps-result a").wait_for()
                assert page.locator(".ps-result-preview").is_visible()
                print("Real multi-upload -> file reorder -> merged content -> preview/download -> reload persistence OK", flush=True)

                for label, selection, expected in [
                    ("Ambil halaman", "3,1", ["Alpha 3", "Alpha 1"]),
                    ("Atur urutan", "3,1,2", ["Alpha 3", "Alpha 1", "Alpha 2"]),
                    ("Hapus halaman", "2", ["Alpha 1", "Alpha 3"]),
                ]:
                    tool(label); upload([first]); page.locator(".ps-options input").fill(selection)
                    result = output(label, label.split()[0] + ".pdf")
                    assert [p.extract_text().strip() for p in PdfReader(result).pages] == expected
                tool("Putar halaman"); upload([first]); page.locator(".ps-options input").fill("2")
                rotated = output("Putar halaman", "rotated.pdf")
                assert [p.rotation for p in PdfReader(rotated).pages] == [0, 90, 0]
                tool("Pisah PDF"); upload([first]); page.locator(".ps-options input").fill("1-2,3")
                split = output("Pisah PDF", "split.zip")
                with zipfile.ZipFile(split) as archive:
                    assert [len(PdfReader(io.BytesIO(archive.read(name))).pages) for name in archive.namelist()] == [2, 1]
                print("Extract, full reorder, delete, targeted rotation and split ZIP actual contents OK", flush=True)

                tool("Gambar ke PDF"); upload([png, jpg])
                from_images = output("Gambar ke PDF", "images.pdf")
                assert len(PdfReader(from_images).pages) == 2
                tool("Kompres PDF"); upload([from_images])
                page.get_by_label("Mode kompresi", exact=False).select_option("balanced")
                compressed = output("Kompres PDF", "compressed.pdf")
                assert compressed.stat().st_size <= from_images.stat().st_size and len(PdfReader(compressed).pages) == 2
                tool("PDF ke gambar"); upload([first]); page.locator(".ps-options input").fill("1,3")
                page.get_by_label("Format gambar", exact=False).select_option("jpg")
                page.get_by_label("Resolusi", exact=False).select_option("72")
                rendered = output("PDF ke gambar", "images.zip")
                with zipfile.ZipFile(rendered) as archive:
                    assert archive.namelist() == ["halaman-001.jpg", "halaman-003.jpg"]
                    with Image.open(io.BytesIO(archive.read(archive.namelist()[0]))) as image:
                        assert image.size == (240, 320)
                        image.save(stage / "rendered-page.png")
                print("Image-to-PDF, real balanced compression, PDF-to-JPG ZIP and rendering dimensions OK", flush=True)

                tool("Hapus halaman"); upload([first]); page.locator(".ps-options input").fill("1-3")
                page.get_by_role("button", name="Proses Hapus halaman", exact=True).click()
                page.locator(".ps-input .ps-error").filter(has_text="Sisakan").wait_for()
                page.locator(".ps-options input").fill("2"); output("Hapus halaman", "recovery.pdf")
                tool("Ambil halaman")
                expect(page.get_by_label("Pilih file PDF Studio", exact=True)).to_be_enabled()
                page.get_by_label("Pilih file PDF Studio", exact=True).set_input_files(str(bad))
                page.locator(".ps-input .ps-error").wait_for()
                upload([first]); page.locator(".ps-options input").fill("1"); output("Ambil halaman", "final.pdf")
                page.screenshot(path=str(stage / "pdf-desktop.png"), full_page=True)
                for width in [1024, 768, 390, 320]:
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
                page.set_viewport_size({"width": 390, "height": 844})
                page.screenshot(path=str(stage / "pdf-mobile.png"), full_page=True)
                assert first.read_bytes() == original
                assert not errors, errors
                assert not external, external
                print("Invalid ranges/file recovery, widths 320–1440, source unchanged, no external traffic/JS errors OK", flush=True)
                print("Artifacts: " + str(stage), flush=True)
        finally:
            if process.poll() is None:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


if __name__ == "__main__":
    main()
