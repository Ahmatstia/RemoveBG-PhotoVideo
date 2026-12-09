import json
import subprocess
import threading
import time
from types import SimpleNamespace

import av
import imageio_ffmpeg
import numpy as np
import pytest

from removebg import api
from removebg.application import presentation_studio as studio
from removebg.domain import Cancelled
from test_audit_regressions import client  # noqa: F401


def ffmpeg(arguments):
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-loglevel","error","-y","-nostdin",*map(str,arguments)],check=True,capture_output=True)


@pytest.fixture
def items(tmp_path,monkeypatch):
    outputs=tmp_path/"results";outputs.mkdir();monkeypatch.setattr(studio,"OUTPUTS",outputs);monkeypatch.setattr(studio,"prepare_dirs",lambda:None)
    result=[]
    for label,color,freq in [("primary","red",440),("camera","blue",880)]:
        path=tmp_path/(label+".webm")
        ffmpeg(["-f","lavfi","-i",f"color={color}:s=320x180:r=20:d=1.6","-f","lavfi","-i",f"sine=frequency={freq}:sample_rate=48000:duration=1.6","-c:v","libvpx","-deadline","realtime","-b:v","300k","-c:a","libopus","-live","1",path])
        details=studio.inspect_recording_upload(path);assert details["duration"] is None
        result.append({"path":path,"filename":path.name,"details":details})
    return result


def payload(**changes):return {"duration":1.6,"position":"bottom-right","camera_size":25,"camera_delay":0,**changes}


@pytest.mark.parametrize("position,size",[("bottom-right",25),("bottom-left",20),("top-left",30),("top-right",25)])
def test_overlay_geometry_codec_seekable_duration_and_audio(items,position,size):
    originals=[item["path"].read_bytes() for item in items]
    result=studio.run_presentation_studio(items,payload(position=position,camera_size=size),threading.Event(),lambda *_:None)
    assert result["width"]==1280 and result["height"]==720 and result["duration"]==pytest.approx(1.6,abs=.12)
    with av.open(str(result["path"])) as media:
        assert media.streams.video[0].codec_context.name=="h264" and media.streams.audio[0].codec_context.name=="aac"
        media.seek(500_000);frame=next(media.decode(video=0)).to_ndarray(format="rgb24")
        w=1280*size//100//2*2;h=round(w*9/16)//2*2
        x=1280-w-16 if position.endswith("right") else 16;y=720-h-16 if position.startswith("bottom") else 16
        inside=frame[y+20:y+h-20,x+20:x+w-20].mean(axis=(0,1));assert inside[2]>220 and inside[0]<20
        outside=frame[340:380,600:680].mean(axis=(0,1));assert outside[0]>220 and outside[2]<20
    with av.open(str(result["path"])) as media:
        data=np.concatenate([frame.to_ndarray()[0] for frame in media.decode(audio=0)])
        freq=np.fft.rfftfreq(data.size,1/48000)[np.argmax(np.abs(np.fft.rfft(data)))];assert freq==pytest.approx(440,abs=3)
    assert originals==[item["path"].read_bytes() for item in items]
    assert [p.suffix for p in result["path"].parent.iterdir()]==[".mp4"]


def test_camera_offset_and_silent_single_track(items,tmp_path):
    result=studio.run_presentation_studio(items,payload(camera_delay=.5),threading.Event(),lambda *_:None)
    with av.open(str(result["path"])) as media:
        frames=list(media.decode(video=0))
        assert frames[0].to_ndarray(format="rgb24")[650,1200,0]>220
        assert frames[25].to_ndarray(format="rgb24")[650,1200,2]>220
    silent=tmp_path/"silent.webm"
    ffmpeg(["-i",items[0]["path"],"-an","-c:v","copy","-live","1",silent])
    source={"path":silent,"filename":silent.name,"details":studio.inspect_recording_upload(silent)}
    result=studio.run_presentation_studio([source],payload(),threading.Event(),lambda *_:None)
    assert not result["has_audio"] and not result["camera"]


@pytest.mark.parametrize("changes",[{"duration":None},{"duration":True},{"duration":float("nan")},{"duration":0},{"duration":1801},{"position":[]},{"position":"center"},{"camera_size":True},{"camera_size":40},{"camera_delay":-1},{"camera_delay":float("inf")},{"camera_delay":"0"}])
def test_invalid_options(items,changes):
    with pytest.raises(ValueError):studio.validate_presentation_job(payload(**changes),items)


@pytest.mark.parametrize("mirror,camera_only,pair",[(False,False,True),(True,False,True),(False,True,False),(True,True,False),(True,False,False)])
def test_camera_mirror_flips_only_camera_preserves_screen_and_old_default(items,tmp_path,mirror,camera_only,pair):
    for item in items:
        path=item["path"]
        ffmpeg(["-f","lavfi","-i","color=red:s=320x180:r=15:d=1,drawbox=x=160:y=0:w=160:h=180:color=blue:t=fill","-c:v","libvpx","-deadline","realtime","-b:v","300k","-live","1",path])
        item["details"]=studio.inspect_recording_upload(path)
    selected=items if pair else items[:1]
    result=studio.run_presentation_studio(selected,payload(camera_mirror=mirror,camera_only=camera_only),threading.Event(),lambda *_:None)
    with av.open(str(result["path"])) as media:
        frame=next(media.decode(video=0)).to_ndarray(format="rgb24")
    main_left,main_right=frame[350,250],frame[350,1000]
    assert main_left[2 if mirror and camera_only else 0]>220
    assert main_right[0 if mirror and camera_only else 2]>220
    if pair:
        x,y=944,524
        assert frame[y+90,x+60,2 if mirror else 0]>220
        assert frame[y+90,x+260,0 if mirror else 2]>220
    assert result["camera_mirror"] is mirror and result["camera_only"] is camera_only


@pytest.mark.parametrize("changes",[{"camera_mirror":1},{"camera_mirror":"false"},{"camera_mirror":None},{"camera_only":0},{"camera_only":[]},{"camera_only":True}])
def test_invalid_mirror_options(items,changes):
    with pytest.raises(ValueError,match="arah webcam"):studio.validate_presentation_job(payload(**changes),items)


def test_upload_rejection_and_cleanup(items,tmp_path,monkeypatch):
    for value in [b"",b"not a recording"]:
        path=tmp_path/"broken.webm";path.write_bytes(value)
        with pytest.raises(ValueError):studio.inspect_recording_upload(path)
    path=tmp_path/"fake.webm";ffmpeg(["-f","lavfi","-i","color=red:s=160x90:r=10:d=1","-c:v","libx264","-f","mp4",path])
    with pytest.raises(ValueError):studio.inspect_recording_upload(path)
    with pytest.raises(ValueError):studio.validate_presentation_job(payload(),[])
    with pytest.raises(ValueError):studio.validate_presentation_job(payload(),items*2)
    with pytest.raises(ValueError):studio.validate_presentation_job(payload(),[{**items[0],"details":{**items[0]["details"],"size":501*1024**2}}])
    cancel=threading.Event();cancel.set()
    with pytest.raises(Cancelled):studio.run_presentation_studio(items,payload(),cancel,lambda *_:None)
    assert not list(studio.OUTPUTS.iterdir())
    monkeypatch.setattr(studio.shutil,"disk_usage",lambda *_:SimpleNamespace(free=0))
    with pytest.raises(ValueError,match="disk"):studio.run_presentation_studio(items,payload(),threading.Event(),lambda *_:None)
    monkeypatch.setattr(studio.shutil,"disk_usage",lambda *_:SimpleNamespace(free=10**10))
    def fail(*_):raise OSError("synthetic disk failure")
    monkeypatch.setattr(studio,"run_ffmpeg",fail)
    with pytest.raises(OSError):studio.run_presentation_studio(items,payload(),threading.Event(),lambda *_:None)
    assert not list(studio.OUTPUTS.iterdir())


def test_api_pair_reservation_conversion_restore_download_delete(client,items):
    ids=[]
    for item in items:
        response=client.post("/api/uploads",data={"kind":"presentation"},files={"file":(item["filename"],item["path"].read_bytes())});assert response.status_code==200,response.text
        ids.append(response.json()["id"])
    assert client.get("/api/uploads/"+ids[0]+"/preview").headers["content-type"]=="video/webm"
    data={"payload":json.dumps({"kind":"presentation","upload_ids":ids,**payload()})}
    assert api.work_lock.acquire(timeout=2)
    try:
        accepted=client.post("/api/jobs",data=data);assert accepted.status_code==200,accepted.text
        job_id=accepted.json()["id"]
        assert client.post("/api/jobs",data=data).status_code==409
        assert client.delete("/api/uploads/"+ids[1]).status_code==409
    finally:api.work_lock.release()
    for _ in range(300):
        job=client.get("/api/jobs/"+job_id).json()
        if job["state"] not in {"queued","running"} and not api.uploads:break
        time.sleep(.03)
    assert job["state"]=="completed",job
    assert not api.uploads and not list(api.UPLOAD_DIR.iterdir())
    assert client.get(f"/api/jobs/{job_id}/files/result?download=1").status_code==200
    api.restore_jobs();assert client.get("/api/jobs/"+job_id).json()["result"]["camera"]
    assert client.delete("/api/jobs/"+job_id).status_code==200


def test_api_invalid_pair_and_queued_cancel(client,items):
    item=items[0];response=client.post("/api/uploads",data={"kind":"presentation"},files={"file":("main.webm",item["path"].read_bytes())});uid=response.json()["id"]
    for ids in [[],[uid,uid],[123],["missing"]]:
        assert client.post("/api/jobs",data={"payload":json.dumps({"kind":"presentation","upload_ids":ids,**payload()})}).status_code in {400,404}
    assert api.work_lock.acquire(timeout=2)
    try:
        accepted=client.post("/api/jobs",data={"payload":json.dumps({"kind":"presentation","upload_ids":[uid],**payload()})});job_id=accepted.json()["id"]
        assert client.post(f"/api/jobs/{job_id}/cancel").status_code==200
        for _ in range(100):
            job=client.get("/api/jobs/"+job_id).json()
            if job["state"]=="cancelled" and not api.uploads:break
            time.sleep(.01)
        assert job["state"]=="cancelled" and not api.uploads
    finally:api.work_lock.release()
