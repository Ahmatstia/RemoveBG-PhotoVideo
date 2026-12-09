"""Synthetic practice/teleprompter UI and real browser recorder regression."""
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import av
import requests
from playwright.sync_api import expect,sync_playwright

from test_presentation_studio import SOURCES,wait_chunks,prepare

ROOT=Path(__file__).resolve().parents[1]
SCRIPT="Pembukaan presentasi. Selamat pagi, ini naskah sintetis.\n\n"+"\n\n".join(f"Bagian {index}. Materi kuliah dan pekerjaan untuk latihan membaca dengan jelas. Tidak ada data pengguna." for index in range(1,45))


def model_checks(stage):
    compiled=stage/"compiled";compiled.mkdir()
    subprocess.run([str(ROOT/"apps/web/node_modules/.bin/tsc.cmd"),str(ROOT/"apps/web/features/presentation-studio/practice-model.ts"),"--outDir",str(compiled),"--target","ES2020","--module","commonjs","--lib","DOM,ES2020","--skipLibCheck"],check=True,capture_output=True)
    checks=compiled/"checks.cjs"
    checks.write_text("""const assert=require('node:assert/strict');const {targetSeconds,practiceClock,promptPosition}=require('./practice-model.js');
for(const input of ['', ' ', '0', '-1', '31', 'Infinity', 'NaN', '0.75'])assert.equal(targetSeconds(input),null,input);
assert.equal(targetSeconds('.5'),30);assert.equal(targetSeconds('5'),300);assert.equal(targetSeconds('30'),1800);
assert.equal(practiceClock(0),'00:00');assert.equal(practiceClock(61.9),'01:01');assert.equal(practiceClock(-2),'00:00');assert.equal(practiceClock(Infinity),'00:00');
assert.equal(promptPosition(20,100,35,10000),23.5);assert.equal(promptPosition(99,100,100,100),100);assert.equal(promptPosition(20,0,35,16),0);assert.equal(promptPosition(NaN,100,35,16),0);
let at=0;for(let i=0;i<100;i++)at=promptPosition(at,500,10,16);assert.ok(Math.abs(at-16)<.00001);console.log('Practice clock, target bounds and fractional scroll checks OK');
""",encoding="utf-8")
    result=subprocess.run(["node",str(checks)],check=True,capture_output=True,text=True);print(result.stdout.strip(),flush=True)


def main():
    assert (ROOT/"apps/web/out/presentation-studio/index.html").is_file(),"Build first."
    stage=Path(tempfile.mkdtemp(prefix="mytools-practice-"));web=stage/"apps/web";web.mkdir(parents=True)
    for name in ["run.ps1","apps/web/package.json"]:shutil.copy2(ROOT/name,stage/name)
    shutil.copytree(ROOT/"apps/api/src/removebg",stage/"apps/api/src/removebg",ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT/"apps/web/out",web/"out");(stage/".venv").symlink_to(ROOT/".venv",target_is_directory=True)
    scratch=stage/"temp";scratch.mkdir();print("Artifacts: "+str(stage),flush=True);model_checks(stage)
    with socket.socket() as listener:listener.bind(("127.0.0.1",0));port=listener.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    env={**os.environ,"MYTOOLS_PORT":str(port),"MYTOOLS_OPEN_BROWSER":"0","TMP":str(scratch),"TEMP":str(scratch),"PYTHONPATH":str(stage/"apps/api/src"),"PYTHONDONTWRITEBYTECODE":"1","HF_HUB_OFFLINE":"1"}
    errors=[];external=[]
    with (stage/"startup.log").open("w",encoding="utf-8") as log:
        process=subprocess.Popen(["npm.cmd","start"],cwd=web,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0));(stage/"server.pid").write_text(str(process.pid))
        try:
            deadline=time.monotonic()+150
            while time.monotonic()<deadline:
                if process.poll() is not None:raise AssertionError((stage/"startup.log").read_text(encoding="utf-8"))
                try:
                    if requests.get(url+"/api/health",timeout=2).ok:break
                except requests.RequestException:pass
                time.sleep(1)
            else:raise AssertionError("Isolated startup failed")
            with sync_playwright() as pw,pw.chromium.launch(channel="chrome",headless=True,args=["--autoplay-policy=no-user-gesture-required"]) as browser:
                context=browser.new_context(viewport={"width":1540,"height":1100},accept_downloads=True)
                def route(request):
                    if request.request.url.startswith((url+"/","blob:","data:")):request.continue_()
                    else:external.append(request.request.url);request.abort()
                context.route("**/*",route);context.add_init_script(SOURCES)
                context.add_init_script("""(()=>{if(navigator.mediaDevices){window.displayRequests=0;const prior=navigator.mediaDevices.getDisplayMedia;navigator.mediaDevices.getDisplayMedia=function(){window.displayRequests++;return prior.apply(this,arguments);};}const now=performance.now.bind(performance);window.practiceOffset=0;performance.now=()=>now()+window.practiceOffset;})();""")
                page=context.new_page();page.set_default_timeout(30000);page.on("pageerror",lambda reason:errors.append(str(reason)));page.on("dialog",lambda dialog:dialog.accept())
                page.goto(url+"/presentation-studio/");page.get_by_role("button",name="Latihan presentasi",exact=True).click()
                panel=page.get_by_role("region",name="Latihan presentasi",exact=True);expect(panel).to_be_visible();assert "practice=1" in page.url
                expect(page.get_by_role("heading",name="Rekam latihanmu dengan webcam",exact=True)).to_be_visible()
                target=panel.get_by_label("Target durasi latihan (menit)",exact=True)
                for invalid in ("","0","31","0.75"):
                    target.fill(invalid);expect(panel.get_by_role("button",name="Mulai latihan",exact=True)).to_be_disabled()
                target.fill("0.5");script=panel.locator("#practice-script");script.fill(SCRIPT)
                assert page.evaluate("window.syntheticStreams.length")==0
                with page.expect_download() as pending:panel.get_by_role("button",name="Unduh naskah TXT",exact=True).click()
                txt=stage/"naskah.txt";pending.value.save_as(str(txt));assert txt.read_text(encoding="utf-8")==SCRIPT
                reader=panel.get_by_role("region",name="Pembaca naskah",exact=True)
                panel.get_by_label("Kecepatan gulir",exact=True).press("Home");expect(panel.get_by_text("10 px/detik",exact=True)).to_be_visible()
                panel.get_by_role("button",name="Mulai latihan",exact=True).click()
                expect(panel.locator(".tp-target")).to_contain_text("Latihan berjalan")
                expect(script).to_be_disabled();expect(target).to_be_disabled()
                page.wait_for_function("document.querySelector('.tp-reader').scrollTop>3")
                panel.get_by_role("button",name="Jeda latihan",exact=True).click()
                expect(panel.locator(".tp-target")).to_contain_text("Latihan dijeda")
                frozen=reader.evaluate("area=>area.scrollTop");timer=panel.get_by_label("Waktu latihan",exact=True).inner_text();page.wait_for_timeout(1100)
                assert reader.evaluate("area=>area.scrollTop")==frozen and panel.get_by_label("Waktu latihan",exact=True).inner_text()==timer
                panel.get_by_role("button",name="Lanjutkan latihan",exact=True).click();page.wait_for_timeout(400)
                reader.hover();page.mouse.wheel(0,180);expect(panel.get_by_role("checkbox",name="Gulir otomatis",exact=True)).not_to_be_checked()
                frozen=reader.evaluate("area=>area.scrollTop");page.wait_for_timeout(500);assert reader.evaluate("area=>area.scrollTop")==frozen
                panel.get_by_role("checkbox",name="Gulir otomatis",exact=True).check();page.wait_for_timeout(500);assert reader.evaluate("area=>area.scrollTop")>frozen
                panel.get_by_label("Ukuran tulisan naskah",exact=True).select_option("40");assert reader.locator(".tp-script").evaluate("node=>getComputedStyle(node).fontSize")=="40px"
                assert reader.evaluate("area=>area.scrollTop")>0
                reader.focus();page.keyboard.press("PageDown");expect(panel.get_by_role("checkbox",name="Gulir otomatis",exact=True)).not_to_be_checked();page.wait_for_timeout(250)
                panel.get_by_role("checkbox",name="Gulir otomatis",exact=True).check()
                reader.evaluate("area=>area.scrollTop=area.scrollHeight")
                expect(panel.get_by_role("checkbox",name="Gulir otomatis",exact=True)).not_to_be_checked()
                expect(panel.get_by_text("Akhir naskah tercapai; timer tetap berjalan.",exact=False)).to_be_visible()
                panel.get_by_role("button",name="Ke awal naskah",exact=True).click();page.wait_for_function("document.querySelector('.tp-reader').scrollTop<1",timeout=5000)
                panel.get_by_role("checkbox",name="Gulir otomatis",exact=True).check()
                page.evaluate("window.practiceOffset+=31000")
                expect(panel.locator(".tp-target")).to_contain_text("Target durasi sudah terlewati",timeout=10000)
                expect(panel.get_by_role("button",name="Selesai latihan",exact=True)).to_be_visible()
                panel.get_by_role("button",name="Selesai latihan",exact=True).click();expect(panel.get_by_label("Ringkasan latihan",exact=True)).to_contain_text("Melewati target")
                target.fill("5");expect(panel.get_by_label("Ringkasan latihan",exact=True)).to_contain_text("target 00:30")
                # Switching mode preserves text; a running manual timer pauses while hidden.
                panel.get_by_role("button",name="Mulai latihan lagi",exact=True).click();page.wait_for_timeout(400)
                page.get_by_role("button",name="Rekam biasa",exact=True).click();page.wait_for_timeout(400)
                page.get_by_role("button",name="Latihan presentasi",exact=True).click();expect(panel.get_by_role("button",name="Lanjutkan latihan",exact=True)).to_be_visible()
                panel.get_by_role("button",name="Selesai latihan",exact=True).click()
                panel.locator(".tp-editor summary").click();assert script.input_value()==SCRIPT
                script.fill("<b>TEKS BIASA, BUKAN HTML</b>\n"+SCRIPT)
                assert reader.locator("b").count()==0 and "<b>TEKS BIASA" in reader.inner_text()
                assert page.evaluate("{let event=new Event('beforeunload',{cancelable:true});dispatchEvent(event);event.defaultPrevented;}")
                page.screenshot(path=str(stage/"practice-desktop.png"),full_page=True)
                for width in (320,390,768,1024,1540):
                    page.set_viewport_size({"width":width,"height":950});assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),width
                page.set_viewport_size({"width":390,"height":900});page.screenshot(path=str(stage/"practice-mobile.png"),full_page=True)
                assert page.evaluate("window.syntheticStreams.length")==0
                print("Manual practice: no device permission, timer/pause, fractional auto scroll, manual override, fonts, target overrun, mode/draft/TXT and 320–1540 layouts OK",flush=True)
                # A fresh real-time page tests synchronization without the manual-clock offset.
                recorded=context.new_page();recorded.on("dialog",lambda dialog:dialog.accept());recorded.on("pageerror",lambda reason:errors.append(str(reason)))
                recorded.goto(url+"/presentation-studio/?practice=1")
                rp=recorded.get_by_role("region",name="Latihan presentasi",exact=True);expect(rp).to_be_visible();rp.get_by_label("Tempel atau ketik naskah",exact=True).fill(SCRIPT)
                prepare(recorded);assert recorded.evaluate("window.displayRequests")==0
                rp.get_by_label("Target durasi latihan (menit)",exact=True).fill("")
                expect(recorded.get_by_role("button",name="Mulai merekam",exact=True)).to_be_disabled()
                rp.get_by_label("Target durasi latihan (menit)",exact=True).fill("5")
                recorded.get_by_role("button",name="Mulai merekam",exact=True).click();wait_chunks(recorded,2)
                clocks=recorded.evaluate("[document.querySelector('[aria-label=\"Waktu latihan\"]').textContent,document.querySelector('[aria-label=\"Durasi rekaman\"]').textContent]");assert clocks[0]==clocks[1]
                expect(rp.locator("#practice-script")).to_be_disabled()
                rp.get_by_role("button",name="Jeda rekaman",exact=True).click();frozen=rp.locator(".tp-reader").evaluate("area=>area.scrollTop");timer=rp.get_by_label("Waktu latihan",exact=True).inner_text()
                recorded.wait_for_timeout(1200);assert rp.get_by_label("Waktu latihan",exact=True).inner_text()==timer and rp.locator(".tp-reader").evaluate("area=>area.scrollTop")==frozen
                rp.get_by_role("button",name="Lanjutkan rekaman",exact=True).click();recorded.wait_for_timeout(1200)
                rp.get_by_role("button",name="Selesaikan rekaman",exact=True).click();expect(recorded.get_by_role("button",name="Buat MP4 gabungan",exact=True)).to_be_enabled(timeout=30000)
                expect(rp.get_by_label("Ringkasan latihan",exact=True)).to_be_visible()
                recorded.get_by_role("button",name="Buat MP4 gabungan",exact=True).click();download=recorded.get_by_role("link",name="Unduh MP4",exact=True);expect(download).to_be_visible(timeout=90000)
                job_id=recorded.url.split("job=")[1].split("&")[0];job=requests.get(url+"/api/jobs/"+job_id).json()
                assert job["result"]["camera_only"] is True and job["result"]["camera"] is False
                assert "practice=1" in recorded.url
                with recorded.expect_download() as pending:download.click()
                mp4=stage/"latihan.mp4";pending.value.save_as(str(mp4))
                with av.open(str(mp4)) as media:
                    frames=list(media.decode(video=0));assert len(frames)>30
                    image=frames[len(frames)//2].to_ndarray(format="rgb24")
                    assert image[500,150,1]>150 and image[500,900,2]>150,"Reader/script leaked into native webcam recording"
                recorded.screenshot(path=str(stage/"practice-recorded.png"),full_page=True)
                recorded.reload();expect(download).to_be_visible();expect(recorded.get_by_role("region",name="Latihan presentasi",exact=True)).to_be_visible()
                assert recorded.get_by_label("Tempel atau ketik naskah",exact=True).input_value()==""
                assert not errors,errors;assert not external,external
                print("Recorded practice: webcam only, synchronized clock/pause/scroll, actual MP4 without script UI, history/reload privacy/no JS errors/external traffic OK",flush=True)
        finally:subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))


if __name__=="__main__":main()
