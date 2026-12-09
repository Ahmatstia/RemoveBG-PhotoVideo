"""Search, navigation and media-workspace regressions on an isolated static server.

Build first; uses only synthetic API responses and a generated image.
"""
import io
import subprocess
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps/web/out"


class StaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def model_checks(stage):
    compiled = stage / "compiled"
    subprocess.run([str(ROOT / "apps/web/node_modules/.bin/tsc.cmd"), str(ROOT / "apps/web/features/tool-catalog/catalog.ts"),
                    "--outDir", str(compiled), "--target", "ES2020", "--module", "commonjs", "--skipLibCheck"], check=True, capture_output=True)
    checks = compiled / "checks.cjs"
    checks.write_text("""const assert=require('node:assert/strict');const {TOOL_CATALOG,TOOL_CATEGORIES,findTools,normalizeSearch}=require('./catalog.js');
assert.equal(new Set(TOOL_CATALOG.map(t=>t.id)).size,TOOL_CATALOG.length);
assert.equal(findTools('   ').length,TOOL_CATALOG.length);
assert.equal(normalizeSearch(' FÓTO, 500 KB! '),'foto 500kb');
for(const [query,id] of [['foto 500 KB','photo-size'],['500kb','photo-size'],['cara saya ingin mengecilkan foto','photo-size'],['gabung PDF','pdf'],['ambil teks','ocr'],['rekam presentasi','presentation'],['ttd','signature'],['subtitle','transcription'],['ulasan shopee','scraping']])assert.ok(findTools(query).some(t=>t.id===id),query);
assert.deepEqual(findTools('alatbelumtersedia'),[]);assert.deepEqual(findTools('shopee','Dokumen'),[]);
for(const category of TOOL_CATEGORIES)assert.ok(findTools('',category).every(t=>t.category===category));
for(const tool of TOOL_CATALOG){assert.equal(tool.steps.length,3);assert.ok(tool.steps.every(s=>s.trim()));assert.ok(tool.href.startsWith('/')&&!tool.href.startsWith('//'));}
console.log('Catalog model: aliases, Unicode, units, multiword/category/empty search and entries OK');
""", encoding="utf-8")
    result = subprocess.run(["node", str(checks)], check=True, capture_output=True, text=True)
    print(result.stdout.strip(), flush=True)


def main():
    assert (OUT / "index.html").is_file(), "Run npm run build first."
    stage = Path(tempfile.mkdtemp(prefix="mytools-catalog-"))
    print("Artifacts: " + str(stage), flush=True)
    model_checks(stage)
    image = io.BytesIO(); Image.new("RGB", (80, 60), (50, 140, 95)).save(image, format="PNG")
    png = image.getvalue()
    mutations = []; errors = []; external = []
    fixture = {"id": "catalog-running", "kind": "video", "state": "running", "progress": .2,
               "message": "Pekerjaan sintetis aktif", "error": None, "logs": [], "result": None}
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticHandler, directory=str(OUT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as pw, pw.chromium.launch(channel="chrome", headless=True) as browser:
            context = browser.new_context(viewport={"width": 1440, "height": 1000})

            def route_request(route):
                request = route.request; address = urlsplit(request.url)
                if not request.url.startswith(url + "/"):
                    external.append(request.url); route.abort(); return
                if request.method != "GET": mutations.append((request.method, address.path))
                if address.path == "/api/health": route.fulfill(json={"gpu": "Synthetic", "ready": True})
                elif address.path == "/api/languages": route.fulfill(json={"languages": ["Auto", "Indonesian"]})
                elif address.path == "/api/jobs": route.fulfill(json={"jobs": []})
                elif address.path == "/api/session-token": route.fulfill(json={"token": "synthetic-local-session"})
                elif address.path == "/api/jobs/catalog-running": route.fulfill(json=fixture)
                elif address.path == "/api/uploads" and request.method == "POST":
                    route.fulfill(json={"id": "catalog-image", "kind": "photo", "filename": "synthetic.png", "preview_url": "/api/preview.png", "details": {"width": 80, "height": 60}})
                elif address.path == "/api/preview.png": route.fulfill(body=png, content_type="image/png")
                elif address.path.startswith("/api/uploads/") and request.method == "DELETE": route.fulfill(json={"ok": True})
                elif address.path.startswith("/api/"): route.fulfill(status=404, json={"detail": "Synthetic missing result"})
                else: route.continue_()

            context.route("**/*", route_request)
            context.on("page", lambda page: page.on("pageerror", lambda reason: errors.append(str(reason))))
            page = context.new_page(); page.goto(url + "/")
            catalog = page.locator("#tool-catalog"); search = page.get_by_role("searchbox", name="Cari alat atau kebutuhan", exact=True)
            expect(search).to_be_visible(); count = page.locator(".tc-tool").count(); assert count == 17
            links = page.locator(".tc-open").evaluate_all("nodes=>nodes.map(n=>({id:n.closest('article').dataset.tool,href:n.getAttribute('href')}))")
            for query, tool in [("FÓTO 500 KB", "photo-size"), ("gabung PDF", "pdf"), ("ambil teks", "ocr"), ("ttd", "signature")]:
                search.fill(query); expect(page.locator(f'[data-tool="{tool}"]')).to_be_visible()
            search.fill("ulasan shopee")
            page.get_by_role("button", name="Dokumen", exact=False).filter(has_text="Dokumen").click()
            expect(page.get_by_role("heading", name="Belum ada alat yang cocok")).to_be_visible()
            page.get_by_role("button", name="Hapus filter dan lihat semua alat").click()
            expect(search).to_be_focused(); assert page.locator(".tc-tool").count() == count
            search.fill("pdf")
            page.get_by_role("button", name="Hapus pencarian", exact=True).click(); expect(search).to_have_value("")
            page.get_by_role("button", name="foto 500 KB", exact=True).click()
            expect(search).to_have_value("foto 500 KB"); assert page.locator(".tc-tool").count() == 1
            # Keyboard activation of a result uses a normal link, without form submission.
            search.press("Enter"); assert not mutations
            page.locator('.tc-open').focus(); page.keyboard.press("Enter")
            expect(page).to_have_url(url + "/image-studio/?mode=target")
            expect(page.get_by_role("button", name="Batas ukuran file", exact=True)).to_have_attribute("aria-pressed", "true")
            page.goto(url + "/"); expect(search).to_be_visible()
            for item in page.locator(".tc-guide").all():
                item.locator("summary").click(); assert item.locator("li").count() == 3; item.locator("summary").click()
            assert not mutations, mutations
            # All catalog destinations are actual existing pages/modes; no processing is started.
            expected = {"photo-size": "Image Studio", "pdf": "PDF Studio", "signature": "Isi & tanda tangan PDF", "practice": "Studio Presentasi", "image": "Image Studio", "scan": "Scan Dokumen", "ocr": "OCR Studio", "pdf-editor": "Isi & tanda tangan PDF", "presentation": "Studio Presentasi", "video-studio": "Video Studio", "audio-studio": "Audio Studio", "photo": "Hapus latar foto", "video": "Hapus latar video", "transcription": "Transkripsi", "download": "Unduh media", "analysis": "Pahami ulasan sebelum memilih produk."}
            destination = context.new_page()
            for link in links:
                response = destination.goto(url + link["href"]); assert response.status == 200, link
                if link["id"] in expected: expect(destination.get_by_role("heading", name=expected[link["id"]], exact=True)).to_be_visible()
                else: expect(destination.locator("main")).to_be_visible()
                if link["id"] == "signature": expect(destination.locator("#buat-tanda-tangan")).to_be_visible()
                if link["id"] == "practice": expect(destination.get_by_role("region", name="Latihan presentasi", exact=True)).to_be_visible()
                if link["id"] == "photo-size": expect(destination.get_by_role("button", name="Batas ukuran file", exact=True)).to_have_attribute("aria-pressed", "true")
            destination.close()
            # Searching/filtering while a photo is selected never clears it or calls mutations.
            search.fill("hapus latar foto"); page.locator('[data-tool="photo"] .tc-open').click()
            expect(page.locator("#media-workspace")).to_be_focused(); assert "tool=photo" in page.url
            pending_upload = []
            def hold_upload(route):
                mutations.append((route.request.method, "/api/uploads")); pending_upload.append(route)
            page.route("**/api/uploads", hold_upload)
            page.locator('.upload-box input[type=file]').set_input_files({"name": "synthetic.png", "mimeType": "image/png", "buffer": png})
            catalog.locator(":scope > summary").click()
            expect(page.locator(".tc-busy")).to_be_visible(); assert page.locator('.tc-open[href]').count() == 0
            during_upload = list(mutations); search.fill("pdf"); assert mutations == during_upload
            catalog.locator(":scope > summary").click(); assert len(pending_upload) == 1
            pending_upload[0].fulfill(json={"id": "catalog-image", "kind": "photo", "filename": "synthetic.png", "preview_url": "/api/preview.png", "details": {"width": 80, "height": 60}})
            page.unroute("**/api/uploads", hold_upload)
            expect(page.get_by_alt_text("Pratinjau sumber", exact=True)).to_be_visible(); after_upload = list(mutations)
            catalog.locator(":scope > summary").click(); search.fill("gabung PDF"); search.fill("hapus latar foto")
            page.locator('[data-tool="photo"] .tc-open').click()
            expect(page.get_by_alt_text("Pratinjau sumber", exact=True)).to_be_visible(); assert mutations == after_upload
            # Existing sidebar and catalog agree on URL; switching to another tool is intentional cleanup.
            page.locator(".sidebar").get_by_role("button", name="Transkripsi", exact=True).click()
            assert "tool=transcription" in page.url
            page.reload(); expect(page.get_by_role("heading", name="Transkripsi", exact=True)).to_be_visible()
            expect(catalog).not_to_have_attribute("open", "")
            # Deep links restore the active workspace; browse/search is safe while it runs.
            page.goto(url + "/?job=catalog-running")
            expect(page.get_by_role("button", name="Batalkan proses", exact=True)).to_be_visible()
            restored_url = page.url
            page.locator(".sidebar").get_by_role("button", name="Hapus latar video", exact=True).click()
            assert page.url == restored_url
            catalog.locator(":scope > summary").click(); search.fill("pdf")
            expect(page.locator(".tc-busy")).to_be_visible()
            assert page.locator('.tc-open[href]').count() == 0
            before = list(mutations); search.fill("foto"); assert mutations == before
            # Empty states, long input and narrow layouts remain usable.
            page.goto(url + "/"); expect(search).to_be_visible(); search.fill("x" * 250); assert len(search.input_value()) == 160
            expect(page.get_by_role("heading", name="Belum ada alat yang cocok")).to_be_visible()
            for width in (320, 390, 768, 1024, 1440):
                page.set_viewport_size({"width": width, "height": 1000})
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), width
            page.get_by_role("button", name="Hapus filter dan lihat semua alat").click()
            page.set_viewport_size({"width": 1440, "height": 1000}); page.screenshot(path=str(stage / "catalog-desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 900}); page.screenshot(path=str(stage / "catalog-mobile.png"), full_page=True)
            page.set_viewport_size({"width": 320, "height": 900}); assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            assert not errors, errors; assert not external, external
            assert not any(path == "/api/jobs" and method == "POST" for method, path in mutations), mutations
            print(f"Catalog browser: {count} links/modes, search/categories/empty/reset, 3-step guides, keyboard, media selection/upload retention, deep links/active-job protection and mobile layouts OK", flush=True)
    finally:
        server.shutdown(); server.server_close()


if __name__ == "__main__":
    main()
