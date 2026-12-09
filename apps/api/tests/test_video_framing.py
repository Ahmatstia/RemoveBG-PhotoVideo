import json
import threading
import time

import av
import numpy as np
import pytest
from PIL import Image

from removebg import api
from removebg.application import video_studio as video
from removebg.domain import Cancelled
from test_audit_regressions import client  # noqa: F401
from test_video_studio import ffmpeg


@pytest.fixture
def grid(tmp_path, monkeypatch):
    path = tmp_path / "spatial-grid.mkv"
    width, height = 240, 160
    rgb = np.zeros((height, width, 3), dtype=np.uint8)
    rgb[:, :, 0] = np.linspace(0, 255, width, dtype=np.uint8)[None, :]
    rgb[:, :, 1] = np.linspace(0, 255, height, dtype=np.uint8)[:, None]
    rgb[:, :, 2] = 50
    with av.open(str(path), "w") as container:
        stream = container.add_stream("ffv1", rate=10); stream.width = width; stream.height = height; stream.pix_fmt = "bgr0"
        for _ in range(10):
            for packet in stream.encode(av.VideoFrame.from_ndarray(rgb, format="rgb24")):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)
    outputs = tmp_path / "results"; outputs.mkdir()
    monkeypatch.setattr(video, "OUTPUTS", outputs); monkeypatch.setattr(video, "prepare_dirs", lambda: None)
    return {"path": path, "filename": path.name, "details": video.inspect_video_studio_upload(path), "rgb": rgb}


def settings(**changes):
    return {"operation": "reframe", "ratio": "9:16", "fit": "crop", "position_x": 37, "position_y": 73, "background": "#5735a9", **changes}


def reference_image(rgb, geo, fit, background):
    image = Image.fromarray(rgb)
    if fit == "crop":
        x, y = geo["crop_x"], geo["crop_y"]
        image = image.crop((x, y, x + geo["crop_width"], y + geo["crop_height"]))
    image = image.resize((geo["scaled_width"], geo["scaled_height"]), Image.Resampling.BICUBIC)
    canvas = Image.new("RGB", (geo["width"], geo["height"]), background)
    canvas.paste(image, (geo["pad_x"], geo["pad_y"]))
    return np.asarray(canvas)


@pytest.mark.parametrize("ratio", list(video.FRAMING_RATIOS))
@pytest.mark.parametrize("fit", ["crop", "pad"])
def test_actual_four_ratios_crop_pad_positions_and_color(grid, ratio, fit):
    original = grid["path"].read_bytes()
    result = video.run_video_studio(grid, settings(ratio=ratio, fit=fit), threading.Event(), lambda *_: None)
    geo = result["framing_geometry"]
    assert (result["width"], result["height"]) == video.FRAMING_RATIOS[ratio]
    assert result["duration"] == pytest.approx(1, abs=.05)
    assert result["framing"]["background"] == "#5735a9"
    with av.open(str(result["path"])) as media:
        assert media.streams.video[0].sample_aspect_ratio == 1
        actual = next(media.decode(video=0)).to_ndarray(format="rgb24")
    expected = reference_image(grid["rgb"], geo, fit, "#5735a9")
    assert np.abs(actual[8::16, 8::16].astype(float) - expected[8::16, 8::16]).mean() < 5
    assert grid["path"].read_bytes() == original


@pytest.mark.parametrize("ratio,x,y", [("9:16", 0, 50), ("9:16", 100, 50), ("16:9", 50, 0), ("16:9", 50, 100)])
def test_crop_extremes_select_correct_spatial_region(grid, ratio, x, y):
    result = video.run_video_studio(grid, settings(ratio=ratio, position_x=x, position_y=y), threading.Event(), lambda *_: None)
    with av.open(str(result["path"])) as media:
        actual = next(media.decode(video=0)).to_ndarray(format="rgb24")
    expected = reference_image(grid["rgb"], result["framing_geometry"], "crop", "#5735a9")
    assert np.abs(actual[8::16, 8::16].astype(float) - expected[8::16, 8::16]).mean() < 5
    geo = result["framing_geometry"]
    if ratio == "9:16":
        assert geo["crop_x"] == (geo["source_width"] - geo["crop_width"] if x == 100 else 0)
    else:
        assert geo["crop_y"] == (geo["source_height"] - geo["crop_height"] if y == 100 else 0)


@pytest.mark.parametrize("rotation,sar", [(90, "4/3"), (180, "1"), (270, "1/2")])
def test_rotation_and_anamorphic_frame_match_canonical_preview(grid, tmp_path, rotation, sar):
    intermediate = tmp_path / "source.mp4"; rotated = tmp_path / "phone.mp4"
    ffmpeg(["-i", grid["path"], "-vf", "setsar=" + sar, "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", intermediate])
    ffmpeg(["-display_rotation:V:0", str(rotation), "-i", intermediate, "-c", "copy", rotated])
    item = {"path": rotated, "filename": rotated.name, "details": video.inspect_video_studio_upload(rotated)}
    result = video.run_video_studio(item, settings(ratio="1:1"), threading.Event(), lambda *_: None)
    details = item["details"]
    nw, nh = details["normalized_width"], details["normalized_height"]
    if rotation in {90, 270}:
        nw, nh = nh, nw
    normalized = np.asarray(Image.fromarray(grid["rgb"]).resize((nw, nh), Image.Resampling.BICUBIC))
    normalized = np.rot90(normalized, rotation // 90)
    expected = reference_image(normalized, result["framing_geometry"], "crop", "#5735a9")
    with av.open(str(result["path"])) as media:
        frame = next(media.decode(video=0)); assert frame.rotation == 0
        actual = frame.to_ndarray(format="rgb24")
    assert np.abs(actual[8::16, 8::16].astype(float) - expected[8::16, 8::16]).mean() < 7


@pytest.mark.parametrize("changes", [
    {"ratio": "3:2"}, {"ratio": []}, {"fit": "stretch"}, {"fit": {}},
    {"position_x": -1}, {"position_x": 101}, {"position_y": True}, {"position_x": "50"},
    {"position_x": float("nan")}, {"position_y": float("inf")},
    {"background": "red"}, {"background": "#ffff"}, {"background": []}, {"background": None},
    {"start": .1},
])
def test_invalid_framing_options(grid, changes):
    with pytest.raises(ValueError):
        video.validate_video_studio_job(settings(**changes), grid)


def test_reframe_cancel_cleanup(grid):
    event = threading.Event()
    with pytest.raises(Cancelled):
        video.run_video_studio(grid, settings(), event, lambda *_: event.set())
    assert not list(video.OUTPUTS.iterdir()) and grid["path"].is_file()


def test_api_reframe_metadata_restore_and_reject_bad_geometry(client, grid, monkeypatch):
    monkeypatch.setattr(video, "OUTPUTS", api.OUTPUTS)
    uploaded = client.post("/api/uploads", files={"file": ("grid.mkv", grid["path"].read_bytes())}, data={"kind": "video-studio"})
    assert uploaded.status_code == 200
    uid = uploaded.json()["id"]
    response = client.post("/api/jobs", data={"payload": json.dumps({"kind": "video-studio", "upload_id": uid, **settings(position_x=101)})})
    assert response.status_code == 400 and not api.uploads[uid].get("in_use")
    response = client.post("/api/jobs", data={"payload": json.dumps({"kind": "video-studio", "upload_id": uid, **settings(ratio="4:5", fit="pad")})})
    assert response.status_code == 200, response.text
    job_id = response.json()["id"]
    for _ in range(250):
        job = client.get("/api/jobs/" + job_id).json()
        if job["state"] not in {"queued", "running"} and uid not in api.uploads:
            break
        time.sleep(.05)
    assert job["state"] == "completed", job
    assert job["result"]["framing"]["ratio"] == "4:5"
    assert job["result"]["framing_geometry"]["width"] == 1080
    api.restore_jobs()
    restored = client.get("/api/jobs/" + job_id).json()
    assert restored["result"]["framing"] == job["result"]["framing"]
    assert restored["result"]["framing_geometry"] == job["result"]["framing_geometry"]
    assert client.get(f"/api/jobs/{job_id}/files/result?download=true").status_code == 200
