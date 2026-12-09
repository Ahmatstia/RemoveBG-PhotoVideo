import io
import json
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw
from pypdf import PdfReader

from removebg import api
from removebg.application import document_scanner as scanner
from removebg.domain import Cancelled
from test_audit_regressions import client  # noqa: F401


def setting(**changes):
    return {"points":[[0,0],[1,0],[1,1],[0,1]],"mode":"color","rotation":0,**changes}


@pytest.fixture
def item(tmp_path,monkeypatch):
    folder=tmp_path/"results";folder.mkdir()
    monkeypatch.setattr(scanner,"OUTPUTS",folder);monkeypatch.setattr(scanner,"prepare_dirs",lambda:None)
    path=tmp_path/"document.png"
    image=Image.new("RGB",(800,600),(240,235,220));draw=ImageDraw.Draw(image)
    draw.rectangle((80,60,720,540),fill="white")
    for box,color in [((100,80,190,170),"red"),((610,80,700,170),"green"),((610,430,700,520),"blue"),((100,430,190,520),"black")]:draw.rectangle(box,fill=color)
    for y in range(210,410,24):draw.rectangle((140,y,620,y+4),fill=(30,30,30))
    image.save(path)
    return {"path":path,"filename":path.name,"details":scanner.prepare_scan_upload(path,tmp_path/"preview.webp")}


@pytest.mark.parametrize("rotation",[0,90,180,270])
def test_crop_rotation_color_alignment_original_unchanged(item,rotation):
    original=item["path"].read_bytes()
    options=setting(points=[[.1,.1],[.9,.1],[.9,.9],[.1,.9]],rotation=rotation)
    with scanner.render_scan(item["path"],options,item["details"]) as image:
        base=(639,479)
        assert image.size==(base if rotation in (0,180) else base[::-1])
        source=np.asarray(image)
        restored=np.rot90(source,k=rotation//90)
        for (x,y),color in [((.1,.12),(255,0,0)),((.9,.12),(0,128,0)),((.9,.88),(0,0,255)),((.1,.88),(0,0,0))]:
            assert np.abs(restored[int(y*restored.shape[0]),int(x*restored.shape[1])].astype(float)-color).max()<4
    assert item["path"].read_bytes()==original


def test_projective_skew_straightens_quadrilateral(item):
    # Independent geometric check: colored marks at a non-parallel quadrilateral's corners.
    quad=[(110,40),(740,110),(660,560),(40,470)]
    image=Image.new("RGB",(800,600),(100,80,50));draw=ImageDraw.Draw(image)
    draw.polygon(quad,fill="white")
    for (x,y),color in zip(quad,["red","green","blue","black"]):draw.ellipse((x-30,y-30,x+30,y+30),fill=color)
    image.save(item["path"])
    options=setting(points=[[x/799,y/599] for x,y in quad])
    with scanner.render_scan(item["path"],options,item["details"]) as result:
        pixels=np.asarray(result)
        for (x,y),color in [((.01,.01),(255,0,0)),((.99,.01),(0,128,0)),((.99,.99),(0,0,255)),((.01,.99),(0,0,0))]:
            assert np.abs(pixels[int(y*(result.height-1)),int(x*(result.width-1))].astype(float)-color).max()<5
        assert pixels[result.height//2,result.width//2].min()>245


@pytest.mark.parametrize("mode",["color","gray","bw"])
def test_modes_preserve_dark_text_and_light_page(item,mode):
    with scanner.render_scan(item["path"],setting(mode=mode),item["details"]) as image:
        values=np.asarray(image)
        assert values[212,200].max()<60 and values[230,200].min()>230
        assert values[475,145].max()<60
        if mode=="bw":assert set(np.unique(values))<={0,255}
        if mode=="gray":assert image.mode=="L"


@pytest.mark.parametrize("options",[
    None,[],{},setting(points=[]),setting(points=[[0,0]]*4),
    setting(points=[[0,0],[1,1],[1,0],[0,1]]),
    setting(points=[[0,0],[0,1],[1,1],[1,0]]),
    setting(points=[[0,0],[1,0],[.4,.1],[0,1]]),
    setting(points=[[-.1,0],[1,0],[1,1],[0,1]]),
    setting(points=[[0,float("nan")],[1,0],[1,1],[0,1]]),
    setting(points=[[True,0],[1,0],[1,1],[0,1]]),
    setting(points=[[0,0],[.02,0],[.02,.02],[0,.02]]),
    setting(mode=[]),setting(mode="auto"),setting(rotation=True),setting(rotation=45),setting(rotation="90"),
])
def test_invalid_geometry_and_options(item,options):
    with pytest.raises(ValueError):scanner.scan_options(options,item["details"])


def test_exif_alpha_preview_and_input_limits(item,tmp_path):
    path=tmp_path/"oriented.jpg";image=Image.new("RGB",(100,200),"white")
    exif=Image.Exif();exif[274]=6;image.save(path,exif=exif)
    details=scanner.prepare_scan_upload(path,tmp_path/"exif.webp")
    assert (details["width"],details["height"])==(200,100)
    with scanner.render_scan(path,setting(),details) as result:assert result.size==(199,99)
    alpha=tmp_path/"alpha.png";Image.new("RGBA",(80,80),(255,0,0,0)).save(alpha)
    details=scanner.prepare_scan_upload(alpha,tmp_path/"alpha.webp")
    with scanner.render_scan(alpha,setting(),details) as result:assert result.getpixel((30,30))==(255,255,255)
    for name,contents in [("broken.png",b"not an image"),("empty.jpg",b"")]:
        bad=tmp_path/name;bad.write_bytes(contents)
        with pytest.raises(ValueError):scanner.prepare_scan_upload(bad,tmp_path/"bad.webp")
        assert not (tmp_path/"bad.webp").exists()
    small=tmp_path/"tiny.png";Image.new("RGB",(63,100)).save(small)
    with pytest.raises(ValueError,match="64"):scanner.prepare_scan_upload(small,tmp_path/"tiny.webp")
    animated=tmp_path/"anim.png";Image.new("RGB",(80,80),"white").save(animated,save_all=True,append_images=[Image.new("RGB",(80,80),"black")])
    with pytest.raises(ValueError):scanner.prepare_scan_upload(animated,tmp_path/"anim.webp")


def test_limits_preview_size_and_pdf_page_order(item):
    details={**item["details"],"width":6000,"height":3000}
    clean=scanner.scan_options(setting(),details);assert clean["width"]==3000 and clean["height"]<=1500
    large={**item,"details":{**details,"size":1}}
    with pytest.raises(ValueError,match="40 MP"):scanner.validate_scan_job({"pages":[setting()]*10},[large]*10)
    with pytest.raises(ValueError):scanner.validate_scan_job({"pages":[setting()]},[item]*2)
    with pytest.raises(ValueError):scanner.validate_scan_job({"pages":[]},[])
    with pytest.raises(ValueError):scanner.validate_scan_job({"pages":[setting()]*11},[item]*11)
    with pytest.raises(ValueError):scanner.validate_scan_job({"pages":[setting()]*5},[{**item,"details":{**item["details"],"size":25*1024**2}}]*5)
    options={"pages":[setting(),setting(rotation=90,mode="gray")]}
    result=scanner.run_document_scan([item,item],options,threading.Event(),lambda *_:None)
    reader=PdfReader(result["path"]);assert len(reader.pages)==2
    assert float(reader.pages[0].mediabox.width)>float(reader.pages[0].mediabox.height)
    assert float(reader.pages[1].mediabox.width)<float(reader.pages[1].mediabox.height)
    assert all(not page.extract_text() for page in reader.pages)
    assert result["pages"]==2 and result["preview"].is_file() and result["output_bytes"]>0


def test_cancel_disk_write_failure_cleanup(item,monkeypatch):
    options={"pages":[setting()]};cancel=threading.Event();cancel.set()
    with pytest.raises(Cancelled):scanner.run_document_scan([item],options,cancel,lambda *_:None)
    assert not list(scanner.OUTPUTS.iterdir())
    monkeypatch.setattr(scanner.shutil,"disk_usage",lambda *_:SimpleNamespace(free=0))
    with pytest.raises(ValueError,match="512 MB"):scanner.run_document_scan([item],options,threading.Event(),lambda *_:None)
    assert not list(scanner.OUTPUTS.iterdir())
    monkeypatch.setattr(scanner.shutil,"disk_usage",lambda *_:SimpleNamespace(free=10**10))
    def fail(*_):raise OSError("synthetic write failure")
    monkeypatch.setattr(scanner.Canvas,"save",fail)
    with pytest.raises(OSError):scanner.run_document_scan([item],options,threading.Event(),lambda *_:None)
    assert not list(scanner.OUTPUTS.iterdir())


@pytest.mark.parametrize("format,suffix",[("JPEG","jpg"),("PNG","png"),("WEBP","webp")])
def test_supported_formats_real_decode(item,tmp_path,format,suffix):
    path=tmp_path/("source."+suffix)
    with Image.open(item["path"]) as image:image.save(path,format)
    details=scanner.prepare_scan_upload(path,tmp_path/(suffix+".webp"))
    with scanner.render_scan(path,setting(mode="gray"),details,preview=True) as result:
        assert result.size==(799,599) and result.mode=="L"


def test_mid_job_cancel_and_output_cap_clean_partial_files(item,monkeypatch):
    cancel=threading.Event()
    def progress(value,_):
        if value>.1:cancel.set()
    with pytest.raises(Cancelled):scanner.run_document_scan([item,item],{"pages":[setting(),setting()]},cancel,progress)
    assert not list(scanner.OUTPUTS.iterdir())
    monkeypatch.setattr(scanner,"MAX_OUTPUT_BYTES",16)
    with pytest.raises(ValueError,match="200 MB"):scanner.run_document_scan([item],{"pages":[setting()]},threading.Event(),lambda *_:None)
    assert not list(scanner.OUTPUTS.iterdir())


def test_api_preview_reservation_job_restore_delete(client,item):
    uploaded=client.post("/api/uploads",data={"kind":"document-scan"},files={"file":("foto.png",item["path"].read_bytes())})
    assert uploaded.status_code==200,uploaded.text
    uid=uploaded.json()["id"]
    preview=client.post(f"/api/uploads/{uid}/scan-preview",json=setting())
    assert preview.status_code==200 and preview.headers["content-type"]=="image/png"
    with Image.open(io.BytesIO(preview.content)) as image:assert image.size==(799,599)
    assert client.post(f"/api/uploads/{uid}/scan-preview",json=setting(rotation=45)).status_code==400
    assert client.post("/api/uploads/missing/scan-preview",json=setting()).status_code==404
    assert client.post("/api/jobs",data={"payload":json.dumps({"kind":"document-scan","upload_ids":[uid],"pages":[setting(rotation=45)]})}).status_code==400
    assert not api.uploads[uid].get("in_use")
    payload={"payload":json.dumps({"kind":"document-scan","upload_ids":[uid],"pages":[setting()]})}
    assert api.work_lock.acquire(timeout=2)
    try:
        accepted=client.post("/api/jobs",data=payload);assert accepted.status_code==200,accepted.text
        job_id=accepted.json()["id"]
        assert client.post("/api/jobs",data=payload).status_code==409
        assert client.delete("/api/uploads/"+uid).status_code==409
    finally:api.work_lock.release()
    for _ in range(200):
        job=client.get("/api/jobs/"+job_id).json()
        if job["state"] not in {"queued","running"} and not api.uploads:break
        time.sleep(.03)
    assert job["state"]=="completed",job
    assert not api.uploads and not list(api.UPLOAD_DIR.iterdir())
    result=client.get(f"/api/jobs/{job_id}/files/result?download=1");assert result.status_code==200
    assert len(PdfReader(io.BytesIO(result.content)).pages)==1
    api.restore_jobs();assert client.get("/api/jobs/"+job_id).json()["kind"]=="document-scan"
    assert client.post(f"/api/uploads/{uid}/scan-preview",json=setting()).status_code==404
    assert client.delete("/api/jobs/"+job_id).status_code==200


def test_upload_cap_and_queued_cancel_cleanup(client,item,monkeypatch):
    monkeypatch.setattr(api,"MAX_PDF_BYTES",8)
    assert client.post("/api/uploads",data={"kind":"document-scan"},files={"file":("foto.png",b"synthetic large file")}).status_code==413
    assert not api.uploads
    monkeypatch.setattr(api,"MAX_PDF_BYTES",25*1024**2)
    response=client.post("/api/uploads",data={"kind":"document-scan"},files={"file":("foto.png",item["path"].read_bytes())});uid=response.json()["id"]
    assert api.work_lock.acquire(timeout=2)
    try:
        accepted=client.post("/api/jobs",data={"payload":json.dumps({"kind":"document-scan","upload_ids":[uid],"pages":[setting()]})});job_id=accepted.json()["id"]
        assert client.post("/api/jobs/"+job_id+"/cancel").status_code==200
        for _ in range(100):
            job=client.get("/api/jobs/"+job_id).json()
            if job["state"]=="cancelled" and not api.uploads:break
            time.sleep(.01)
        assert job["state"]=="cancelled" and not api.uploads and not list(api.UPLOAD_DIR.iterdir())
    finally:api.work_lock.release()
