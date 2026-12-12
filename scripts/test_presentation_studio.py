"""Real MediaRecorder/IndexedDB/FFmpeg tests using synthetic sources, never user devices."""
import json
import io
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import av
import numpy as np
import requests
from playwright.sync_api import expect,sync_playwright

ROOT=Path(__file__).resolve().parents[1]
SOURCES=r"""(() => {
 window.syntheticStreams=[];window.stopCount=0;window.failStorage=false;
 const originalStop=MediaStreamTrack.prototype.stop;
 MediaStreamTrack.prototype.stop=function(){window.stopCount++;return originalStop.call(this);};
 const originalPut=IDBObjectStore.prototype.put;
 IDBObjectStore.prototype.put=function(){if(window.failStorage&&this.name==='chunks')throw new DOMException('Synthetic quota full','QuotaExceededError');return originalPut.apply(this,arguments);};
 const originalDestination=AudioContext.prototype.createMediaStreamDestination;
 AudioContext.prototype.createMediaStreamDestination=function(){window.lastDestinationContext=this;return originalDestination.call(this);};
 function video(color,label){
   const canvas=document.createElement('canvas');canvas.width=640;canvas.height=360;
   const ctx=canvas.getContext('2d');let tick=0;
   function paint(){ctx.fillStyle=color;ctx.fillRect(0,0,640,360);if(label==='Webcam'){ctx.fillStyle='#00dc00';ctx.fillRect(0,0,160,360);}ctx.fillStyle='white';ctx.font='26px sans-serif';ctx.fillText(label,30,65);ctx.font='18px sans-serif';ctx.fillText('Sumber sintetis '+tick++,30,105);}
   paint();setInterval(paint,65);return canvas.captureStream(15).getVideoTracks()[0];
 }
 function sound(hz){const audio=new AudioContext();const oscillator=audio.createOscillator();oscillator.frequency.value=hz;const gain=audio.createGain();gain.gain.value=.18;const destination=audio.createMediaStreamDestination();oscillator.connect(gain).connect(destination);oscillator.start();audio.resume();return destination.stream.getAudioTracks()[0];}
 if(!navigator.mediaDevices)return;
 navigator.mediaDevices.getDisplayMedia=async function(options){
   window.displayActivation=navigator.userActivation.isActive;
   if(window.failDisplay)throw new DOMException('Synthetic rejected','NotAllowedError');
   const stream=new MediaStream([video('#e52c21','Materi presentasi'),...(options.audio?[sound(880)]:[])]);
   window.syntheticStreams.push(stream);window.displayStream=stream;
   if(window.delayDisplay)await new Promise(resolve=>window.resolveDisplay=resolve);
   return stream;
 };
 navigator.mediaDevices.getUserMedia=async function(options){
   if(window.failDevices)throw new DOMException('Synthetic unavailable','NotReadableError');
   const stream=new MediaStream([...(options.video?[video('#1742d1','Webcam')]:[]),...(options.audio?[sound(440)]:[])]);
   window.syntheticStreams.push(stream);window.deviceStream=stream;return stream;
 };
 navigator.mediaDevices.enumerateDevices=async()=>[{kind:'videoinput',deviceId:'fake-camera',label:'Kamera sintetis'},{kind:'audioinput',deviceId:'fake-mic',label:'Mikrofon sintetis'}];
 const originalFetch=window.fetch;
 window.fetch=function(url,init){if(window.failJob&&String(url).endsWith('/api/jobs')&&init?.body instanceof FormData)return Promise.resolve(new Response(JSON.stringify({detail:'Simulasi gagal mengirim MP4'}),{status:507,headers:{'Content-Type':'application/json'}}));return originalFetch.apply(this,arguments);};
})();
"""


def wait_chunks(page,count=1):
    deadline=time.monotonic()+30
    while time.monotonic()<deadline:
        ready=page.evaluate("""async count=>{const db=await new Promise((resolve,reject)=>{let r=indexedDB.open('mytools-presentation-v1',1);r.onsuccess=()=>resolve(r.result);r.onerror=reject;});try{const list=await new Promise(resolve=>{let r=db.transaction('recordings').objectStore('recordings').getAll();r.onsuccess=()=>resolve(r.result)});const x=list.sort((a,b)=>b.createdAt-a.createdAt)[0];return !!x&&x.state==='open'&&x.primaryChunks>=count&&(!x.camera||x.cameraChunks>=count);}finally{db.close();}}""",count)
        if ready:return
        page.wait_for_timeout(200)
    raise AssertionError("Timed out waiting for real persisted recorder chunks")


def prepare(page):
    button=page.get_by_role("button",name="Pilih sumber & periksa",exact=True)
    expect(button).to_be_enabled(timeout=30000);button.click()
    expect(page.get_by_role("button",name="Mulai merekam",exact=True)).to_be_visible()
    page.wait_for_function("document.querySelector('[aria-label=\"Pratinjau sumber utama\"]').readyState>=2")


def main():
    assert (ROOT/"apps/web/out/presentation-studio/index.html").is_file(),"Build the web app first."
    stage=Path(tempfile.mkdtemp(prefix="mytools-presentation-"));web=stage/"apps/web";web.mkdir(parents=True)
    for name in ["run.ps1","apps/web/package.json"]:shutil.copy2(ROOT/name,stage/name)
    shutil.copytree(ROOT/"apps/api/src/removebg",stage/"apps/api/src/removebg",ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT/"apps/web/out",web/"out");(stage/".venv").symlink_to(ROOT/".venv",target_is_directory=True)
    scratch=stage/"temp";scratch.mkdir();print("Artifacts: "+str(stage),flush=True)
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
            with sync_playwright() as pw,pw.chromium.launch(channel="chrome",headless=True,args=["--autoplay-policy=no-user-gesture-required"]) as browser:
                context=browser.new_context(viewport={"width":1540,"height":1100},accept_downloads=True)
                def route(request):
                    if request.request.url.startswith((url+"/","blob:","data:")):request.continue_()
                    else:external.append(request.request.url);request.abort()
                context.route("**/*",route);context.add_init_script(SOURCES)
                page=context.new_page();page.set_default_timeout(30000);page.on("pageerror",lambda reason:errors.append(str(reason)));page.on("dialog",lambda dialog:dialog.accept())
                page.goto(url+"/presentation-studio/rekam/");expect(page.get_by_role("heading",name="Rekam presentasi",exact=True)).to_be_visible()
                # Rejected source and device failures release any source already opened.
                page.evaluate("window.failDisplay=true");page.get_by_role("button",name="Pilih sumber & periksa",exact=True).click();expect(page.locator(".pr-error")).to_contain_text("Izin dibatalkan")
                page.evaluate("window.failDisplay=false;window.failDevices=true");page.get_by_role("button",name="Pilih sumber & periksa",exact=True).click();expect(page.locator(".pr-error")).to_contain_text("Perangkat tidak dapat")
                assert page.evaluate("window.displayStream.getTracks().every(t=>t.readyState==='ended')")
                page.evaluate("window.failDevices=false;window.delayDisplay=true");page.get_by_role("button",name="Pilih sumber & periksa",exact=True).click()
                page.get_by_role("button",name="Batalkan persiapan",exact=True).click();page.evaluate("window.delayDisplay=false;window.resolveDisplay()")
                page.wait_for_function("window.displayStream.getTracks().every(t=>t.readyState==='ended')")
                page.get_by_label("Nama rekaman",exact=True).fill("Demo tugas sintetis")
                page.get_by_label("Posisi webcam",exact=True).select_option("top-left");page.get_by_label("Ukuran webcam",exact=True).select_option("20")
                page.get_by_label("Audio layar/tab jika tersedia",exact=True).check();prepare(page)
                assert page.evaluate("window.displayActivation"),"Display picker lost transient user activation"
                direction=page.get_by_label("Arah webcam",exact=True)
                expect(direction).to_be_enabled();assert direction.input_value()=="normal"
                direction.select_option("mirror")
                assert page.get_by_label("Pratinjau webcam",exact=True).evaluate("v=>getComputedStyle(v).transform").startswith("matrix(-1")
                assert page.get_by_label("Pratinjau sumber utama",exact=True).evaluate("v=>getComputedStyle(v).transform")=="none"
                direction.select_option("normal")
                assert page.get_by_label("Pratinjau webcam",exact=True).evaluate("v=>getComputedStyle(v).transform")=="none"
                direction.select_option("mirror")
                expect(page.get_by_label("Posisi webcam",exact=True)).to_be_disabled()
                page.get_by_role("button",name="Mulai merekam",exact=True).click();expect(page.get_by_text("Sedang merekam",exact=True)).to_be_visible();wait_chunks(page,2)
                expect(direction).to_be_disabled()
                page.get_by_role("button",name="Jeda",exact=True).click();timer=page.get_by_label("Durasi rekaman",exact=True).inner_text();page.wait_for_timeout(1200);assert page.get_by_label("Durasi rekaman",exact=True).inner_text()==timer
                page.get_by_role("button",name="Lanjutkan",exact=True).click();page.wait_for_timeout(1700)
                page.get_by_role("button",name="Bisukan mikrofon",exact=True).click();assert page.evaluate("!window.deviceStream.getAudioTracks()[0].enabled")
                page.get_by_role("button",name="Aktifkan mikrofon",exact=True).click()
                page.screenshot(path=str(stage/"presentation-desktop.png"),full_page=True)
                page.get_by_role("button",name="Berhenti & simpan",exact=True).click()
                try:expect(page.get_by_role("button",name="Buat MP4 gabungan",exact=True)).to_be_enabled(timeout=30000)
                except Exception:
                    (stage/"failed-state.txt").write_text(page.locator("body").inner_text()+"\nErrors: "+repr(errors),encoding="utf-8")
                    page.screenshot(path=str(stage/"failed-state.png"),full_page=True)
                    raise
                assert page.evaluate("window.syntheticStreams.every(s=>s.getTracks().every(t=>t.readyState==='ended'))")
                with page.expect_download() as pending:page.get_by_role("link",name="Unduh utama mentah",exact=True).click()
                pending.value.save_as(str(stage/"primary.webm"))
                with page.expect_download() as pending:page.get_by_role("link",name="Unduh webcam mentah",exact=True).click()
                pending.value.save_as(str(stage/"camera.webm"))
                page.evaluate("window.failJob=true");page.get_by_role("button",name="Buat MP4 gabungan",exact=True).click();expect(page.locator(".pr-error")).to_contain_text("Simulasi gagal")
                assert page.get_by_role("link",name="Unduh utama mentah",exact=True).count()==1
                page.evaluate("window.failJob=false");page.get_by_role("button",name="Buat MP4 gabungan",exact=True).click()
                download=page.get_by_role("link",name="Unduh MP4",exact=True);expect(download).to_be_visible(timeout=90000)
                job_id=page.url.split("job=")[1];job=requests.get(url+"/api/jobs/"+job_id).json();assert job["state"]=="completed"
                stored=page.evaluate("""async()=>{const db=await new Promise(resolve=>{const r=indexedDB.open('mytools-presentation-v1',1);r.onsuccess=()=>resolve(r.result)});try{return await new Promise(resolve=>{const r=db.transaction('recordings').objectStore('recordings').getAll();r.onsuccess=()=>resolve(r.result)});}finally{db.close();}}""")
                (stage/"recording-metadata.json").write_text(json.dumps(stored),encoding="utf-8")
                assert stored[0]["cameraMirror"] is True and stored[0]["cameraOnly"] is False
                assert job["result"]["camera_mirror"] is True and job["result"]["camera_only"] is False
                assert abs(stored[0]["duration"]-job["result"]["duration"])<.4,(stored[0],job["result"])
                with page.expect_download() as pending:download.click()
                mp4=stage/"presentation.mp4";pending.value.save_as(str(mp4))
                with av.open(str(mp4)) as media:
                    assert len(media.streams.video)==1 and len(media.streams.audio)==1
                    assert media.streams.video[0].codec_context.name=="h264"
                    frames=list(media.decode(video=0));assert len(frames)>40
                    rgb=frames[len(frames)//2].to_ndarray(format="rgb24")
                    assert rgb[130,150,2]>150 and rgb[500,900,0]>150
                    assert rgb[130,245,1]>150 and rgb[130,245,2]<40,"Camera marker was not mirrored in MP4"
                with av.open(str(mp4)) as media:
                    data=np.concatenate([frame.to_ndarray()[0] for frame in media.decode(audio=0)])
                    spectrum=np.abs(np.fft.rfft(data));freq=np.fft.rfftfreq(data.size,1/48000)
                    assert spectrum[np.abs(freq-440)<5].max()>10 and spectrum[np.abs(freq-880)<5].max()>10
                result_player=page.get_by_label("Hasil rekaman MP4",exact=True)
                page.wait_for_function("{const video=document.querySelector('[aria-label=\"Hasil rekaman MP4\"]');video&&video.readyState>=2&&Number.isFinite(video.duration);}")
                result_player.evaluate("video=>{video.muted=true;video.currentTime=.2;return video.play();}")
                page.wait_for_function("document.querySelector('[aria-label=\"Hasil rekaman MP4\"]').currentTime>.5")
                result_player.evaluate("video=>video.pause()")
                page.screenshot(path=str(stage/"presentation-result.png"),full_page=True)
                with context.expect_page() as pending:page.get_by_role("link",name="Potong di Video Studio",exact=True).click()
                editor=pending.value;editor.on("pageerror",lambda reason:errors.append(str(reason)))
                expect(editor.get_by_text("rekaman-presentasi.mp4",exact=True)).to_be_visible(timeout=60000);editor.close()
                page.reload();expect(download).to_be_visible();expect(page.locator(".pr-history li")).to_have_count(1)
                page.get_by_role("button",name="Buka cadangan",exact=True).click();expect(page.get_by_role("link",name="Unduh utama mentah",exact=True)).to_be_visible()
                page.get_by_role("button",name="Buat MP4 gabungan",exact=True).click();expect(download).to_be_visible(timeout=90000)
                rebuilt=requests.get(url+"/api/jobs/"+page.url.split("job=")[1]).json();assert rebuilt["result"]["camera_mirror"] is True
                print("Real dual MediaRecorder + mixed audio -> IndexedDB -> pause/resume -> raw downloads -> actual MP4 geometry/audio -> Video Studio handoff/history OK",flush=True)
                # Camera-only recovery from an interrupted tab (no synthetic user devices are accessed).
                page.get_by_role("button",name="Webcam saja",exact=True).click();page.get_by_label("Nama rekaman",exact=True).fill("Sesi terputus sintetis");prepare(page)
                direction.select_option("mirror")
                assert page.get_by_label("Pratinjau sumber utama",exact=True).evaluate("v=>getComputedStyle(v).transform").startswith("matrix(-1")
                page.get_by_role("button",name="Mulai merekam",exact=True).click();wait_chunks(page,2)
                other=context.new_page();other.on("dialog",lambda dialog:dialog.accept());other.on("pageerror",lambda reason:errors.append(str(reason)))
                other.goto(url+"/presentation-studio/rekam/");prepare(other);other.get_by_role("button",name="Mulai merekam",exact=True).click();expect(other.locator(".pr-error")).to_contain_text("tab MyTools lain")
                other.get_by_role("button",name="Tutup pratinjau",exact=True).click()
                other.get_by_role("button",name="Hapus cadangan Demo tugas sintetis",exact=True).click();expect(other.locator(".pr-error")).to_contain_text("tab MyTools lain")
                expect(other.locator(".pr-history li").filter(has_text="Demo tugas sintetis")).to_have_count(1);other.close()
                page.reload();expect(page.locator(".pr-history li")).to_have_count(2)
                page.locator(".pr-history li").filter(has_text="Sesi terputus sintetis").get_by_role("button",name="Buka cadangan",exact=True).click();expect(page.get_by_role("link",name="Unduh utama mentah",exact=True)).to_be_visible()
                page.get_by_role("button",name="Buat MP4 gabungan",exact=True).click();expect(download).to_be_visible(timeout=90000)
                camera_job=requests.get(url+"/api/jobs/"+page.url.split("job=")[1]).json()
                assert camera_job["result"]["camera_only"] is True and camera_job["result"]["camera_mirror"] is True
                response=requests.get(url+"/api/jobs/"+camera_job["id"]+"/files/result",timeout=30)
                with av.open(io.BytesIO(response.content)) as media:
                    frame=next(media.decode(video=0)).to_ndarray(format="rgb24")
                    assert frame[500,1200,1]>150 and frame[500,200,2]>150
                # Local quota failure stops capture and preserves in-tab data for immediate download.
                page.get_by_label("Nama rekaman",exact=True).fill("Kuota sintetis");prepare(page)
                page.get_by_role("button",name="Mulai merekam",exact=True).click();page.evaluate("window.failStorage=true")
                expect(page.locator(".pr-saved")).to_contain_text("Cadangan belum lengkap",timeout=30000)
                assert page.evaluate("{const event=new Event('beforeunload',{cancelable:true});dispatchEvent(event);event.defaultPrevented;}")
                expect(page.get_by_role("link",name="Unduh utama mentah",exact=True)).to_be_visible();page.evaluate("window.failStorage=false")
                for width in (320,390,768,1024,1540):
                    page.set_viewport_size({"width":width,"height":950});assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),width
                page.set_viewport_size({"width":390,"height":900});page.screenshot(path=str(stage/"presentation-mobile.png"),full_page=True)
                row=page.locator(".pr-history li").filter(has_text="Kuota sintetis");row.get_by_role("button",name="Hapus cadangan Kuota sintetis",exact=True).click();expect(row).to_have_count(0)
                # Device loss flushes all recorders, rather than silently continuing a missing webcam.
                page.get_by_role("button",name="Layar & presentasi",exact=True).click();prepare(page);page.get_by_role("button",name="Mulai merekam",exact=True).click();wait_chunks(page,1)
                page.evaluate("{let track=window.deviceStream.getVideoTracks()[0];track.stop();track.dispatchEvent(new Event('ended'));}")
                try:expect(page.get_by_role("button",name="Buat MP4 gabungan",exact=True)).to_be_enabled(timeout=30000)
                except Exception:
                    (stage/"device-loss-state.txt").write_text(page.locator("body").inner_text()+"\nErrors: "+repr(errors),encoding="utf-8")
                    page.screenshot(path=str(stage/"device-loss-state.png"),full_page=True)
                    raise
                expect(page.locator(".pr-saved")).to_contain_text("terputus")
                assert page.evaluate("window.syntheticStreams.every(s=>s.getTracks().every(t=>t.readyState==='ended'))")
                page.get_by_role("button",name="Webcam saja",exact=True).click();page.get_by_label("Mikrofon",exact=True).uncheck();prepare(page)
                page.get_by_role("button",name="Mulai merekam",exact=True).click();wait_chunks(page,1)
                page.get_by_role("button",name="Berhenti & simpan",exact=True).click();expect(page.get_by_role("button",name="Buat MP4 gabungan",exact=True)).to_be_enabled()
                page.get_by_role("button",name="Buat MP4 gabungan",exact=True).click();expect(download).to_be_visible(timeout=90000)
                silent_job=requests.get(url+"/api/jobs/"+page.url.split("job=")[1]).json();assert silent_job["result"]["has_audio"] is False
                page.get_by_label("Mikrofon",exact=True).check();prepare(page);page.get_by_role("button",name="Mulai merekam",exact=True).click();wait_chunks(page,1)
                page.evaluate("window.lastDestinationContext.suspend()")
                expect(page.get_by_role("button",name="Buat MP4 gabungan",exact=True)).to_be_enabled(timeout=30000)
                expect(page.locator(".pr-saved")).to_contain_text("Pemrosesan audio terhenti")
                assert not errors,errors;assert not external,external
                print("Permission/cancel cleanup, camera-only interrupted recovery, cross-tab lock, quota fallback, device loss, mobile/no JS errors/external traffic OK",flush=True)
        finally:subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))


if __name__=="__main__":main()
