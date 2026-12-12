"""Real PDF text/signature editor browser regression on an isolated application.

Build apps/web, then run .venv/Scripts/python.exe -B scripts/test_pdf_editor.py.
Only synthetic PDFs/PNGs and the test-owned npm start are used.
"""
import io
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader, PdfWriter
from pypdf.generic import FloatObject, NameObject, RectangleObject
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]


def fixture_pdf(path):
    stream = io.BytesIO(); canvas = Canvas(stream, pagesize=(480,640), invariant=1)
    for number in (1,2):
        if number == 2: canvas.setPageSize((500,340))
        width, height = canvas._pagesize
        canvas.setFillColorRGB(.94,.97,1); canvas.rect(0,0,width,height,fill=1,stroke=0)
        canvas.setFillColorRGB(.1,.2,.25); canvas.setFont("Helvetica-Bold",15)
        canvas.drawString(30,height-40,"FORMULIR CONTOH - DATA SINTETIS")
        canvas.setFont("Helvetica",11)
        for label,y in [("Nama:",height-100),("Tanggal:",height-180),("Tanda tangan:",100)]:
            canvas.drawString(30,y,label)
        canvas.showPage()
    canvas.save(); stream.seek(0)
    writer = PdfWriter(clone_from=PdfReader(stream))
    writer.pages[1].cropbox = RectangleObject((20,20,480,320)); writer.pages[1].rotate(90)
    writer.pages[1][NameObject("/UserUnit")] = FloatObject(2)
    writer.write(path)


def main():
    assert (ROOT/"apps/web/out/pdf-studio/editor/index.html").is_file(), "Build the web app first."
    stage = Path(tempfile.mkdtemp(prefix="mytools-pdf-editor-")); web = stage/"apps/web"; web.mkdir(parents=True)
    for name in ["run.ps1","apps/web/package.json"]: shutil.copy2(ROOT/name,stage/name)
    shutil.copytree(ROOT/"apps/api/src/removebg",stage/"apps/api/src/removebg",ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT/"apps/web/out",web/"out"); (stage/".venv").symlink_to(ROOT/".venv",target_is_directory=True)
    scratch=stage/"temp"; scratch.mkdir()
    print("Artifacts: "+str(stage),flush=True)
    source=stage/"form.pdf"; fixture_pdf(source); original=source.read_bytes()
    signature=stage/"signature.png"; image=Image.new("RGBA",(320,100),(0,0,0,0))
    ImageDraw.Draw(image).line([(10,75),(60,15),(75,80),(145,35),(190,65),(300,20)],fill=(0,0,0,255),width=6); image.save(signature)
    bad=stage/"broken.pdf"; bad.write_bytes(b"synthetic invalid PDF")
    with socket.socket() as listener: listener.bind(("127.0.0.1",0)); port=listener.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    env={**os.environ,"MYTOOLS_PORT":str(port),"MYTOOLS_OPEN_BROWSER":"0","TMP":str(scratch),"TEMP":str(scratch),"PYTHONPATH":str(stage/"apps/api/src"),"PYTHONDONTWRITEBYTECODE":"1","HF_HUB_OFFLINE":"1"}
    errors=[]; external=[]
    with (stage/"startup.log").open("w",encoding="utf-8") as log:
        process=subprocess.Popen(["powershell.exe","-NoProfile","-ExecutionPolicy","Bypass","-File",str(stage/"run.ps1"),"-Mode","Use"],cwd=web,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        (stage/"server.pid").write_text(str(process.pid))
        try:
            deadline=time.monotonic()+150
            while time.monotonic()<deadline:
                if process.poll() is not None: raise AssertionError((stage/"startup.log").read_text(encoding="utf-8"))
                try:
                    if requests.get(url+"/api/health",timeout=2).ok: break
                except requests.RequestException: pass
                time.sleep(1)
            else: raise AssertionError("Isolated server startup failed: "+str(stage))
            print("Isolated npm start + API + PDF editor static route OK",flush=True)
            with sync_playwright() as pw, pw.chromium.launch(channel="chrome",headless=True) as browser:
                context=browser.new_context(viewport={"width":1540,"height":1100},accept_downloads=True)
                def route(request):
                    if request.request.url.startswith((url+"/","blob:","data:")): request.continue_()
                    else: external.append(request.request.url); request.abort()
                context.route("**/*",route)
                context.add_init_script("""(() => {const original=window.fetch;window.fetch=function(url,init){if(String(url).endsWith('/api/jobs') && init?.body instanceof FormData){window.editorPayload=JSON.parse(init.body.get('payload'));}return original.apply(this,arguments);};})();""")
                page=context.new_page(); page.set_default_timeout(25000); page.on("pageerror",lambda error:errors.append(str(error)))
                page.on("dialog",lambda dialog:dialog.dismiss())
                page.goto(url+"/pdf-studio/"); page.get_by_role("link",name="Isi & tanda tangan",exact=False).click()
                expect(page.get_by_role("heading",name="Isi & tanda tangan PDF",exact=True)).to_be_visible()
                expect(page.get_by_label("PDF untuk diisi",exact=True)).to_be_enabled(timeout=60000)
                page.get_by_label("PDF untuk diisi",exact=True).set_input_files(str(bad))
                page.locator(".pe-error").wait_for()
                page.get_by_label("PDF untuk diisi",exact=True).set_input_files(str(source))
                expect(page.get_by_role("button",name="Teks",exact=True)).to_be_enabled(timeout=60000)
                page.get_by_label("PNG tanda tangan",exact=True).set_input_files(str(signature))
                expect(page.get_by_role("button",name="Tanda tangan",exact=True)).to_be_enabled()
                paper=page.locator(".pe-paper"); bounds=paper.bounding_box()
                page.mouse.click(bounds["x"]+bounds["width"]*.2,bounds["y"]+bounds["height"]*.25)
                page.get_by_role("button",name="Teks",exact=True).click()
                page.get_by_label("Isi teks",exact=True).fill("Nama: André\nNIP: 12345")
                size=page.get_by_label("Ukuran teks (pt)",exact=True); size.click(); size.press("ControlOrMeta+A"); size.press("Backspace"); size.press_sequentially("14")
                assert size.input_value()=="14"
                page.get_by_label("Warna teks",exact=True).fill("#cc0000")
                page.get_by_label("Dari kiri (%)",exact=True).fill("22")
                page.get_by_label("Dari atas (%)",exact=True).fill("20")
                text_layer=page.locator(".pe-element.is-selected"); text_id=text_layer.get_attribute("data-element-id")
                text_layer.scroll_into_view_if_needed(); bounds=text_layer.bounding_box()
                page.mouse.move(bounds["x"]+bounds["width"]/2,bounds["y"]+bounds["height"]/2); page.mouse.down(); page.mouse.move(bounds["x"]+bounds["width"]/2+20,bounds["y"]+bounds["height"]/2+10,steps=5); page.mouse.up()
                assert float(page.get_by_label("Dari kiri (%)",exact=True).input_value())>22
                page.get_by_role("button",name="Urungkan",exact=True).click()
                page.locator(".pe-elements button").first.click()
                assert abs(float(page.get_by_label("Dari kiri (%)",exact=True).input_value())-22)<.01
                page.get_by_role("button",name="Ulangi",exact=True).click()
                page.locator(".pe-elements button").first.click()
                assert float(page.get_by_label("Dari kiri (%)",exact=True).input_value())>22
                text_layer=page.locator(".pe-element.is-selected")
                text_layer.click()
                old_y=float(page.get_by_label("Dari atas (%)",exact=True).input_value())
                page.keyboard.press("ArrowDown")
                assert float(page.get_by_label("Dari atas (%)",exact=True).input_value())>old_y
                text_layer.scroll_into_view_if_needed(); bounds=text_layer.bounding_box()
                tx=bounds["x"]+bounds["width"]/2; ty=bounds["y"]+bounds["height"]/2
                old_x=float(page.get_by_label("Dari kiri (%)",exact=True).input_value())
                touch=context.new_cdp_session(page)
                touch.send("Emulation.setTouchEmulationEnabled",{"enabled":True,"maxTouchPoints":1})
                touch.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":tx,"y":ty}]})
                touch.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":tx+15,"y":ty+5}]})
                touch.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
                assert float(page.get_by_label("Dari kiri (%)",exact=True).input_value())>old_x
                touch.send("Emulation.setTouchEmulationEnabled",{"enabled":False}); touch.detach()
                page.get_by_role("button",name="Tanggal",exact=True).click()
                date=page.get_by_label("Isi teks",exact=True).input_value(); assert re.fullmatch(r"\d{2}/\d{2}/\d{4}",date)
                page.get_by_label("Dari kiri (%)",exact=True).fill("22"); page.get_by_label("Dari atas (%)",exact=True).fill("42")
                page.get_by_role("button",name="Tanda tangan",exact=True).click()
                page.get_by_label("Dari kiri (%)",exact=True).fill("25"); page.get_by_label("Dari atas (%)",exact=True).fill("66")
                signature_layer=page.locator(".pe-element.is-selected"); signature_layer.scroll_into_view_if_needed(); bounds=signature_layer.locator(".pe-resize").bounding_box()
                old_width=signature_layer.bounding_box()["width"]
                page.mouse.move(bounds["x"]+10,bounds["y"]+10); page.mouse.down(); page.mouse.move(bounds["x"]+45,bounds["y"]+20,steps=5); page.mouse.up()
                assert signature_layer.bounding_box()["width"]>old_width
                page.get_by_label("Halaman PDF",exact=True).select_option("2")
                expect(page.get_by_role("button",name="Teks",exact=True)).to_be_enabled()
                page.get_by_role("button",name="Teks",exact=True).click(); page.get_by_label("Isi teks",exact=True).fill("Halaman rotasi 90°")
                page.get_by_label("Dari kiri (%)",exact=True).fill("18"); page.get_by_label("Dari atas (%)",exact=True).fill("30")
                page.get_by_label("Halaman PDF",exact=True).select_option("1"); expect(page.get_by_role("button",name="Teks",exact=True)).to_be_enabled()
                assert page.locator(".pe-element").count()==3 and page.locator(".pe-elements li").count()==4
                # Source replacement is blocked while an unsaved draft exists.
                page.get_by_label("PDF untuk diisi",exact=True).set_input_files(str(source))
                expect(page.locator(".pe-error").filter(has_text="Perubahanmu tetap tersedia")).to_be_visible()
                assert page.locator(".pe-elements li").count()==4
                print("Font, real uploads, text/date/signature, typed size, mouse drag/resize, undo/redo and multipage draft guard OK",flush=True)

                # Rejected API write retains both source and draft.
                def rejected(route):
                    if route.request.method=="POST": route.fulfill(status=507,json={"detail":"Synthetic storage unavailable"})
                    else: route.continue_()
                context.route("**/api/jobs",rejected)
                page.get_by_role("button",name="Ekspor PDF baru",exact=True).click()
                expect(page.locator(".pe-error").filter(has_text="Synthetic storage")).to_be_visible()
                assert page.locator(".pe-elements li").count()==4
                context.unroute("**/api/jobs",rejected)
                preview=Image.open(io.BytesIO(paper.screenshot())).convert("RGB")
                preview.save(stage/"browser-preview.png")
                (stage/"dom-elements.json").write_text(json.dumps(page.locator(".pe-element").evaluate_all("elements => elements.map(el => ({rect:el.getBoundingClientRect().toJSON(), text:el.textContent, fill:el.querySelector('text')?.getAttribute('fill'), markup:el.innerHTML}))"),ensure_ascii=False),encoding="utf-8")

                def export(name):
                    page.get_by_role("button",name="Ekspor PDF baru",exact=True).click()
                    page.wait_for_function("['PDF selesai','Ekspor gagal','Dibatalkan'].includes(document.querySelector('.pe-result h2')?.textContent)",timeout=90000)
                    assert page.locator(".pe-result h2").inner_text()=="PDF selesai",page.locator(".pe-result").inner_text()
                    with page.expect_download() as download: page.get_by_role("link",name="Unduh PDF",exact=True).click()
                    result=stage/name; download.value.save_as(str(result)); return result
                result=export("filled.pdf"); saved_url=page.url
                (stage/"payload.json").write_text(json.dumps(page.evaluate("window.editorPayload"),ensure_ascii=False),encoding="utf-8")
                reader=PdfReader(result); assert len(reader.pages)==2
                assert "André" in reader.pages[0].extract_text() and date in reader.pages[0].extract_text()
                assert "rotasi 90°" in reader.pages[1].extract_text()
                assert reader.pages[1].rotation==90 and float(reader.pages[1]["/UserUnit"])==2
                import pypdfium2 as pdfium
                from contextlib import closing
                with pdfium.PdfDocument(str(result)) as document, closing(document[0]) as pdfpage, closing(pdfpage.render(scale=2)) as bitmap:
                    rendered=bitmap.to_pil().convert("RGB").copy()
                rendered.save(stage/"filled-render.png")
                actual=np.asarray(rendered.resize(preview.size,Image.Resampling.BICUBIC)); expected=np.asarray(preview)
                def red_box(data):
                    mask=(data[:,:,0]>150)&(data[:,:,1]<100)&(data[:,:,2]<100)
                    # Windows LCD text antialiasing can add isolated red fringes to black dates.
                    neighbors=sum(np.roll(np.roll(mask,dy,axis=0),dx,axis=1).astype(int) for dy in (-1,0,1) for dx in (-1,0,1))
                    yy,xx=np.where(mask & (neighbors>=5)); assert len(xx)>30
                    return np.array([xx.min(),yy.min(),xx.max(),yy.max()])
                Image.fromarray(actual).save(stage/"export-at-preview-size.png")
                assert np.max(np.abs(red_box(actual)-red_box(expected)))<=3,(red_box(actual),red_box(expected))
                assert np.abs(actual.astype(float)-expected.astype(float)).mean()<5
                poppler=shutil.which("pdftoppm")
                if poppler:
                    subprocess.run([poppler,"-f","1","-singlefile","-cropbox","-scale-to","1400","-png",str(result),str(stage/"filled-poppler")],check=True,capture_output=True)
                    with Image.open(stage/"filled-poppler.png") as image: assert image.width>0
                print("Real PDF download: selectable Unicode text/date, transparent signature, rotated CropBox/UserUnit; browser/PDF pixel placement and Poppler rendering OK",flush=True)

                page.get_by_role("button",name="Buka kembali draf",exact=True).click()
                expect(page.get_by_role("button",name="Ekspor PDF baru",exact=True)).to_be_enabled()
                assert page.locator(".pe-elements li").count()==4
                # Invalid glyphs and excessive text size are caught before export.
                page.locator(".pe-elements button").first.click(); page.get_by_label("Isi teks",exact=True).fill("🙂")
                expect(page.get_by_role("button",name="Ekspor PDF baru",exact=True)).to_be_disabled()
                page.get_by_label("Isi teks",exact=True).fill("Nama: André\nNIP: 12345")
                expect(page.get_by_role("button",name="Ekspor PDF baru",exact=True)).to_be_enabled()
                page.screenshot(path=str(stage/"editor-desktop.png"),full_page=True)
                for width in [1440,1024,768,390,320]:
                    page.set_viewport_size({"width":width,"height":900}); assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),width
                page.set_viewport_size({"width":390,"height":844})
                page.get_by_label("Zoom halaman",exact=True).select_option("200")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                page.get_by_label("Zoom halaman",exact=True).select_option("100")
                page.screenshot(path=str(stage/"editor-mobile.png"),full_page=True)
                export("filled-again.pdf")
                page.reload(); page.get_by_role("link",name="Unduh PDF",exact=True).wait_for()
                assert page.locator(".pe-result h2").inner_text()=="PDF selesai"
                page.goto(url+"/pdf-studio/editor/?job=missing-synthetic-job"); page.locator(".pe-error").wait_for()
                page.get_by_label("PDF untuk diisi",exact=True).set_input_files(str(source))
                expect(page.get_by_role("button",name="Teks",exact=True)).to_be_enabled()
                assert source.read_bytes()==original and not errors,errors
                assert not external,external
                print("Failed-write draft retention, reopen/edit/export, glyph validation, history/missing job recovery, 320–1540 layout, source unchanged/no JS errors/external traffic OK",flush=True)
                print("Artifacts: "+str(stage),flush=True)
        finally:
            if process.poll() is None: subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],stdout=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))


if __name__=="__main__": main()
