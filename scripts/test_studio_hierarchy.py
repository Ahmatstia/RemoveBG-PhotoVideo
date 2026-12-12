"""Category/studio/feature regression; synthetic data. Pass --base-url to test Next dev."""
import argparse
import io
import json
import re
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
    def log_message(self, *_): pass
    def copyfile(self, source, outputfile):
        try: super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionError): pass


def model_checks(stage):
    compiled = stage / "compiled"
    subprocess.run([str(ROOT / "apps/web/node_modules/.bin/tsc.cmd"), str(ROOT / "apps/web/features/tool-catalog/hierarchy.ts"),
                    "--outDir", str(compiled), "--target", "ES2022", "--module", "commonjs", "--skipLibCheck"], check=True, capture_output=True)
    code = """const assert=require('node:assert/strict'); const {TOOL_CATALOG,findTools,normalizeSearch}=require('./catalog.js');const {STUDIO_OVERVIEWS,studioFeatures,studioOverview}=require('./hierarchy.js');
assert.equal(new Set(TOOL_CATALOG.map(t=>t.id)).size,TOOL_CATALOG.length);
assert.equal(new Set(TOOL_CATALOG.map(t=>t.href)).size,TOOL_CATALOG.length);
assert.ok(findTools('').every(t=>!t.studio||t.overview));
for(const key of Object.keys(STUDIO_OVERVIEWS)){const parent=studioOverview(key);const children=studioFeatures(key);assert.ok(parent.overview&&children.length>1);for(const child of children){assert.equal(child.category,parent.category);assert.ok(child.href.startsWith(parent.href));}}
assert.equal(studioFeatures('video').length,4);assert.equal(studioFeatures('image').length,4);assert.equal(studioFeatures('pdf').length,11);
assert.equal(findTools('potong video')[0].id,'video-trim');
assert.equal(normalizeSearch('FÓTO 500 KB'),'foto 500kb');
for(const [query,id] of [['foto 500 kb','photo-size'],['hapus latar video','video'],['hapus latar foto','photo'],['gabung pdf','pdf-merge'],['resize foto','image-resize']])assert.ok(findTools(query).some(t=>t.id===id),query);
assert.deepEqual(findTools('shopee','Dokumen'),[]);
console.log(JSON.stringify({catalog:TOOL_CATALOG,roots:findTools('')}));"""
    script = compiled / "checks.cjs"; script.write_text(code, encoding="utf-8")
    result = subprocess.run(["node", str(script)], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def main(base_url=None):
    stage = Path(tempfile.mkdtemp(prefix="mytools-hierarchy-")); print("Artifacts: " + str(stage), flush=True)
    model = model_checks(stage); catalog = model["catalog"]; roots = model["roots"]
    image = io.BytesIO(); Image.new("RGB", (80, 60), "green").save(image, "PNG"); png = image.getvalue()
    mutations=[]; errors=[]; external=[]; accept=[True]
    jobs={"background":{"id":"background","kind":"photo","state":"completed","result":{"files":{}}},
          "compressed":{"id":"compressed","kind":"video-studio","state":"completed","result":{"operation":"compress","preset":"balanced","files":{}}},
          "running":{"id":"running","kind":"video","state":"running","progress":.1,"message":"Synthetic active job","logs":[]}}
    server=None
    if base_url:
        parsed=urlsplit(base_url)
        assert parsed.scheme=="http" and parsed.hostname in ("127.0.0.1","localhost","::1") and parsed.path in ("","/"),"Use a local application URL."
        url=base_url.rstrip("/")
    else:
        server=ThreadingHTTPServer(("127.0.0.1",0),partial(StaticHandler,directory=str(OUT)))
        threading.Thread(target=server.serve_forever,daemon=True).start(); url=f"http://127.0.0.1:{server.server_port}"
    try:
      with sync_playwright() as pw,pw.chromium.launch(channel="chrome",headless=True) as browser:
        context=browser.new_context(viewport={"width":1440,"height":1000},accept_downloads=True)
        context.on("page",lambda page:(page.on("pageerror",lambda error:errors.append(str(error))),page.on("dialog",lambda dialog:dialog.accept() if accept[0] else dialog.dismiss())))
        def network(route):
            request=route.request; path=urlsplit(request.url).path
            if not request.url.startswith(url+"/"): external.append(request.url);route.abort();return
            if request.method!="GET": mutations.append((request.method,path))
            if path=="/api/health":route.fulfill(json={"ready":True})
            elif path=="/api/languages":route.fulfill(json={"languages":["Auto"]})
            elif path=="/api/session-token":route.fulfill(json={"token":"synthetic"})
            elif path=="/api/jobs":route.fulfill(json={"jobs":[]})
            elif path.startswith("/api/jobs/") and path.split("/")[-1] in jobs:route.fulfill(json=jobs[path.split("/")[-1]])
            elif path=="/api/uploads" and request.method=="POST":route.fulfill(json={"id":"synthetic-photo","kind":"photo","filename":"source.png","preview_url":"/api/preview.png","details":{"width":80,"height":60}})
            elif path=="/api/preview.png":route.fulfill(body=png,content_type="image/png")
            elif request.method=="DELETE":route.fulfill(json={"ok":True})
            elif path.startswith("/api/"):route.fulfill(status=404,json={"detail":"Synthetic missing file"})
            else:route.continue_()
        context.route("**/*",network)
        page=context.new_page();page.goto(url+"/")
        expect(page.locator(".tc-tool")).to_have_count(len(roots))
        page.screenshot(path=str(stage/"home-desktop.png"),full_page=True,caret="initial")
        sidebar=page.locator(".studio-sidebar")
        for label in ("Produksi Media","Dokumen","Riset & Data"):expect(sidebar.get_by_text(label,exact=True)).to_be_visible()
        expect(sidebar.locator('.tool-nav-parent .tool-nav-forward')).to_have_count(5)
        assert not sidebar.get_by_text(re.compile(r'\b\d+\s+fitur\b')).count()
        category_toggle=sidebar.locator('.tool-nav-group-label').filter(has_text="Produksi Media")
        category_toggle.focus();page.keyboard.press("Space")
        expect(sidebar.get_by_role("link",name="Video Studio",exact=True)).not_to_be_visible()
        category_toggle.press("Enter")
        expect(sidebar.get_by_role("link",name="Video Studio",exact=True)).to_be_visible()
        assert sidebar.get_by_role("link",name="Hapus latar video",exact=True).count()==0
        sidebar.get_by_role("link",name="Semua Produksi Media",exact=True).click()
        expect(page).to_have_url(url+"/produksi-media/");assert sidebar.get_by_text("Dokumen",exact=True).count()==0
        breadcrumb=page.get_by_role("navigation",name="Jejak halaman",exact=True)
        expect(breadcrumb.get_by_role("link")).to_have_count(1)
        expect(breadcrumb.locator('[aria-current="page"]')).to_have_text("Produksi Media")
        sidebar.get_by_role("link",name="Video Studio",exact=True).click()
        expect(page.get_by_role("heading",name="Video Studio",exact=True)).to_be_visible();assert page.locator('input[type=file]').count()==0
        studio_toggle=sidebar.locator('.tool-nav-studio-heading')
        studio_toggle.click();expect(sidebar.get_by_role("link",name="Potong video",exact=True)).not_to_be_visible()
        studio_toggle.press("Enter");expect(sidebar.get_by_role("link",name="Potong video",exact=True)).to_be_visible()
        page.screenshot(path=str(stage/"video-studio-overview.png"),full_page=True,caret="initial")
        sidebar.get_by_role("link",name="Potong video",exact=True).click()
        expect(page).to_have_url(url+"/video-studio/potong/");expect(page.get_by_role("heading",name="Potong video",exact=True)).to_be_visible()
        assert sidebar.get_by_role("link",name="Image Studio",exact=True).count()==0
        expect(sidebar.locator('[aria-current="page"]')).to_have_text("Potong video")
        sidebar.get_by_role("link",name="Hapus latar video",exact=True).click();expect(page.locator('.upload-box input[type=file]')).to_be_enabled()
        page.go_back();expect(page.get_by_role("heading",name="Potong video",exact=True)).to_be_visible();page.go_forward();expect(page.get_by_role("heading",name="Hapus latar video",exact=True)).to_be_visible()
        # Every registry entry is a real page with the expected local sidebar and active feature.
        for entry in catalog:
            response=page.goto(url+entry["href"]);assert response.status==200,entry
            expect(page.get_by_role("heading",name=entry["title"],exact=True).first).to_be_visible()
            expect(sidebar.locator('[aria-current="page"]')).to_have_text(entry["title"] if not entry.get("overview") else "Ringkasan "+entry["title"])
            if entry["id"]=="pdf-merge":
                expect(page.locator(".studio-page-actions").get_by_role("link",name="Buat tanda tangan",exact=True)).to_have_attribute("href","/pdf-studio/tanda-tangan/")
            if entry.get("studio"):
                siblings=[t for t in catalog if t.get("studio")==entry["studio"] and not t.get("overview")]
                for sibling in siblings:expect(sidebar.get_by_role("link",name=sibling["title"],exact=True)).to_be_visible()
                assert sidebar.locator('[aria-current="page"]').count()==1,entry
                if entry.get("overview"):assert page.locator('input[type=file]').count()==0,entry
            else:
                other="Dokumen" if entry["category"]=="Media" else "Produksi Media"
                assert sidebar.get_by_text(other,exact=True).count()==0,entry
        print(f"Hierarchy: {len(roots)} root entries, {len(catalog)} real studio/feature pages, correct scoped sidebars/breadcrumbs, no combined studio forms OK",flush=True)
        # Feature searches go straight to their own page, with studio context in the result.
        page.goto(url+"/");search=page.get_by_role("searchbox",name="Cari alat atau kebutuhan",exact=True)
        search.fill("hapus latar foto");expect(page.locator('[data-tool="photo"] .tc-tool-category')).to_have_text("Image Studio")
        page.locator('[data-tool="photo"] .tc-open').click();expect(page).to_have_url(url+"/image-studio/hapus-latar/")
        held=[]
        page.route("**/api/uploads",lambda route:held.append(route))
        expect(page.locator('.upload-box input[type=file]')).to_be_enabled()
        page.locator('.upload-box input[type=file]').set_input_files({"name":"source.png","mimeType":"image/png","buffer":png})
        expect(page.get_by_role("button",name="Cari alat cepat",exact=True)).to_be_disabled();assert sidebar.locator('a[href]').count()==0
        for _ in range(100):
            if held: break
            page.wait_for_timeout(50)
        assert held;held[0].fulfill(json={"id":"synthetic-photo","kind":"photo","filename":"source.png","preview_url":"/api/preview.png","details":{"width":80,"height":60}});page.unroute("**/api/uploads")
        expect(page.get_by_alt_text("Pratinjau sumber",exact=True)).to_be_visible();before=list(mutations)
        sidebar.get_by_role("link",name="Hapus latar foto",exact=True).click();expect(page.get_by_alt_text("Pratinjau sumber",exact=True)).to_be_visible();assert before==mutations
        accept[0]=False;sidebar.get_by_role("link",name="Resize foto",exact=True).click();expect(page).to_have_url(url+"/image-studio/hapus-latar/");expect(page.get_by_alt_text("Pratinjau sumber",exact=True)).to_be_visible()
        accept[0]=True;sidebar.get_by_role("link",name="Resize foto",exact=True).click();expect(page.get_by_role("heading",name="Resize foto",exact=True)).to_be_visible()
        # Local file inputs retain the right purpose on their own pages.
        page.goto(url+"/image-studio/konversi/");assert page.get_by_label("Lebar (px)",exact=True).count()==0;expect(page.get_by_role("combobox",name="Format hasil",exact=True)).to_be_visible()
        page.goto(url+"/image-studio/kompres/");expect(page.get_by_label("Maksimal ukuran (KB)",exact=True)).to_be_visible()
        # Legacy entry points and old completed job URLs resolve to canonical feature pages.
        for old,new in [("/?tool=video","/video-studio/hapus-latar/"),("/?tool=photo","/image-studio/hapus-latar/"),("/?tool=transcription","/transkripsi/"),("/?tool=download","/unduh-media/"),("/?category=Media","/produksi-media/"),("/image-studio/?mode=target","/image-studio/kompres/"),("/presentation-studio/?practice=1","/presentation-studio/latihan/"),("/video-studio/?job=compressed","/video-studio/kompres/"),("/?job=background","/image-studio/hapus-latar/")]:
            page.goto(url+old);page.wait_for_url(lambda value:urlsplit(value).path==new)
        page.goto(url+"/video-studio/hapus-latar/?job=running");expect(page.get_by_role("button",name="Batalkan proses",exact=True)).to_be_visible();assert sidebar.locator('a[href]').count()==0
        page.goto(url+"/");page.get_by_role("button",name="Cari alat cepat",exact=True).click()
        quick=page.get_by_role("searchbox",name="Cari alat MyTools",exact=True);quick.fill("potong video");quick.press("Enter");expect(page.get_by_role("heading",name="Potong video",exact=True)).to_be_visible()
        page.goto(url+"/");search.fill("x"*250);assert len(search.input_value())==160;expect(page.get_by_role("heading",name="Belum ada alat yang cocok",exact=True)).to_be_visible();page.get_by_role("button",name="Tampilkan semua alat",exact=True).click()
        page.goto(url+"/video-studio/potong/")
        page.set_viewport_size({"width":390,"height":900});page.get_by_role("button",name="Buka daftar alat",exact=True).click()
        drawer=page.get_by_role("dialog",name="Navigasi alat kerja",exact=True);assert drawer.get_by_role("link",name="Image Studio",exact=True).count()==0
        assert drawer.evaluate("node=>node.contains(document.activeElement)")
        drawer_toggle=drawer.locator('.tool-nav-studio-heading');drawer_toggle.click()
        drawer.get_by_role("button",name="Tutup daftar alat",exact=True).focus();page.keyboard.press("Shift+Tab")
        expect(drawer_toggle).to_be_focused()
        page.keyboard.press("Tab");expect(drawer.get_by_role("button",name="Tutup daftar alat",exact=True)).to_be_focused()
        drawer_toggle.press("Enter")
        drawer.get_by_role("button",name="Tutup daftar alat",exact=True).focus();page.keyboard.press("Shift+Tab")
        assert drawer.evaluate("node=>node.contains(document.activeElement)")
        drawer.get_by_role("link",name="Kompres video",exact=True).click();expect(drawer).not_to_be_visible();expect(page).to_have_url(url+"/video-studio/kompres/")
        for path in ("/","/produksi-media/","/video-studio/","/video-studio/potong/","/image-studio/konversi/","/transkripsi/"):
            page.goto(url+path)
            for width in (320,390,768,1024,1440):
                page.set_viewport_size({"width":width,"height":950});assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),(path,width)
        page.goto(url+"/video-studio/potong/");page.set_viewport_size({"width":1440,"height":950});page.screenshot(path=str(stage/"video-feature-desktop.png"),full_page=True,caret="initial")
        sidebar.screenshot(path=str(stage/"sidebar-studio-desktop.png"),caret="initial")
        page.set_viewport_size({"width":390,"height":900});page.get_by_role("button",name="Buka daftar alat",exact=True).click();page.screenshot(path=str(stage/"video-sidebar-mobile.png"),full_page=True,caret="initial")
        page.keyboard.press("Escape");expect(drawer).not_to_be_visible()
        page.goto(url+"/");page.set_viewport_size({"width":320,"height":568})
        page.get_by_role("button",name="Buka daftar alat",exact=True).click()
        last=drawer.get_by_role("link",name="Scraping ulasan Shopee",exact=True);last.scroll_into_view_if_needed();expect(last).to_be_visible()
        assert page.locator('.studio-drawer-body').evaluate('node=>node.scrollHeight>node.clientHeight')
        page.keyboard.press("Escape");expect(drawer).not_to_be_visible()
        expect(page.get_by_role("button",name="Buka daftar alat",exact=True)).to_be_focused()
        assert not errors,errors;assert not external,external;assert not any(m=="POST" and p=="/api/jobs" for m,p in mutations)
        print("Search, native back/forward, draft leave/cancel, same-page source preservation, legacy jobs, active-job lock, mobile drawer and 320–1440 layouts OK",flush=True)
    finally:
        if server:server.shutdown();server.server_close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url",help="Existing localhost Next dev/start server; API calls remain mocked.")
    main(parser.parse_args().base_url)
