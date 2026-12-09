import io
import json
import threading
import time
from contextlib import closing
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, FloatObject, NameObject, RectangleObject

from removebg import api
from removebg.application import pdf_editor as editor
from removebg.domain import Cancelled
from test_audit_regressions import client  # noqa: F401


@pytest.fixture
def items(tmp_path, monkeypatch):
    outputs = tmp_path / "results"; outputs.mkdir()
    monkeypatch.setattr(editor, "OUTPUTS", outputs); monkeypatch.setattr(editor, "prepare_dirs", lambda: None)
    pdf = tmp_path / "source.pdf"
    writer = PdfWriter()
    for _ in range(2):
        page = writer.add_blank_page(width=400, height=300)
        content = DecodedStreamObject(); content.set_data(b"0.75 0.9 1 rg 0 0 400 300 re f\n")
        page[NameObject("/Contents")] = writer._add_object(content)
    writer.write(pdf)
    png = tmp_path / "signature.png"
    image = Image.new("RGBA", (200, 80), (0, 0, 0, 0))
    ImageDraw.Draw(image).line([(10, 60), (45, 10), (60, 65), (95, 30), (155, 55), (190, 10)], fill=(0, 0, 0, 255), width=5)
    image.save(png)
    result = []
    for path in (pdf, png):
        details = editor.prepare_editor_upload(path, path.with_suffix(".preview.webp"))
        result.append({"path": path, "filename": path.name, "details": details})
    return result


def text(**changes):
    return {"id": "name", "page": 1, "type": "text", "text": "Nama: André\n06/12/2026", "font_size": 14,
            "color": "#e00000", "x": .1, "y": .2, **changes}


def signature(**changes):
    return {"id": "sig", "page": 1, "type": "signature", "x": .65, "y": .65, "width": .2, **changes}


def render(path, index=0):
    return np.asarray(Image.open(io.BytesIO(editor.render_editor_page(path, index))).convert("RGB"))


@pytest.mark.parametrize("rotation,unit,cropped", [(0, 1, False), (90, 1, True), (180, 1, True), (270, 1, True), (0, 2, True), (90, 2, True), (270, .5, True)])
def test_text_signature_position_rotation_crop_units_and_alpha(items, rotation, unit, cropped):
    path = items[0]["path"]
    writer = PdfWriter(clone_from=PdfReader(path))
    for page in writer.pages:
        if cropped:
            page.cropbox = RectangleObject((35, 25, 365, 275))
        page.rotate(rotation); page[NameObject("/UserUnit")] = FloatObject(unit)
    buffer = io.BytesIO(); writer.write(buffer); path.write_bytes(buffer.getvalue())
    items[0]["details"] = editor.prepare_editor_upload(path, path.with_suffix(".preview.webp"))
    original = path.read_bytes()
    payload = {"elements": [text(font_size=10 if unit == .5 else 14), signature(), text(id="page2", page=2, text="Halaman kedua", font_size=10 if unit == .5 else 14, x=.2, y=.4)]}
    _, _, clean = editor.validate_pdf_editor_job(payload, items)
    result = editor.run_pdf_editor(items, payload, threading.Event(), lambda *_: None)
    after = PdfReader(result["path"])
    assert len(after.pages) == 2 and after.pages[0].rotation == rotation
    assert after.pages[0].cropbox == PdfReader(path).pages[0].cropbox
    assert "André" in after.pages[0].extract_text()
    assert "Halaman kedua" in after.pages[1].extract_text()
    before, actual = render(path), render(result["path"])
    assert actual.shape == before.shape
    h, w = actual.shape[:2]
    allowed = np.zeros((h, w), dtype=bool)
    for entry in clean[:2]:
        x, y = int(entry["x"] * w), int(entry["y"] * h)
        width, height = int(entry["box_width"] * w) + 3, int(entry["box_height"] * h) + 3
        allowed[max(0,y-3):y+height, max(0,x-3):x+width] = True
        delta = np.abs(actual[y:y+height, x:x+width].astype(float) - before[y:y+height, x:x+width]).max(axis=2)
        assert (delta > 20).sum() > 10
    changed = np.abs(actual.astype(float) - before).max(axis=2) > 20
    assert (changed & ~allowed).sum() < 10, (rotation, unit, cropped)
    # Transparent corners do not paint an opaque white rectangle on the blue source.
    sx, sy = int(clean[1]["x"] * w) + 2, int(clean[1]["y"] * h) + 2
    assert np.abs(actual[sy, sx].astype(float) - before[sy, sx]).max() < 4
    assert path.read_bytes() == original
    assert result["edited_pages"] == [1, 2] and result["preview_page"] == 1


@pytest.mark.parametrize("changes", [
    {"id": ""}, {"page": 0}, {"page": True}, {"page": 3}, {"type": "link"},
    {"x": -.1}, {"x": float("nan")}, {"y": float("inf")}, {"x": True}, {"x": .99},
    {"font_size": 1}, {"font_size": 200}, {"font_size": "14"}, {"color": "red"}, {"color": []},
    {"text": ""}, {"text": " "}, {"text": "x"*501}, {"text": "a\n"*11}, {"text": "中文🙂"}, {"text": None},
])
def test_invalid_text_and_layout_rejected(items, changes):
    with pytest.raises(ValueError):
        editor.validate_pdf_editor_job({"elements": [text(**changes)]}, items)


def test_invalid_elements_signatures_and_character_limits(items):
    for elements in (None, [], [text()] * 101, [text(), text()], [signature(width=1)], [signature(width=-.1)]):
        with pytest.raises(ValueError):
            editor.validate_pdf_editor_job({"elements": elements}, items)
    with pytest.raises(ValueError, match="Pilih PNG"):
        editor.validate_pdf_editor_job({"elements": [signature()]}, items[:1])
    with pytest.raises(ValueError):
        editor.validate_pdf_editor_job({"elements": [text()]}, list(reversed(items)))
    paragraph = ("x"*49 + "\n")*9 + "x"*50
    with pytest.raises(ValueError, match="10.000"):
        editor.validate_pdf_editor_job({"elements": [text(id=str(i), text=paragraph, font_size=6, x=0, y=0) for i in range(21)]}, items)


def test_signature_invalid_empty_animated_and_pixel_bounds(items, tmp_path):
    path = tmp_path / "bad.png"
    for data in (b"", b"invalid synthetic png"):
        path.write_bytes(data)
        with pytest.raises(ValueError): editor.signature_image(path)
    Image.new("RGBA", (10, 10), (0,0,0,0)).save(path)
    with pytest.raises(ValueError, match="seluruhnya transparan"): editor.signature_image(path)
    Image.new("RGB", (4097, 1), "black").save(path)
    with pytest.raises(ValueError, match="4.096"): editor.signature_image(path)
    Image.new("RGB", (10, 10), "black").save(path, "JPEG")
    with pytest.raises(ValueError, match="PNG diam"): editor.signature_image(path)
    Image.new("RGBA", (10, 10), "black").save(path, save_all=True, append_images=[Image.new("RGBA", (10,10), "red")], loop=0)
    with pytest.raises(ValueError, match="PNG diam"): editor.signature_image(path)


def test_cancel_disk_and_write_failure_cleanup(items, monkeypatch):
    event = threading.Event(); event.set()
    with pytest.raises(Cancelled): editor.run_pdf_editor(items, {"elements": [text()]}, event, lambda *_: None)
    assert not list(editor.OUTPUTS.iterdir())
    with pytest.raises(Cancelled): editor.run_pdf_editor(items, {"elements": [text()]}, threading.Event(), lambda *_: (_ for _ in ()).throw(Cancelled("test")))
    assert not list(editor.OUTPUTS.iterdir())
    real_usage = editor.shutil.disk_usage
    monkeypatch.setattr(editor.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    with pytest.raises(ValueError, match="512 MB"): editor.run_pdf_editor(items, {"elements": [text()]}, threading.Event(), lambda *_: None)
    monkeypatch.setattr(editor.shutil, "disk_usage", real_usage)
    def fail(*_): raise OSError("synthetic disk failure")
    monkeypatch.setattr(PdfWriter, "write", fail)
    with pytest.raises(OSError): editor.run_pdf_editor(items, {"elements": [text()]}, threading.Event(), lambda *_: None)
    assert not list(editor.OUTPUTS.iterdir()) and all(item["path"].is_file() for item in items)


def test_editor_api_font_pages_reservations_export_restore_cleanup(client, items, monkeypatch):
    monkeypatch.setattr(editor, "OUTPUTS", api.OUTPUTS)
    config = client.get("/api/pdf-editor/config"); assert config.status_code == 200
    assert config.json()["advances"][str(ord("A"))] > 0
    assert client.get(config.json()["font_url"]).headers["content-type"] == "font/ttf"
    uploads = []
    for item in items:
        response = client.post("/api/uploads", data={"kind":"pdf-editor"}, files={"file": (item["filename"], item["path"].read_bytes())})
        assert response.status_code == 200, response.text
        uploads.append(response.json())
    uid = uploads[0]["id"]
    assert client.get(f"/api/uploads/{uid}/editor-page/2").headers["content-type"] == "image/png"
    assert client.get(f"/api/uploads/{uid}/editor-page/3").status_code == 404
    ids = [item["id"] for item in uploads]
    form = {"payload":json.dumps({"kind":"pdf-editor", "upload_ids":ids, "elements":[text(), signature()]})}
    assert api.work_lock.acquire(timeout=2)
    try:
        response = client.post("/api/jobs", data=form); assert response.status_code == 200, response.text
        job_id = response.json()["id"]
        assert client.post("/api/jobs", data=form).status_code == 409
        assert client.delete("/api/uploads/" + uid).status_code == 409
    finally:
        api.work_lock.release()
    for _ in range(150):
        job = client.get("/api/jobs/" + job_id).json()
        if job["state"] not in {"queued", "running"} and not api.uploads:
            break
        time.sleep(.05)
    assert job["state"] == "completed", job
    assert not list(api.UPLOAD_DIR.iterdir())
    api.restore_jobs()
    assert client.get("/api/jobs/"+job_id).json()["result"]["elements"] == 2
    assert client.get(f"/api/jobs/{job_id}/files/result?download=true").status_code == 200
    assert client.get(f"/api/uploads/{uid}/editor-page/1").status_code == 404
    assert client.delete("/api/jobs/"+job_id).status_code == 200


def test_editor_upload_limits_and_required_inputs(client, monkeypatch):
    monkeypatch.setattr(api, "MAX_SIGNATURE_BYTES", 8)
    response = client.post("/api/uploads", data={"kind":"pdf-editor"}, files={"file":("large.png",b"synthetic large file")})
    assert response.status_code == 413 and not api.uploads
    response = client.post("/api/jobs", data={"payload": json.dumps({"kind":"pdf-editor", "elements":[text()]})})
    assert response.status_code == 400


def test_repeated_signature_reuses_image_resource(items):
    result = editor.run_pdf_editor(items, {"elements": [signature(id="one", page=1), signature(id="two", page=2)]}, threading.Event(), lambda *_: None)
    reader = PdfReader(result["path"])
    references = [next(iter(page["/Resources"]["/XObject"].values())).idnum for page in reader.pages]
    assert references[0] == references[1]


def test_editor_queued_cancel_releases_both_uploads(client, items):
    ids = []
    for item in items:
        response = client.post("/api/uploads", data={"kind":"pdf-editor"}, files={"file":(item["filename"],item["path"].read_bytes())})
        assert response.status_code == 200; ids.append(response.json()["id"])
    assert api.work_lock.acquire(timeout=2)
    try:
        response = client.post("/api/jobs", data={"payload":json.dumps({"kind":"pdf-editor","upload_ids":ids,"elements":[text(),signature()]})})
        assert response.status_code == 200
        job_id = response.json()["id"]
        assert client.post("/api/jobs/"+job_id+"/cancel").status_code == 200
        for _ in range(100):
            job = client.get("/api/jobs/"+job_id).json()
            if job["state"] == "cancelled" and not api.uploads: break
            time.sleep(.01)
        assert job["state"] == "cancelled" and not job["result"]
        assert not api.uploads and not list(api.UPLOAD_DIR.iterdir())
    finally:
        api.work_lock.release()
