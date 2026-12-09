"""Synthetic document scanner UI/API regression; uses only its own isolated npm start."""
import io
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]


def fixtures(stage):
    font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf",32)
    small=ImageFont.truetype("C:/Windows/Fonts/arial.ttf",23)
    flat=Image.new("RGB",(800,1100),"white");draw=ImageDraw.Draw(flat)
    draw.text((65,65),"DOKUMEN CONTOH",font=font,fill=(15,65,90))
    draw.text((65,120),"Data sintetis untuk pengujian",font=small,fill=(60,60,60))
    for index,line in enumerate(["Nama: Andi Pratama","Tanggal: 6 Desember 2026","Keterangan: contoh administrasi","Dokumen ini bukan berkas pengguna."]):draw.text((65,230+index*65),line,font=small,fill="black")
    draw.line([(60,190),(740,190)],fill=(80,150,170),width=3)
    draw.text((65,750),"Tanda tangan:",font=small,fill="black")
    draw.line([(70,900),(110,850),(150,920),(230,860),(290,900),(390,850)],fill="black",width=5)
    # Place a flat source onto a skewed quadrilateral in the photograph.
    quad=[(90,55),(910,160),(850,1230),(50,1130)]
    rows=[];values=[]
    for (x,y),(u,v) in zip(quad,[(0,0),(799,0),(799,1099),(0,1099)]):
        rows.extend([[x,y,1,0,0,0,-u*x,-u*y],[0,0,0,x,y,1,-v*x,-v*y]]);values.extend([u,v])
    coeff=np.linalg.solve(np.asarray(rows,dtype=float),np.asarray(values,dtype=float))
    photo=flat.transform((1000,1300),Image.Transform.PERSPECTIVE,coeff,Image.Resampling.BICUBIC,fillcolor=(180,165,140))
    first=stage/"surat.png";photo.save(first)
    second=stage/"catatan.png";image=Image.new("RGB",(900,600),"white");draw=ImageDraw.Draw(image)
    draw.text((60,60),"HALAMAN KEDUA",font=font,fill="black")
    draw.text((60,170),"Catatan sintetis: periksa urutan halaman.",font=small,fill="black")
    draw.rectangle((60,250,800,255),fill="black");image.save(second)
    bad=stage/"rusak.png";bad.write_bytes(b"synthetic invalid image")
    return first,second,bad,quad


def main():
    assert (ROOT/"apps/web/out/scan-dokumen/index.html").is_file(),"Build the web app first."
    stage=Path(tempfile.mkdtemp(prefix="mytools-document-scanner-"));web=stage/"apps/web";web.mkdir(parents=True)
    for name in ["run.ps1","apps/web/package.json"]:shutil.copy2(ROOT/name,stage/name)
    shutil.copytree(ROOT/"apps/api/src/removebg",stage/"apps/api/src/removebg",ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT/"apps/web/out",web/"out");(stage/".venv").symlink_to(ROOT/".venv",target_is_directory=True)
    scratch=stage/"temp";scratch.mkdir();print("Artifacts: "+str(stage),flush=True)
    first,second,bad,quad=fixtures(stage);originals=[first.read_bytes(),second.read_bytes()]
    with socket.socket() as listener:listener.bind(("127.0.0.1",0));port=listener.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    env={**os.environ,"MYTOOLS_PORT":str(port),"MYTOOLS_OPEN_BROWSER":"0","TMP":str(scratch),"TEMP":str(scratch),"PYTHONPATH":str(stage/"apps/api/src"),"PYTHONDONTWRITEBYTECODE":"1","HF_HUB_OFFLINE":"1"}
    errors=[];external=[]
    with (stage/"startup.log").open("w",encoding="utf-8") as log:
        process=subprocess.Popen(["npm.cmd","start"],cwd=web,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        (stage/"server.pid").write_text(str(process.pid))
        try:
            deadline=time.monotonic()+150
            while time.monotonic()<deadline:
                if process.poll() is not None:raise AssertionError((stage/"startup.log").read_text(encoding="utf-8"))
                try:
                    if requests.get(url+"/api/health",timeout=2).ok:break
                except requests.RequestException:pass
                time.sleep(1)
            else:raise AssertionError("Isolated server startup failed")
            with sync_playwright() as pw,pw.chromium.launch(channel="chrome",headless=True) as browser:
                context=browser.new_context(viewport={"width":1540,"height":1100},accept_downloads=True)
                def route(request):
                    if request.request.url.startswith((url+"/","blob:","data:")):request.continue_()
                    else:external.append(request.request.url);request.abort()
                context.route("**/*",route)
                context.add_init_script("""(()=>{const old=fetch;window.fetch=function(url,init){if(String(url).endsWith('/api/jobs')&&init?.body instanceof FormData){window.scanPayload=JSON.parse(init.body.get('payload'));if(window.failScanJob)return Promise.resolve(new Response(JSON.stringify({detail:'Penyimpanan sintetis gagal'}),{status:507,headers:{'Content-Type':'application/json'}}));}return old.apply(this,arguments);};})();""")
                page=context.new_page();page.set_default_timeout(30000);page.on("pageerror",lambda reason:errors.append(str(reason)))
                page.on("dialog",lambda dialog:dialog.accept())
                page.goto(url+"/scan-dokumen/")
                expect(page.get_by_role("heading",name="Scan Dokumen",exact=True)).to_be_visible()
                picker=page.get_by_label("Foto dokumen",exact=True)
                expect(picker).to_be_enabled()
                picker.set_input_files(str(bad));expect(page.locator(".ds-main>.ds-error")).to_be_visible()
                picker.set_input_files([str(first),str(second)])
                expect(page.locator(".ds-pages li")).to_have_count(2,timeout=60000)
                preview=page.get_by_alt_text("Pratinjau dokumen setelah diluruskan",exact=True)
                expect(preview).to_be_visible(timeout=60000)
                # Mouse, keyboard and actual touch manipulate the same normalized corners.
                corner=page.get_by_role("button",name="Sudut kiri atas",exact=True);corner.scroll_into_view_if_needed()
                box=corner.bounding_box();x=box["x"]+15;y=box["y"]+15
                page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+25,y+20,steps=5);page.mouse.up()
                page.locator(".ds-coordinates summary").click()
                left=page.get_by_label("Kiri atas kiri (%)",exact=True);assert float(left.input_value())>0
                corner.click();old=float(left.input_value());page.keyboard.press("ArrowRight");assert float(left.input_value())>old
                corner.scroll_into_view_if_needed();box=corner.bounding_box();x=box["x"]+15;y=box["y"]+15
                touch=context.new_cdp_session(page);touch.send("Emulation.setTouchEmulationEnabled",{"enabled":True,"maxTouchPoints":1})
                touch.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":x,"y":y}]});touch.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":x+12,"y":y+8}]});touch.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
                assert float(left.input_value())>old;touch.send("Emulation.setTouchEmulationEnabled",{"enabled":False});touch.detach()
                for label,(x,y) in zip(["Kiri atas","Kanan atas","Kanan bawah","Kiri bawah"],quad):
                    page.get_by_label(label+" kiri (%)",exact=True).fill(str(x/999*100));page.get_by_label(label+" atas (%)",exact=True).fill(str(y/1299*100))
                page.get_by_label("Tampilan dokumen",exact=True).select_option("gray")
                expect(preview).to_be_visible(timeout=60000)
                page.get_by_role("button",name="Putar hasil",exact=False).click();expect(preview).to_be_visible()
                for _ in range(3):page.get_by_role("button",name="Putar hasil",exact=False).click()
                expect(preview).to_be_visible()
                # Invalid quad never leaves an old download/preview available as if current.
                page.get_by_label("Kiri atas kiri (%)",exact=True).fill("99")
                expect(page.get_by_role("button",name="Ekspor PDF",exact=True)).to_be_disabled()
                expect(preview).to_have_count(0)
                page.get_by_label("Kiri atas kiri (%)",exact=True).fill(str(90/999*100));expect(preview).to_be_visible()
                page.locator(".ds-coordinates summary").click()
                page.screenshot(path=str(stage/"scanner-desktop.png"),full_page=True)
                for width in (320,390,768,1024,1540):
                    page.set_viewport_size({"width":width,"height":1000})
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),width
                page.set_viewport_size({"width":390,"height":900});page.screenshot(path=str(stage/"scanner-mobile.png"),full_page=True)
                page.set_viewport_size({"width":1540,"height":1100})
                page.locator(".ds-pages li>button").nth(1).click();page.get_by_label("Tampilan dokumen",exact=True).select_option("bw");expect(preview).to_be_visible()
                page.get_by_role("button",name="Naikkan halaman 2",exact=True).click()
                expect(page.locator(".ds-pages li").first).to_contain_text("catatan.png")
                # Rejecting job submission leaves all source files/settings in the editor.
                page.evaluate("window.failScanJob=true")
                page.get_by_role("button",name="Ekspor PDF",exact=True).click();expect(page.get_by_text("Penyimpanan sintetis gagal",exact=True)).to_be_visible()
                assert page.locator(".ds-pages li").count()==2
                payload=page.evaluate("window.scanPayload");(stage/"payload.json").write_text(json.dumps(payload),encoding="utf-8")
                token=requests.get(url+"/api/session-token").json()["token"]
                for index,(uid,options) in enumerate(zip(payload["upload_ids"],payload["pages"])):
                    result=requests.post(url+f"/api/uploads/{uid}/scan-preview",headers={"X-MyTools-Token":token},json=options,timeout=30);assert result.ok
                    (stage/f"preview-{index+1}.png").write_bytes(result.content)
                page.evaluate("window.failScanJob=false")
                page.get_by_role("button",name="Ekspor PDF",exact=True).click()
                download=page.get_by_role("link",name="Unduh PDF scan",exact=True);expect(download).to_be_visible(timeout=90000)
                job_id=page.url.split("job=")[1]
                with page.expect_download() as pending:download.click()
                pdf=stage/"scan.pdf";pending.value.save_as(str(pdf))
                result=requests.get(url+"/api/jobs/"+job_id).json();assert result["state"]=="completed"
                reader=PdfReader(pdf);assert len(reader.pages)==2
                assert result["result"]["source_names"]==["catatan.png","surat.png"]
                assert float(reader.pages[0].mediabox.width)>float(reader.pages[0].mediabox.height)
                assert float(reader.pages[1].mediabox.width)<float(reader.pages[1].mediabox.height)
                for index,pdfpage in enumerate(reader.pages):
                    embedded=pdfpage.images[0].image.convert("RGB")
                    reference=Image.open(stage/f"preview-{index+1}.png").convert("RGB")
                    embedded.thumbnail((1000,1000),Image.Resampling.LANCZOS)
                    assert embedded.size==reference.size
                    delta=np.abs(np.asarray(embedded,dtype=float)-np.asarray(reference,dtype=float)).mean()
                    assert delta<7,(index,delta)
                subprocess.run(["pdftoppm","-cropbox","-scale-to","1200","-png",str(pdf),str(stage/"scan-render")],check=True,capture_output=True)
                print("Upload recovery, mouse/touch/keyboard corners, modes/rotation, invalid geometry, ordering, mobile and real PDF/pixel comparison OK",flush=True)
                with context.expect_page() as new:page.get_by_role("link",name="Tambahkan teks & tanda tangan",exact=True).click()
                editor=new.value;editor.on("pageerror",lambda reason:errors.append(str(reason)))
                expect(editor.get_by_role("button",name="Teks",exact=True)).to_be_enabled(timeout=60000)
                expect(editor.get_by_text("dokumen-scan.pdf",exact=True)).to_be_visible();editor.close()
                with context.expect_page() as new:page.get_by_role("link",name="Ambil teks di OCR Studio",exact=True).click()
                ocr=new.value;ocr.on("pageerror",lambda reason:errors.append(str(reason)))
                expect(ocr.get_by_text("dokumen-scan.pdf",exact=True)).to_be_visible(timeout=60000)
                expect(ocr.get_by_role("button",name="Mulai OCR",exact=True)).to_be_enabled();ocr.close()
                page.get_by_role("button",name="Buka kembali draf scan",exact=True).click()
                expect(page.locator(".ds-pages li")).to_have_count(2,timeout=60000)
                expect(page.locator(".ds-pages li").first).to_contain_text("catatan.png")
                assert page.get_by_label("Tampilan dokumen",exact=True).input_value()=="bw"
                page.get_by_role("button",name="Hapus halaman 1",exact=True).click();expect(page.locator(".ds-pages li")).to_have_count(1)
                expect(preview).to_be_visible()
                page.get_by_role("button",name="Ekspor PDF",exact=True).click();expect(download).to_be_visible(timeout=60000)
                page.reload();expect(download).to_be_visible(timeout=30000)
                assert page.get_by_role("button",name="Buka kembali draf scan",exact=True).count()==0
                page.goto(url+"/scan-dokumen/?job="+"a"*32);expect(page.locator(".ds-main>.ds-error")).to_be_visible()
                picker.set_input_files(str(second));expect(page.locator(".ds-pages li")).to_have_count(1,timeout=60000)
                assert first.read_bytes()==originals[0] and second.read_bytes()==originals[1]
                assert not errors,errors
                assert not external,external
                print("Failed-submit draft retention, restore/re-export, actual handoff to OCR/PDF editor, history/missing job recovery, source integrity/no JS errors/external traffic OK",flush=True)
        finally:
            subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))


if __name__=="__main__":main()
