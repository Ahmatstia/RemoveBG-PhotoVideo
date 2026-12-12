"""Real signature drawing/PNG/PDF flow with synthetic strokes on an isolated API."""
import io
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import requests
from PIL import Image
from playwright.sync_api import expect,sync_playwright
from pypdf import PdfReader,PdfWriter
from pypdf.generic import DecodedStreamObject,NameObject

ROOT=Path(__file__).resolve().parents[1]


def model_checks(stage):
    compiled=stage/"compiled";compiled.mkdir()
    subprocess.run([str(ROOT/"apps/web/node_modules/.bin/tsc.cmd"),str(ROOT/"apps/web/features/signature-maker/signature-renderer.ts"),"--outDir",str(compiled),"--target","ES2020","--module","commonjs","--lib","DOM,ES2020","--skipLibCheck"],check=True,capture_output=True)
    checks=compiled/"checks.cjs"
    checks.write_text("""const assert=require('node:assert/strict');const {strokePath,signaturePng}=require('./signature-renderer.js');
assert.equal(strokePath([]),'');assert.equal(strokePath([{x:10,y:20}]),'M 10 20 l .001 0');
assert.equal(strokePath([{x:10,y:20},{x:30,y:40}]),'M 10 20 L 30 40');
assert.equal(strokePath([{x:0,y:0},{x:10,y:20},{x:30,y:0}]),'M 0 0 Q 10 20 20 10 L 30 0');
(async()=>{const good={points:[{x:10,y:20}],color:'#17211e',width:3};for(const strokes of [[],Array(201).fill(good),[{...good,points:Array(20001).fill({x:1,y:2})}],[{...good,width:0}],[{...good,color:'red'}],[{...good,points:[{x:NaN,y:0}]}],[{...good,points:[{x:1001,y:0}]}],[{...good,points:[{x:0,y:-1}]}]])await assert.rejects(signaturePng(strokes));console.log('Stroke geometry and export boundary checks OK');})().catch(error=>{console.error(error);process.exit(1)});
""",encoding="utf-8")
    result=subprocess.run(["node",str(checks)],check=True,capture_output=True,text=True);print(result.stdout.strip(),flush=True)


def draw(page,points):
    svg=page.get_by_role("group",name="Area menggambar tanda tangan",exact=True);svg.scroll_into_view_if_needed();bounds=svg.bounding_box()
    locations=[(bounds["x"]+x*bounds["width"],bounds["y"]+y*bounds["height"]) for x,y in points]
    page.mouse.move(*locations[0]);page.mouse.down()
    for location in locations[1:]:page.mouse.move(*location,steps=5)
    page.mouse.up()


def main():
    assert (ROOT/"apps/web/out/pdf-studio/editor/index.html").is_file(),"Build the web app first."
    stage=Path(tempfile.mkdtemp(prefix="mytools-signature-maker-"));web=stage/"apps/web";web.mkdir(parents=True)
    for name in ["run.ps1","apps/web/package.json"]:shutil.copy2(ROOT/name,stage/name)
    shutil.copytree(ROOT/"apps/api/src/removebg",stage/"apps/api/src/removebg",ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT/"apps/web/out",web/"out");(stage/".venv").symlink_to(ROOT/".venv",target_is_directory=True)
    scratch=stage/"temp";scratch.mkdir();print("Artifacts: "+str(stage),flush=True);model_checks(stage)
    source=stage/"form.pdf";writer=PdfWriter()
    for _ in range(2):
        pdfpage=writer.add_blank_page(width=400,height=600)
        content=DecodedStreamObject();content.set_data(b"0.75 0.9 1 rg 0 0 400 600 re f\n");pdfpage[NameObject("/Contents")]=writer._add_object(content)
    writer.write(source);original=source.read_bytes()
    with socket.socket() as listener:listener.bind(("127.0.0.1",0));port=listener.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    env={**os.environ,"MYTOOLS_PORT":str(port),"MYTOOLS_OPEN_BROWSER":"0","TMP":str(scratch),"TEMP":str(scratch),"PYTHONPATH":str(stage/"apps/api/src"),"PYTHONDONTWRITEBYTECODE":"1","HF_HUB_OFFLINE":"1"}
    errors=[];external=[]
    with (stage/"startup.log").open("w",encoding="utf-8") as log:
        process=subprocess.Popen(["powershell.exe","-NoProfile","-ExecutionPolicy","Bypass","-File",str(stage/"run.ps1"),"-Mode","Use"],cwd=web,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0));(stage/"server.pid").write_text(str(process.pid))
        try:
            deadline=time.monotonic()+150
            while time.monotonic()<deadline:
                if process.poll() is not None:raise AssertionError((stage/"startup.log").read_text(encoding="utf-8"))
                try:
                    if requests.get(url+"/api/health",timeout=2).ok:break
                except requests.RequestException:pass
                time.sleep(1)
            else:raise AssertionError("Isolated startup failed")
            with sync_playwright() as pw,pw.chromium.launch(channel="chrome",headless=True) as browser:
                context=browser.new_context(viewport={"width":1540,"height":1100},accept_downloads=True)
                def route(request):
                    if request.request.url.startswith((url+"/","blob:","data:")):request.continue_()
                    else:external.append(request.request.url);request.abort()
                context.route("**/*",route)
                context.add_init_script("""(()=>{const encode=HTMLCanvasElement.prototype.toBlob;HTMLCanvasElement.prototype.toBlob=function(callback){if(window.failSignaturePng){callback(null);return;}return encode.apply(this,arguments);};const original=fetch;window.fetch=function(url,init){if(window.failSignatureUpload&&String(url).endsWith('/api/uploads')&&init?.body instanceof FormData&&init.body.get('file')?.name==='tanda-tangan.png')return Promise.resolve(new Response(JSON.stringify({detail:'Simulasi unggahan tanda tangan gagal'}),{status:507,headers:{'Content-Type':'application/json'}}));return original.apply(this,arguments);};})();""")
                page=context.new_page();page.set_default_timeout(30000);page.on("pageerror",lambda error:errors.append(str(error)));page.on("dialog",lambda dialog:dialog.accept())
                page.goto(url+"/pdf-studio/");page.locator(".tc-results").get_by_role("link",name="Buat tanda tangan",exact=False).click()
                standalone=page.get_by_role("region",name="Pembuat tanda tangan",exact=True);expect(standalone).to_be_visible()
                assert page.get_by_label("PDF untuk diisi",exact=True).count()==0
                assert standalone.get_by_role("button",name="Gunakan tanda tangan ini",exact=True).count()==0
                draw(page,[(.2,.6),(.4,.3),(.6,.65)])
                with page.expect_download() as pending:standalone.get_by_role("button",name="Unduh PNG transparan",exact=True).click()
                standalone_png=stage/"standalone.png";pending.value.save_as(str(standalone_png))
                with Image.open(standalone_png) as image:
                    alpha=np.asarray(image.convert("RGBA"))[:,:,3];assert (alpha==0).any() and (alpha>0).any()
                page.locator("main").get_by_role("link",name="Isi & tanda tangan PDF",exact=True).click()
                page.locator("summary").filter(has_text="Buat tanda tangan dengan mouse / jari").click()
                pad=page.get_by_role("region",name="Pembuat tanda tangan",exact=True);expect(pad).to_be_visible();expect(page.get_by_label("PDF untuk diisi",exact=True)).to_be_enabled(timeout=60000)
                download=pad.get_by_role("button",name="Unduh PNG transparan",exact=True);use=pad.get_by_role("button",name="Gunakan tanda tangan ini",exact=True)
                expect(download).to_be_disabled();expect(use).to_be_disabled()
                draw(page,[(.12,.68),(.22,.2),(.28,.73),(.42,.32),(.51,.58),(.68,.27)])
                strokes=pad.locator(".sp-paper path");expect(strokes).to_have_count(1)
                path=strokes.first.get_attribute("d")
                pad.get_by_role("button",name="Urungkan goresan",exact=True).click();expect(strokes).to_have_count(0);expect(download).to_be_disabled()
                pad.get_by_role("button",name="Ulangi goresan",exact=True).click();expect(strokes).to_have_count(1);assert strokes.first.get_attribute("d")==path
                pad.get_by_role("radio",name="Biru",exact=True).check();pad.get_by_label("Ketebalan goresan",exact=True).select_option("5")
                # True touch pointer input; no OS pointer or user data is used.
                svg=pad.get_by_role("group",name="Area menggambar tanda tangan",exact=True);svg.scroll_into_view_if_needed();bounds=svg.bounding_box()
                touch=context.new_cdp_session(page);touch.send("Emulation.setTouchEmulationEnabled",{"enabled":True,"maxTouchPoints":2})
                def position(x,y):return {"x":bounds["x"]+x*bounds["width"],"y":bounds["y"]+y*bounds["height"]}
                touch.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[position(.2,.83)]})
                for x,y in [(.35,.75),(.5,.8),(.75,.65)]:touch.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[position(x,y)]})
                touch.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]});touch.send("Emulation.setTouchEmulationEnabled",{"enabled":False});touch.detach()
                expect(strokes).to_have_count(2);assert strokes.nth(1).get_attribute("stroke")=="#174ea6"
                svg.focus();page.keyboard.press("Space");page.keyboard.press("ArrowRight");page.keyboard.press("ArrowUp");page.keyboard.press("Enter");expect(strokes).to_have_count(3)
                page.keyboard.press("Space");page.keyboard.press("ArrowDown");page.keyboard.press("Escape");expect(strokes).to_have_count(3)
                pad.get_by_role("button",name="Hapus semua",exact=True).click();expect(strokes).to_have_count(0)
                pad.get_by_role("button",name="Urungkan goresan",exact=True).click();expect(strokes).to_have_count(3)
                before=strokes.evaluate_all("paths=>paths.map(path=>path.getAttribute('d'))")
                assert page.evaluate("{let e=new Event('beforeunload',{cancelable:true});dispatchEvent(e);e.defaultPrevented;}")
                page.evaluate("window.failSignaturePng=true");download.click();expect(pad.locator(".sp-error")).to_contain_text("Penyimpanan PNG gagal")
                assert strokes.evaluate_all("paths=>paths.map(path=>path.getAttribute('d'))")==before
                page.evaluate("window.failSignaturePng=false")
                with page.expect_download() as pending:download.click()
                png=stage/"tanda-tangan.png";pending.value.save_as(str(png))
                with Image.open(png) as image:
                    rgba=np.asarray(image.convert("RGBA"));assert image.format=="PNG" and image.width<2000 and image.height<800
                    assert (rgba[:,:,3]==0).any() and (rgba[:,:,3]>0).any()
                    assert ((rgba[:,:,3]>200)&(rgba[:,:,2]>100)).sum()>20
                    assert ((rgba[:,:,3]>200)&(rgba[:,:,0]<50)&(rgba[:,:,2]<50)).sum()>20
                    assert not ((rgba[:,:,3]==255)&(rgba[:,:,1]>110)).any(),"Guides/cursor/background leaked into PNG"
                    box=image.getchannel("A").getbbox();assert box[0]>=15 and box[1]>=15
                assert not page.evaluate("{let e=new Event('beforeunload',{cancelable:true});dispatchEvent(e);e.defaultPrevented;}")
                for width in (320,390,768,1024,1540):
                    page.set_viewport_size({"width":width,"height":1000});assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),width
                    assert strokes.evaluate_all("paths=>paths.map(path=>path.getAttribute('d'))")==before
                page.set_viewport_size({"width":390,"height":900});page.screenshot(path=str(stage/"signature-mobile.png"),full_page=True)
                with page.expect_download() as pending:download.click()
                resized=stage/"signature-after-resize.png";pending.value.save_as(str(resized))
                assert np.array_equal(np.asarray(Image.open(png)),np.asarray(Image.open(resized)))
                page.set_viewport_size({"width":1540,"height":1100});page.screenshot(path=str(stage/"signature-desktop.png"),full_page=True)
                page.evaluate("window.failSignatureUpload=true");use.click();expect(pad.locator(".sp-error")).to_contain_text("belum dipasang",timeout=30000)
                assert strokes.evaluate_all("paths=>paths.map(path=>path.getAttribute('d'))")==before
                page.evaluate("window.failSignatureUpload=false");use.click();expect(page.get_by_text("tanda-tangan.png",exact=True)).to_be_visible(timeout=60000)
                expect(pad.get_by_text("Tanda tangan siap di editor.",exact=False)).to_be_visible()
                page.get_by_label("PDF untuk diisi",exact=True).set_input_files(str(source))
                button=page.get_by_role("button",name="Tanda tangan",exact=True);expect(button).to_be_enabled(timeout=60000);button.click()
                expect(use).to_be_disabled()
                page.get_by_label("Dari kiri (%)",exact=True).fill("20");page.get_by_label("Dari atas (%)",exact=True).fill("60")
                page.get_by_role("button",name="Ekspor PDF baru",exact=True).click()
                final_download=page.get_by_role("link",name="Unduh PDF",exact=True);expect(final_download).to_be_visible(timeout=60000)
                with page.expect_download() as pending:final_download.click()
                signed=stage/"signed.pdf";pending.value.save_as(str(signed));reader=PdfReader(signed)
                assert len(reader.pages)==2 and "/XObject" in reader.pages[0]["/Resources"]
                assert source.read_bytes()==original
                subprocess.run(["pdftoppm","-cropbox","-scale-to","1100","-png",str(signed),str(stage/"signed-render")],check=True,capture_output=True)
                rendered=np.asarray(Image.open(stage/"signed-render-1.png").convert("RGB"))
                h,w=rendered.shape[:2];region=rendered[int(.6*h):int(.8*h),int(.2*w):int(.5*w)]
                assert (region.min(axis=2)<80).sum()>20
                assert np.abs(region[0,0].astype(float)-[191,230,255]).max()<4,"PNG painted an opaque rectangle"
                print("Mouse/touch/keyboard drawing, undo/redo/clear, alpha/crop/colors, PNG failures, resize and live upload -> actual signed PDF OK",flush=True)
                # Drawing/PNG download also works when the PDF backend font/config is unavailable.
                offline=context.new_page();offline.on("dialog",lambda dialog:dialog.accept());offline.on("pageerror",lambda error:errors.append(str(error)))
                offline.route("**/api/pdf-editor/config",lambda request:request.fulfill(status=503,json={"detail":"synthetic unavailable"}))
                offline.goto(url+"/pdf-studio/editor/?draw_signature=1")
                expect(offline.get_by_role("region",name="Pembuat tanda tangan",exact=True)).to_be_visible()
                draw(offline,[(.3,.5)]);expect(offline.locator(".sp-paper path")).to_have_count(1)
                with offline.expect_download() as pending:offline.get_by_role("button",name="Unduh PNG transparan",exact=True).click()
                dot=stage/"dot.png";pending.value.save_as(str(dot))
                assert Image.open(dot).getchannel("A").getbbox()
                offline.close();assert not errors,errors;assert not external,external
                print("Offline standalone PNG, single-point dot, no persistence/external traffic/JS errors, 320–1540 layout and original PDF unchanged OK",flush=True)
        finally:subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))


if __name__=="__main__":main()
