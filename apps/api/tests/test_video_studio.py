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
from removebg.application import video_studio as video
from removebg.domain import Cancelled
from test_audit_regressions import client  # noqa: F401


def ffmpeg(arguments):
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-nostdin", "-y", *map(str, arguments)], check=True, capture_output=True)


@pytest.fixture
def source(tmp_path, monkeypatch):
    path = tmp_path / "red-blue.mkv"
    ffmpeg(["-f", "lavfi", "-i", "color=red:s=160x96:r=20:d=1.5", "-f", "lavfi", "-i", "color=blue:s=160x96:r=20:d=1.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=1.5",
            "-filter_complex", "[0:v][2:a][1:v][3:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]", "-c:v", "ffv1", "-pix_fmt", "yuv444p", "-c:a", "pcm_s16le", path])
    outputs = tmp_path / "results"; outputs.mkdir()
    monkeypatch.setattr(video, "OUTPUTS", outputs)
    monkeypatch.setattr(video, "prepare_dirs", lambda: None)
    return {"path": path, "filename": path.name, "details": video.inspect_video_studio_upload(path)}


def payload(**changes):
    return {"operation": "trim", "start": 1.75, "end": 2.4, **changes}


def test_trim_correct_frames_audio_and_duration(source):
    original = source["path"].read_bytes()
    result = video.run_video_studio(source, payload(), threading.Event(), lambda *_: None)
    assert result["duration"] == pytest.approx(.65, abs=.051)
    with av.open(str(result["path"])) as media:
        assert media.streams.video[0].codec_context.name == "h264"
        assert media.streams.audio[0].codec_context.name == "aac"
        frames = list(media.decode(video=0))
        assert len(frames) == 13
        for frame in frames:
            rgb = frame.to_ndarray(format="rgb24").mean(axis=(0, 1))
            assert rgb[2] > 200 and rgb[0] < 30
    with av.open(str(result["path"])) as media:
        samples = np.concatenate([frame.to_ndarray()[0] for frame in media.decode(audio=0)])
        frequency = np.fft.rfftfreq(samples.size, 1 / 48000)[np.argmax(np.abs(np.fft.rfft(samples)))]
        assert frequency == pytest.approx(880, abs=3)
    assert source["path"].read_bytes() == original
    assert [file.suffix for file in result["path"].parent.iterdir()] == [".mp4"]


@pytest.mark.parametrize("preset", ["small", "balanced", "quality"])
def test_compression_presets_and_actual_savings(source, preset):
    result = video.run_video_studio(source, {"operation": "compress", "preset": preset}, threading.Event(), lambda *_: None)
    assert (result["width"], result["height"]) == (160, 96)
    assert result["duration"] == pytest.approx(3, abs=.05)
    assert result["output_bytes"] < result["input_bytes"]
    assert result["saved_percent"] == pytest.approx((1 - result["output_bytes"] / source["details"]["size"]) * 100)


@pytest.mark.parametrize("style", ["silent-odd", "rotated", "anamorphic", "portrait"])
def test_odd_pixels_phone_rotation_sar_and_portrait_downscale(source, tmp_path, style):
    path = tmp_path / (style + ".mkv")
    if style == "silent-odd":
        ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=322x182:rate=20:duration=1", "-vf", "crop=321:181:exact=1", "-c:v", "ffv1", "-pix_fmt", "yuv444p", path])
        expected = (320, 180)
    elif style == "rotated":
        intermediate = tmp_path / "base.mp4"; path = tmp_path / "phone.mp4"
        ffmpeg(["-i", source["path"], "-c:v", "libx264", "-c:a", "aac", intermediate])
        ffmpeg(["-display_rotation:v:0", "90", "-i", intermediate, "-c", "copy", path])
        expected = (96, 160)
    elif style == "anamorphic":
        ffmpeg(["-i", source["path"], "-vf", "setsar=4/3", "-c:v", "ffv1", "-c:a", "copy", path])
        expected = (212, 96)
    else:
        ffmpeg(["-f", "lavfi", "-i", "color=teal:s=800x1200:r=20:d=1", "-c:v", "ffv1", path])
        expected = (720, 1080)
    item = {"path": path, "filename": path.name, "details": video.inspect_video_studio_upload(path)}
    if style == "silent-odd":
        assert (item["details"]["width"], item["details"]["height"]) == (321, 181)
    if style == "rotated":
        assert item["details"]["rotation"] in {90, 270}
    result = video.run_video_studio(item, {"operation": "compress", "preset": "small"}, threading.Event(), lambda *_: None)
    assert (result["width"], result["height"]) == expected
    assert result["rotation"] == 0
    assert result["has_audio"] == item["details"]["has_audio"]
    with av.open(str(result["path"])) as media:
        assert media.streams.video[0].sample_aspect_ratio == 1


@pytest.mark.parametrize("changes", [
    {"operation": "join"}, {"operation": []}, {"preset": {}}, {"preset": "unknown"},
    {"start": -.1}, {"end": 5}, {"start": 2, "end": 1}, {"start": 1, "end": 1},
    {"start": 1, "end": 1.01}, {"start": True}, {"end": "2"}, {"end": float("nan")}, {"start": float("inf")},
    {"operation": "compress"},
])
def test_invalid_options(source, changes):
    with pytest.raises(ValueError):
        video.validate_video_studio_job(payload(**changes), source)


def test_cancel_before_and_during_encoding_cleanup(source):
    original = source["path"].read_bytes()
    for initial in (True, False):
        event = threading.Event()
        if initial:
            event.set()
        with pytest.raises(Cancelled):
            video.run_video_studio(source, payload(), event, lambda *_: event.set())
        assert not list(video.OUTPUTS.iterdir())
    assert source["path"].read_bytes() == original


def test_disk_failure_corrupt_input_and_truncated_output(source, monkeypatch):
    usage = video.shutil.disk_usage
    monkeypatch.setattr(video.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    with pytest.raises(ValueError, match="ruang disk"):
        video.run_video_studio(source, payload(), threading.Event(), lambda *_: None)
    monkeypatch.setattr(video.shutil, "disk_usage", usage)
    encode = video._encode
    monkeypatch.setattr(video, "_encode", lambda item, target, operation, preset, start, duration, *args: encode(item, target, operation, preset, start, .15, *args))
    with pytest.raises(ValueError, match="Durasi hasil"):
        video.run_video_studio(source, payload(), threading.Event(), lambda *_: None)
    monkeypatch.setattr(video, "_encode", encode)
    source["path"].write_bytes(b"synthetic invalid video")
    with pytest.raises(ValueError, match="Konversi gagal"):
        video.run_video_studio(source, payload(), threading.Event(), lambda *_: None)
    assert not list(video.OUTPUTS.iterdir())


def test_hdr_rejected_and_local_protocol_allowlist(source, tmp_path):
    hdr = tmp_path / "hdr.mkv"
    ffmpeg(["-i", source["path"], "-vf", "setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc", "-c:v", "libx264", "-c:a", "copy", hdr])
    with pytest.raises(ValueError, match="HDR"):
        video.inspect_video_studio_upload(hdr)
    assert set(video.INPUT_OPTIONS["protocol_whitelist"].split(",")) == {"file", "pipe"}
    assert not {"concat", "hls"} & set(video.INPUT_OPTIONS["format_whitelist"].split(","))


def test_api_upload_process_restore_download_and_delete(client, source, monkeypatch):
    monkeypatch.setattr(video, "OUTPUTS", api.OUTPUTS)
    uploaded = client.post("/api/uploads", files={"file": ("original.mkv", source["path"].read_bytes())}, data={"kind": "video-studio"})
    assert uploaded.status_code == 200, uploaded.text
    item = uploaded.json(); uid = item["id"]
    preview = client.get(item["preview_url"], headers={"Range": "bytes=0-99"})
    assert preview.status_code == 206 and len(preview.content) == 100
    invalid = client.post("/api/jobs", data={"payload": json.dumps({"kind": "video-studio", "upload_id": uid, **payload(end=9)})})
    assert invalid.status_code == 400 and not api.uploads[uid].get("in_use")
    created = client.post("/api/jobs", data={"payload": json.dumps({"kind": "video-studio", "upload_id": uid, **payload()})})
    assert created.status_code == 200, created.text
    job_id = created.json()["id"]
    for _ in range(200):
        snapshot = client.get("/api/jobs/" + job_id).json()
        if snapshot["state"] not in {"queued", "running"} and uid not in api.uploads:
            break
        time.sleep(.05)
    assert snapshot["state"] == "completed", snapshot
    api.restore_jobs()
    assert client.get("/api/jobs/" + job_id).json()["result"]["operation"] == "trim"
    downloaded = client.get(f"/api/jobs/{job_id}/files/result?download=true")
    assert downloaded.status_code == 200 and "attachment" in downloaded.headers["content-disposition"]
    assert downloaded.headers["content-type"] == "video/mp4"
    assert not list(api.UPLOAD_DIR.iterdir())
    assert client.delete("/api/jobs/" + job_id).status_code == 200
    assert client.get(f"/api/jobs/{job_id}/files/result").status_code == 404
    assert source["path"].is_file()


def test_queued_job_reservation_and_cancellation(client, source, monkeypatch):
    monkeypatch.setattr(video, "OUTPUTS", api.OUTPUTS)
    uploaded = client.post("/api/uploads", files={"file": ("queue.mkv", source["path"].read_bytes())}, data={"kind": "video-studio"}).json()
    form = {"payload": json.dumps({"kind": "video-studio", "upload_id": uploaded["id"], **payload()})}
    assert api.work_lock.acquire(timeout=2)
    try:
        created = client.post("/api/jobs", data=form)
        job_id = created.json()["id"]
        assert client.post("/api/jobs", data=form).status_code == 409
        assert client.delete("/api/uploads/" + uploaded["id"]).status_code == 409
        assert client.delete("/api/jobs/" + job_id).status_code == 409
        assert client.post("/api/jobs/" + job_id + "/cancel").status_code == 200
        for _ in range(100):
            snapshot = client.get("/api/jobs/" + job_id).json()
            if snapshot["state"] == "cancelled" and uploaded["id"] not in api.uploads:
                break
            time.sleep(.01)
        assert snapshot["state"] == "cancelled"
        assert not api.uploads and not list(api.UPLOAD_DIR.iterdir())
    finally:
        api.work_lock.release()


@pytest.mark.parametrize("content", [b"", b"synthetic invalid video"])
def test_invalid_upload_and_cleanup(client, content):
    response = client.post("/api/uploads", files={"file": ("broken.mp4", content)}, data={"kind": "video-studio"})
    assert response.status_code == 400
    assert not api.uploads and not list(api.UPLOAD_DIR.iterdir())


def test_upload_limit_missing_source(client, monkeypatch):
    monkeypatch.setattr(api, "MAX_VIDEO_STUDIO_BYTES", 8)
    response = client.post("/api/uploads", files={"file": ("large.mp4", b"synthetic invalid video")}, data={"kind": "video-studio"})
    assert response.status_code == 413 and not list(api.UPLOAD_DIR.iterdir())
    response = client.post("/api/jobs", data={"payload": json.dumps({"kind": "video-studio", **payload()})})
    assert response.status_code == 404


def test_audio_only_excess_duration_and_frame_rate_rejected(source, tmp_path, monkeypatch):
    audio_only = tmp_path / "audio-only.mp4"
    ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "aac", audio_only])
    with pytest.raises(ValueError, match="trek video"):
        video.inspect_video_studio_upload(audio_only)
    fast = tmp_path / "fast.mkv"
    ffmpeg(["-f", "lavfi", "-i", "color=teal:s=16x16:r=120:d=1", "-c:v", "ffv1", fast])
    with pytest.raises(ValueError, match="Frame rate"):
        video.inspect_video_studio_upload(fast)
    monkeypatch.setattr(video, "MAX_DURATION", .5)
    with pytest.raises(ValueError, match="Durasi video"):
        video.inspect_video_studio_upload(source["path"])
