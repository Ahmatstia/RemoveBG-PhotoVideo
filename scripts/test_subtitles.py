"""Real isolated subtitle UI/API/FFmpeg regression; ASR is a deterministic speech fixture."""
import io
import json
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
from playwright.sync_api import expect, sync_playwright

ROOT=Path(__file__).resolve().parents[1]


def model_checks(stage):
    compiled=stage/'compiled'
    subprocess.run([str(ROOT/'apps/web/node_modules/.bin/tsc.cmd'),str(ROOT/'apps/web/features/subtitles/subtitle-model.ts'),
                    '--outDir',str(compiled),'--target','ES2022','--module','commonjs','--skipLibCheck'],check=True,capture_output=True)
    checks=compiled/'checks.cjs'
    checks.write_text("""const assert=require('node:assert/strict');const {activeCue,documentError,timeLabel}=require('./subtitle-model.js');
const cues=[{start:.4,end:1.4,text:'Hello'},{start:1.8,end:3.2,text:'مرحبا'}];
const style={font_size:4,background:true};assert.equal(documentError({segments:cues,style},4),'');
assert.equal(activeCue(cues,.4),cues[0]);assert.equal(activeCue(cues,1.4),undefined);assert.equal(activeCue(cues,1.8),cues[1]);
assert.ok(documentError({segments:[],style},4));assert.ok(documentError({segments:[{...cues[0],start:NaN}],style},4));
assert.ok(documentError({segments:[cues[0],{...cues[1],start:.9}],style},4));
assert.ok(documentError({segments:[{...cues[0],text:''}],style},4));assert.equal(timeLabel(60.125),'01:00.125');
console.log('Client cue boundaries, empty/invalid/overlapping edits and time labels OK');
""",encoding='utf-8')
    result=subprocess.run(['node',str(checks)],capture_output=True,text=True,check=True);print(result.stdout.strip(),flush=True)


def main():
    stage=Path(tempfile.mkdtemp(prefix='mytools-subtitle-browser-'));print('Artifacts:',stage,flush=True)
    model_checks(stage)
    web=stage/'apps/web';web.mkdir(parents=True)
    shutil.copytree(ROOT/'apps/web/out',web/'out')
    shutil.copytree(ROOT/'apps/api/src/removebg',stage/'apps/api/src/removebg',ignore=shutil.ignore_patterns('__pycache__'))
    scratch=stage/'temp';scratch.mkdir()
    with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    runner=stage/'run_test_api.py'
    runner.write_text('''import json,time,wave
from removebg import api
from removebg.application import transcription
from removebg.domain import Cancelled
def fixture(wav,folder,title,url,language,name,progress,cancel):
    with wave.open(str(wav)) as audio:
        assert audio.getnchannels()==1 and audio.getframerate()==16000
    assert language in ('arabic','Auto','english')
    for _ in range(20):
        if cancel.wait(.1):raise Cancelled('Pembuatan subtitle dibatalkan.')
    path=folder/'fixture.json'
    path.write_text(json.dumps({'sentences':[{'words':[{'start':.4,'end':1.4,'text':'Hello world.'},{'start':1.8,'end':3.2,'text':' مرحبا بالعالم'}]}]},ensure_ascii=False),encoding='utf-8')
    return {'json':str(path)}
transcription.transcribe_wav=fixture
api.main()
''',encoding='utf-8')
    env={**os.environ,'PYTHONPATH':str(stage/'apps/api/src'),'TMP':str(scratch),'TEMP':str(scratch),'MYTOOLS_PORT':str(port),
         'MYTOOLS_OPEN_BROWSER':'0','PYTHONDONTWRITEBYTECODE':'1','HF_HUB_OFFLINE':'1'}
    import imageio_ffmpeg
    video=stage/'speech-fixture.mp4';silent=stage/'silent.mp4'
    for path,audio in [(video,True),(silent,False)]:
        args=['-f','lavfi','-i','color=blue:s=640x360:r=20:d=4']
        if audio:args+=['-f','lavfi','-i','sine=frequency=880:sample_rate=48000:duration=4','-c:a','aac']
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-nostdin','-y',*args,'-c:v','libx264','-pix_fmt','yuv420p',str(path)],check=True,capture_output=True)
    original=video.read_bytes();errors=[];external=[]
    with (stage/'api.log').open('w',encoding='utf-8') as log:
      server=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-B',str(runner)],cwd=stage,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
      try:
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            assert server.poll() is None,(stage/'api.log').read_text(encoding='utf-8',errors='replace')[-3000:]
            try:
                if requests.get(url+'/api/health',timeout=2).ok:break
            except requests.RequestException:pass
            time.sleep(.5)
        else:raise AssertionError('Isolated API not ready')
        with sync_playwright() as pw,pw.chromium.launch(channel='chrome',headless=True) as browser:
            context=browser.new_context(viewport={'width':1540,'height':1100},accept_downloads=True)
            def route(request):
                if request.request.url.startswith((url+'/','blob:','data:')):request.continue_()
                else:external.append(request.request.url);request.abort()
            context.route('**/*',route)
            page=context.new_page();page.set_default_timeout(20000)
            page.on('pageerror',lambda error:errors.append(str(error)));page.on('dialog',lambda dialog:dialog.accept())
            page.goto(url+'/video-studio/subtitle/')
            expect(page.get_by_role('heading',name='Subtitle otomatis',exact=True)).to_be_visible()
            picker=page.get_by_label('Video untuk subtitle',exact=True);expect(picker).to_be_enabled();picker.set_input_files(str(silent))
            expect(page.locator('.su-workspace [role="alert"]')).to_contain_text('audio')
            picker.set_input_files(str(video));expect(page.get_by_text('speech-fixture.mp4',exact=False)).to_be_visible()
            page.get_by_label('Bahasa ucapan',exact=True).fill('arabic')
            page.get_by_role('button',name='Buat subtitle otomatis',exact=True).click()
            text=page.get_by_role('textbox',name='Teks subtitle',exact=True);expect(text).to_have_value('Hello world.',timeout=45000)
            parent_id=page.url.split('job=')[1]
            assert len(page.locator('.su-cue').all())==2
            text.fill('مرحبا بالعالم')
            assert page.evaluate("{const event=new Event('beforeunload',{cancelable:true});dispatchEvent(event);event.defaultPrevented;}")
            player=page.get_by_label('Pratinjau video subtitle',exact=True)
            page.wait_for_function("document.querySelector('[aria-label=\"Pratinjau video subtitle\"]').readyState>=2")
            player.evaluate("v=>{v.currentTime=.8;v.dispatchEvent(new Event('seeked'));}")
            caption=page.get_by_label('Subtitle pada waktu pemutar',exact=True);expect(caption).to_contain_text('مرحبا بالعالم')
            assert caption.locator('span').evaluate("n=>getComputedStyle(n).direction")=='rtl'
            page.get_by_role('button',name='Putar bagian',exact=True).click()
            page.wait_for_function("{const v=document.querySelector('[aria-label=\"Pratinjau video subtitle\"]');v.paused&&v.currentTime>=1.4&&v.currentTime<1.65;}")
            expect(caption).not_to_be_visible()
            page.get_by_role('button',name='Simpan koreksi',exact=True).click();expect(page.get_by_role('status').filter(has_text='Koreksi tersimpan.')).to_be_visible()
            page.reload();expect(text).to_have_value('مرحبا بالعالم')
            page.locator('.su-cue').nth(1).click()
            page.get_by_label('Awal (detik)',exact=True).fill('.5')
            expect(page.locator('.su-workspace [role="alert"]')).to_contain_text('bertumpuk')
            expect(page.get_by_role('button',name='Ekspor MP4 bersubtitle',exact=True)).to_be_disabled()
            page.get_by_label('Awal (detik)',exact=True).fill('1.8')
            with page.expect_download() as pending:page.get_by_role('button',name='Unduh SRT',exact=True).click()
            srt=stage/'corrected.srt';pending.value.save_as(str(srt));assert 'مرحبا بالعالم' in srt.read_text(encoding='utf-8')
            fail=[True]
            def create_route(route):
                if route.request.method=='POST' and fail[0]:
                    fail[0]=False;route.fulfill(status=507,json={'detail':'Simulasi antrean penuh; koreksi tetap tersimpan.'})
                else:route.continue_()
            page.route('**/api/jobs',create_route)
            export_button=page.get_by_role('button',name='Ekspor MP4 bersubtitle',exact=True);expect(export_button).to_be_enabled(timeout=30000)
            export_button.click();expect(page.locator('.su-workspace [role="alert"]')).to_contain_text('Simulasi antrean penuh')
            export_button.click()
            download=page.get_by_role('link',name='Unduh MP4 bersubtitle',exact=True);expect(download).to_be_visible(timeout=60000)
            export_id=page.url.split('export_job=')[1]
            output=page.get_by_label('Hasil MP4 bersubtitle',exact=True)
            output.evaluate("async v=>{v.muted=true;await v.play();}")
            page.wait_for_function("document.querySelector('[aria-label=\"Hasil MP4 bersubtitle\"]').currentTime>.7")
            output.evaluate('v=>v.pause()')
            with page.expect_download() as pending:download.click()
            mp4=stage/'captioned.mp4';pending.value.save_as(str(mp4))
            with av.open(str(mp4)) as media:
                assert len(media.streams.audio)==1 and media.streams.video[0].codec_context.name=='h264'
                frames=list(media.decode(video=0));before=frames[2].to_ndarray(format='rgb24');during=frames[16].to_ndarray(format='rgb24');after=frames[-3].to_ndarray(format='rgb24')
                assert ((during[250:]>170).all(axis=2)).sum()>30
                assert not ((before[250:]>170).all(axis=2)).any() and not ((after[250:]>170).all(axis=2)).any()
                from PIL import Image
                Image.fromarray(during).save(stage/'arabic-mp4-frame.png')
            page.locator('.su-cue').first.click();text.fill('Koreksi setelah ekspor')
            expect(page.get_by_text('Perubahan terbaru belum masuk ke video ini.',exact=False)).to_be_visible()
            expect(page.get_by_role('link',name='Unduh MP4 versi sebelumnya',exact=True)).to_be_visible()
            page.get_by_role('button',name='Simpan koreksi',exact=True).click()
            page.get_by_role('button',name='Pekerjaan terbaru',exact=True).click()
            page.locator('.job-center-panel').locator(f'a[href="/video-studio/subtitle/?job={export_id}"]').click()
            expect(page.get_by_role('link',name='Unduh MP4 versi sebelumnya',exact=True)).to_be_visible()
            expect(text).to_have_value('Koreksi setelah ekspor')
            player.evaluate("async v=>{v.muted=true;v.currentTime=.8;await v.play();}")
            page.wait_for_function("document.querySelector('[aria-label=\"Pratinjau video subtitle\"]').currentTime>1")
            player.evaluate('v=>v.pause()')
            output.evaluate("async v=>{v.muted=true;v.currentTime=.8;await v.play();}")
            page.wait_for_function("document.querySelector('[aria-label=\"Hasil MP4 bersubtitle\"]').currentTime>1")
            output.evaluate('v=>v.pause()')
            page.screenshot(path=str(stage/'subtitle-desktop.png'),full_page=True,caret='initial')
            for width in (320,390,768,1024,1540):
                page.set_viewport_size({'width':width,'height':950});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),width
            page.set_viewport_size({'width':390,'height':900});page.screenshot(path=str(stage/'subtitle-mobile.png'),full_page=True,caret='initial')
            print('Real upload/audio extraction -> fixture ASR -> editor -> RTL preview -> corrected SRT -> actual captioned MP4/timing/audio -> recovery/stale export/mobile OK',flush=True)
            # Presentation handoff uses the real upload endpoint after a synthetic recording response.
            recording='a'*32
            page.route('**/api/jobs/'+recording,lambda route:route.fulfill(json={'id':recording,'kind':'presentation','state':'completed','result':{'files':{'result':{}}}}))
            page.route('**/api/jobs/'+recording+'/files/result',lambda route:route.fulfill(body=original,content_type='video/mp4'))
            page.goto(url+'/video-studio/subtitle/?presentation_job='+recording)
            expect(page.get_by_text('rekaman-presentasi.mp4',exact=False)).to_be_visible(timeout=30000)
            page.get_by_role('button',name='Buat subtitle otomatis',exact=True).click()
            cancel=page.get_by_role('button',name='Batalkan pembuatan subtitle',exact=True);expect(cancel).to_be_visible();cancel.click()
            expect(page.get_by_text('Dibatalkan',exact=True)).to_be_visible(timeout=30000)
            oversized='b'*32
            page.route('**/api/jobs/'+oversized,lambda route:route.fulfill(json={'id':oversized,'kind':'presentation','state':'completed','result':{'output_bytes':501*1048576,'files':{'result':{}}}}))
            page.goto(url+'/video-studio/subtitle/?presentation_job='+oversized)
            expect(page.locator('.su-workspace [role="alert"]')).to_contain_text('melebihi 500 MB')
            stored=requests.get(url+'/api/jobs/'+parent_id).json();stored['result']['files'].pop('source')
            page.route('**/api/jobs/'+parent_id,lambda route:route.fulfill(json=stored))
            page.goto(url+'/video-studio/subtitle/?job='+parent_id)
            expect(text).to_have_value('Koreksi setelah ekspor')
            expect(page.get_by_role('button',name='Unduh SRT',exact=True)).to_be_enabled()
            expect(export_button).to_be_disabled()
            assert video.read_bytes()==original and not errors,errors
            assert not external,external
            print('Silent input rejected, failed export preserves draft, presentation handoff, cancellation, original unchanged and no external traffic/JS errors OK',flush=True)
      finally:subprocess.run(['taskkill','/PID',str(server.pid),'/T','/F'],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)


if __name__=='__main__':main()
