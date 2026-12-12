import json
import threading
import time
import wave

import av
import numpy as np
import pytest

from removebg import api
from removebg.application import subtitles as sub, transcription
from removebg.domain import Cancelled
from test_audit_regressions import client  # noqa: F401
from test_video_studio import ffmpeg


def document(text="Hello world", **changes):
    return {"segments": [{"start": .4, "end": 1.4, "text": text}], "style": {"font_size": 6, "background": True}, **changes}


@pytest.fixture
def source(tmp_path, monkeypatch):
    path=tmp_path/"source.mp4"
    ffmpeg(["-f","lavfi","-i","color=blue:s=640x360:r=20:d=3","-f","lavfi","-i","sine=frequency=880:sample_rate=48000:duration=3",
            "-c:v","libx264","-c:a","aac","-pix_fmt","yuv420p",path])
    output=tmp_path/"results";output.mkdir()
    monkeypatch.setattr(sub,"OUTPUTS",output);monkeypatch.setattr(sub,"prepare_dirs",lambda:None)
    return {"path":path,"filename":"synthetic.mp4","details":sub.inspect_video_studio_upload(path)}


@pytest.mark.parametrize("value,expected",[("Auto","Auto"),("otomatis","Auto"),("ar","arabic"),("Arabic","arabic"),("en","english"),("Indonesian","indonesian")])
def test_languages(value,expected):
    assert sub.language_name(value)==expected


@pytest.mark.parametrize("value",[None,[],True,"not a language",""])
def test_unknown_languages(value):
    with pytest.raises(ValueError):sub.language_name(value)


@pytest.mark.parametrize("cue",[
    {"start":-.1},{"end":4},{"start":float('nan')},{"end":float('inf')},{"start":True},
    {"start":1.4},{"start":1.39},{"text":""},{"text":"a"*281},{"text":"a\nb\nc\nd"},{"text":"hello\x00world"},
])
def test_reject_invalid_cues(cue):
    doc=document();doc["segments"][0].update(cue)
    with pytest.raises(ValueError):sub.validate_document(doc,3)


def test_valid_document_rtl_nonoverlap_and_style():
    doc=document("مرحبا بالعالم\nHello world")
    assert sub.validate_document(doc,3)==doc
    assert sub.validate_document(document(segments=[{"start":0,"end":1,"text":"a"},{"start":1,"end":2,"text":"b"}]),3)
    for doc in [document(segments=[]),document(segments=[{"start":0,"end":1,"text":"a"}]*2001),
                document(segments=[{"start":0,"end":2,"text":"a"},{"start":1,"end":3,"text":"b"}]),
                document(style={"font_size":True,"background":True}),document(style={"font_size":4,"background":"yes"})]:
        with pytest.raises(ValueError):sub.validate_document(doc,3)


def test_auto_segmentation_and_formats_preserve_language():
    words=[{"text":"Hello", "start":0,"end":.5},{"text":" world.","start":.4,"end":1},
           {"text":"مرحبا", "start":2,"end":2.4},{"text":" بالعالم", "start":2.4,"end":3.2}]
    doc=sub.automatic_segments(words,3)
    assert doc["segments"]==[{"start":0,"end":1,"text":"Hello world."},{"start":2,"end":3,"text":"مرحبا بالعالم"}]
    assert "00:00:02,000 --> 00:00:03,000\nمرحبا بالعالم" in sub.srt_text(doc)
    assert sub.timecode(3599.9996)=="01:00:00,000"
    assert sub.timecode(3599.9996,True)=="1:00:00.00"
    ass=sub.ass_text(document(r"Folder C:\Data {name}"),{"normalized_width":640,"normalized_height":360},"Arial")
    assert "\\\u2060Data" in ass and "\\{name\\}" in ass
    assert "shaping" not in ass


def fake_asr(wav,folder,title,url,language,name,progress,cancel):
    with wave.open(str(wav)) as audio:
        assert audio.getnchannels()==1 and audio.getframerate()==16000 and audio.getsampwidth()==2
        assert 2.9 < audio.getnframes()/16000 < 3.1
    assert language in {"Auto","english","arabic"}
    progress(.5,"Synthetic speech fixture")
    path=folder/"words.json"
    path.write_text(json.dumps({"sentences":[{"words":[{"start":.4,"end":1.4,"text":"Hello world."},{"start":1.6,"end":2.6,"text":" مرحبا بالعالم"}]}]},ensure_ascii=False),encoding="utf-8")
    return {"json":str(path)}


def wait_job(client,job_id):
    deadline=time.monotonic()+30
    while time.monotonic()<deadline:
        job=client.get('/api/jobs/'+job_id).json()
        if job['state'] not in {'queued','running'} and all(uid not in api.uploads for uid in api.jobs[job_id].get('upload_ids',[])):return job
        time.sleep(.05)
    raise AssertionError('Job timed out')


def test_generation_copy_audio_cleanup_and_no_speech(source,monkeypatch):
    monkeypatch.setattr(transcription,"transcribe_wav",fake_asr)
    original=source['path'].read_bytes()
    result=sub.generate_subtitles(source,'en',threading.Event(),lambda *_:None)
    assert result['language']=='english' and len(result['document']['segments'])==2
    assert result['files']['source'].read_bytes()==original and source['path'].read_bytes()==original
    assert not (result['files']['source'].parent/'work').exists()
    monkeypatch.setattr(transcription,'transcribe_wav',lambda *args:(_ for _ in ()).throw(ValueError('Tidak ada ucapan')))
    previous=set(sub.OUTPUTS.iterdir())
    with pytest.raises(ValueError,match='ucapan'):sub.generate_subtitles(source,'Auto',threading.Event(),lambda *_:None)
    assert set(sub.OUTPUTS.iterdir())==previous


def test_real_arabic_mp4_text_timing_audio_and_cleanup(source,tmp_path):
    original=source['path'].read_bytes()
    result=sub.export_subtitles(source,document("مرحبا بالعالم"),'synthetic-parent',threading.Event(),lambda *_:None)
    assert result['duration']==pytest.approx(3,abs=.1) and result['has_audio']
    with av.open(str(result['files']['result'])) as media:
        frames=list(media.decode(video=0))
        before=frames[2].to_ndarray(format='rgb24');during=frames[18].to_ndarray(format='rgb24');after=frames[-3].to_ndarray(format='rgb24')
        assert ((during[250:,:,:]>170).all(axis=2)).sum()>80
        assert ((before[250:,:,:]>170).all(axis=2)).sum()==0
        assert ((after[250:,:,:]>170).all(axis=2)).sum()==0
        from PIL import Image
        Image.fromarray(during).save(tmp_path/'arabic-caption-frame.png')
    with av.open(str(result['files']['result'])) as media:
        assert media.streams.video[0].codec_context.name=='h264' and media.streams.audio[0].codec_context.name=='aac'
        data=np.concatenate([f.to_ndarray()[0] for f in media.decode(audio=0)])
        freq=np.fft.rfftfreq(data.size,1/48000)[np.abs(np.fft.rfft(data)).argmax()]
        assert freq==pytest.approx(880,abs=3)
    assert 'مرحبا بالعالم' in result['files']['srt'].read_text(encoding='utf-8')
    assert source['path'].read_bytes()==original and not (result['files']['result'].parent/'work').exists()
    event=threading.Event();event.set()
    previous=set(sub.OUTPUTS.iterdir())
    with pytest.raises(Cancelled):sub.export_subtitles(source,document(),'parent',event,lambda *_:None)
    assert set(sub.OUTPUTS.iterdir())==previous


def test_api_lifecycle_saved_corrections_export_pin_restore_and_disk_failure(client,source,monkeypatch):
    monkeypatch.setattr(sub,'OUTPUTS',api.OUTPUTS)
    monkeypatch.setattr(transcription,'transcribe_wav',fake_asr)
    original=source['path'].read_bytes()
    response=client.post('/api/uploads',data={'kind':'subtitle'},files={'file':('original.mp4',original)})
    assert response.status_code==200,response.text
    uid=response.json()['id']
    accepted=client.post('/api/jobs',data={'payload':json.dumps({'kind':'subtitle','operation':'transcribe','upload_id':uid,'language':'arabic'})})
    assert accepted.status_code==200,accepted.text
    job=wait_job(client,accepted.json()['id']);assert job['state']=='completed',job
    parent_id=job['id'];assert uid not in api.uploads
    assert client.get(job['result']['files']['source']['url']).content==original
    doc=client.get(f'/api/jobs/{parent_id}/subtitle-document').json();doc['segments'][0]['text']='Koreksi manusia.'
    assert client.put(f'/api/jobs/{parent_id}/subtitle-document',json=doc).status_code==200
    assert 'Koreksi manusia.' in client.get(f'/api/jobs/{parent_id}/subtitle-srt').text
    save=api.save_jobs_locked
    monkeypatch.setattr(api,'save_jobs_locked',lambda **kw:(_ for _ in ()).throw(OSError('disk full')))
    bad=document('Tidak tersimpan')
    assert client.put(f'/api/jobs/{parent_id}/subtitle-document',json=bad).status_code==507
    assert client.get(f'/api/jobs/{parent_id}/subtitle-document').json()==doc
    monkeypatch.setattr(api,'save_jobs_locked',save)
    api.restore_jobs()
    assert client.get(f'/api/jobs/{parent_id}/subtitle-document').json()==doc
    api.work_lock.acquire()
    try:
        response=client.post('/api/jobs',data={'payload':json.dumps({'kind':'subtitle','operation':'export','source_job_id':parent_id,'document':doc})})
        assert response.status_code==200,response.text
        export_id=response.json()['id']
        assert client.delete('/api/jobs/'+parent_id).status_code==409
        api.jobs[parent_id]['finished_at']-=api.JOB_RETENTION_SECONDS+10
        assert any(j['id']==parent_id for j in client.get('/api/jobs').json()['jobs'])
    finally:api.work_lock.release()
    exported=wait_job(client,export_id);assert exported['state']=='completed',exported
    assert exported['source_job_id']==parent_id and exported['result']['document']==doc
    assert 'Koreksi manusia.' in client.get(exported['result']['files']['srt']['url']).text
    assert client.delete('/api/jobs/'+parent_id).status_code==200
    assert client.get(exported['result']['files']['result']['url']).status_code==200
    assert source['path'].read_bytes()==original


def test_invalid_api_options_and_silent_upload(client,source,tmp_path):
    assert client.post('/api/jobs',data={'payload':json.dumps({'kind':[]})}).status_code==400
    for payload in [{'operation':'unknown'},{'operation':'export','source_job_id':[]},{'operation':'transcribe','upload_id':'missing'}]:
        assert client.post('/api/jobs',data={'payload':json.dumps({'kind':'subtitle',**payload})}).status_code in {400,404}
    path=tmp_path/'silent.mp4'
    ffmpeg(['-f','lavfi','-i','color=blue:s=160x96:r=20:d=1','-c:v','libx264',path])
    response=client.post('/api/uploads',data={'kind':'subtitle'},files={'file':('silent.mp4',path.read_bytes())})
    assert response.status_code==400 and not list(api.UPLOAD_DIR.iterdir())


def test_delayed_audio_keeps_initial_silence_in_recognition_and_export(source,tmp_path,monkeypatch):
    path=tmp_path/'delayed.mp4'
    ffmpeg(['-f','lavfi','-i','color=blue:s=320x180:r=20:d=3','-itsoffset','0.7','-f','lavfi','-i','sine=frequency=880:sample_rate=48000:duration=2.3',
            '-c:v','libx264','-c:a','aac','-pix_fmt','yuv420p',path])
    def recognize(wav,folder,*args):
        with wave.open(str(wav)) as audio:
            samples=np.frombuffer(audio.readframes(audio.getnframes()),dtype='<i2')
            assert len(samples)==pytest.approx(48000,abs=32)
            assert np.abs(samples[:8000]).max()<5 and np.abs(samples[18000:22000]).max()>500
        output=folder/'words.json';output.write_text(json.dumps({'sentences':[{'words':[{'start':.8,'end':1.5,'text':'Aligned speech'}]}]}))
        return {'json':str(output)}
    monkeypatch.setattr(transcription,'transcribe_wav',recognize)
    item={'path':path,'filename':path.name,'details':sub.inspect_subtitle_upload(path)}
    result=sub.generate_subtitles(item,'english',threading.Event(),lambda *_:None)
    assert result['document']['segments'][0]['start']==.8
    exported=sub.export_subtitles(item,result['document'],'parent',threading.Event(),lambda *_:None)
    with av.open(str(exported['files']['result'])) as media:
        samples=np.concatenate([frame.to_ndarray()[0] for frame in media.decode(audio=0)])
        assert np.abs(samples[:24000]).max()<.001 and np.abs(samples[54000:66000]).max()>.03


def test_nonzero_video_timeline_is_rejected_before_wrong_subtitles(source,tmp_path):
    path=tmp_path/'nonzero.mkv'
    ffmpeg(['-i',source['path'],'-output_ts_offset','2','-c','copy',path])
    with pytest.raises(ValueError,match='Timeline'):sub.inspect_subtitle_upload(path)
