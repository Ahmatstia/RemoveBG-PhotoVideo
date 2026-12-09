import json
import subprocess
import threading
import time
import wave
from pathlib import Path
from types import SimpleNamespace

import av
import imageio_ffmpeg
import numpy as np
import pytest

from removebg import api
from removebg.application import audio_studio as audio
from removebg.domain import Cancelled
from test_audit_regressions import client  # noqa: F401


@pytest.fixture
def source(tmp_path, monkeypatch):
    path = tmp_path / "dua-nada.wav"
    rate = 48000
    samples = np.concatenate([np.sin(2 * np.pi * frequency * np.arange(rate) / rate) for frequency in (440, 880)])
    samples = (samples * 12000).astype("<i2")
    with wave.open(str(path), "wb") as target:
        target.setnchannels(1); target.setsampwidth(2); target.setframerate(rate); target.writeframes(samples.tobytes())
    output = tmp_path / "results"; output.mkdir()
    monkeypatch.setattr(audio, "OUTPUTS", output)
    monkeypatch.setattr(audio, "prepare_dirs", lambda: None)
    return {"path": path, "filename": path.name, "details": audio.inspect_audio_upload(path)}


def payload(**changes):
    return {"operation": "convert", "format": "mp3", **changes}


@pytest.mark.parametrize("output_format,codec", [("mp3", "mp3float"), ("m4a", "aac"), ("wav", "pcm_s16le"), ("flac", "flac")])
def test_real_conversion_and_fractional_trim(source, output_format, codec):
    original = source["path"].read_bytes()
    result = audio.run_audio_studio(source, payload(operation="trim", format=output_format, start=1.175, end=1.825), threading.Event(), lambda *_: None)
    assert result["path"].suffix == "." + output_format
    assert result["output_bytes"] > 0 and result["sample_rate"] == 48000
    assert result["duration"] == pytest.approx(.65, abs=.08)
    with av.open(str(result["path"])) as container:
        assert container.streams.audio[0].codec_context.name == codec
        assert not container.streams.video
    if output_format == "wav":
        with wave.open(str(result["path"]), "rb") as cut:
            assert cut.getnframes() == 31200
            samples = np.frombuffer(cut.readframes(cut.getnframes()), dtype="<i2")
            frequency = np.fft.rfftfreq(samples.size, 1 / 48000)[np.argmax(np.abs(np.fft.rfft(samples)))]
            assert frequency == pytest.approx(880, abs=2)
    assert source["path"].read_bytes() == original
    assert sorted(file.suffix for file in result["path"].parent.iterdir()) == ["." + output_format]


def test_video_extraction_and_silent_video_rejection(source, tmp_path):
    for silent in (False, True):
        video = tmp_path / ("silent.mp4" if silent else "video.mp4")
        command = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=teal:s=64x64:r=10:d=2"]
        if not silent:
            command += ["-i", str(source["path"]), "-c:a", "aac"]
        subprocess.run(command + ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-t", "2", str(video)], check=True, capture_output=True)
        if silent:
            with pytest.raises(ValueError, match="tidak memiliki trek audio"):
                audio.inspect_audio_upload(video)
        else:
            item = {"path": video, "filename": "video.mp4", "details": audio.inspect_audio_upload(video)}
            assert item["details"]["has_video"]
            result = audio.run_audio_studio(item, payload(operation="extract"), threading.Event(), lambda *_: None)
            assert result["duration"] == pytest.approx(2, abs=.1)


@pytest.mark.parametrize("changes", [
    {"format": "exe"}, {"format": []}, {"operation": {}}, {"operation": "join"}, {"operation": "extract"},
    {"start": -.1}, {"end": 3}, {"start": 1, "end": 1}, {"start": 1, "end": 1.01},
    {"start": True}, {"end": "1"}, {"start": float("nan")}, {"end": float("inf")},
    {"bitrate": True}, {"bitrate": 192.0}, {"bitrate": []}, {"bitrate": 0}, {"format": "m4a", "bitrate": 320},
])
def test_invalid_job_options(source, changes):
    with pytest.raises(ValueError):
        audio.validate_audio_job(payload(operation="trim", **changes) if "operation" not in changes else payload(**changes), source)


def test_nontrim_range_and_large_wav_rejected(source):
    with pytest.raises(ValueError, match="hanya tersedia"):
        audio.validate_audio_job(payload(start=.2), source)
    source["details"].update(duration=7200, channels=2)
    with pytest.raises(ValueError, match="1 GB"):
        audio.validate_audio_job(payload(format="wav"), source)


def test_cancel_before_and_during_encode_cleans_only_own_files(source):
    original = source["path"].read_bytes()
    for already_cancelled in (True, False):
        cancel = threading.Event()
        if already_cancelled:
            cancel.set()
        with pytest.raises(Cancelled):
            audio.run_audio_studio(source, payload(), cancel, lambda *_: cancel.set())
        assert not list(audio.OUTPUTS.iterdir())
    assert source["path"].read_bytes() == original


def test_disk_failure_and_corrupt_source_leave_no_results(source, monkeypatch):
    real_usage = audio.shutil.disk_usage
    monkeypatch.setattr(audio.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    with pytest.raises(ValueError, match="Ruang disk"):
        audio.run_audio_studio(source, payload(), threading.Event(), lambda *_: None)
    monkeypatch.setattr(audio.shutil, "disk_usage", real_usage)
    source["path"].write_bytes(b"synthetic invalid audio")
    with pytest.raises(ValueError, match="Konversi gagal"):
        audio.run_audio_studio(source, payload(), threading.Event(), lambda *_: None)
    assert not list(audio.OUTPUTS.iterdir())


def test_truncated_output_rejected(source, monkeypatch):
    real_convert = audio._convert
    monkeypatch.setattr(audio, "_convert", lambda src, dst, start, duration, *args: real_convert(src, dst, start, .5, *args))
    with pytest.raises(ValueError, match="Durasi hasil"):
        audio.run_audio_studio(source, payload(), threading.Event(), lambda *_: None)
    assert not list(audio.OUTPUTS.iterdir())


def test_local_audio_api_lifecycle(client, source, monkeypatch):
    monkeypatch.setattr(audio, "OUTPUTS", api.OUTPUTS)
    response = client.post("/api/uploads", files={"file": ("original.wav", source["path"].read_bytes(), "audio/wav")}, data={"kind": "audio"})
    assert response.status_code == 200, response.text
    uploaded = response.json(); uid = uploaded["id"]
    preview = client.get(uploaded["preview_url"], headers={"Range": "bytes=0-99"})
    assert preview.status_code == 206 and preview.content[:4] == b"RIFF" and len(preview.content) == 100
    invalid = client.post("/api/jobs", data={"payload": json.dumps({"kind": "audio", "upload_id": uid, **payload(operation="trim", start=1, end=.5)})})
    assert invalid.status_code == 400 and not api.uploads[uid].get("in_use")
    created = client.post("/api/jobs", data={"payload": json.dumps({"kind": "audio", "upload_id": uid, **payload(operation="trim", format="wav", start=.2, end=.7)})})
    assert created.status_code == 200, created.text
    job_id = created.json()["id"]
    for _ in range(150):
        job = client.get("/api/jobs/" + job_id).json()
        if job["state"] not in {"queued", "running"}:
            break
        time.sleep(.05)
    assert job["state"] == "completed", job
    assert job["result"]["duration"] == pytest.approx(.5, abs=.001)
    api.restore_jobs()
    assert client.get("/api/jobs/" + job_id).json()["result"]["files"]["result"]["filename"] == job["result"]["files"]["result"]["filename"]
    downloaded = client.get(f"/api/jobs/{job_id}/files/result?download=true")
    assert downloaded.status_code == 200 and downloaded.content[:4] == b"RIFF"
    assert "attachment" in downloaded.headers["content-disposition"]
    for _ in range(50):
        if uid not in api.uploads:
            break
        time.sleep(.01)
    assert client.get(uploaded["preview_url"]).status_code == 404
    assert not list(api.UPLOAD_DIR.iterdir())
    assert client.delete("/api/jobs/" + job_id).status_code == 200
    assert client.get(f"/api/jobs/{job_id}/files/result").status_code == 404
    assert source["path"].is_file()


@pytest.mark.parametrize("data", [b"", b"synthetic invalid media"])
def test_invalid_upload_cleanup(client, data):
    response = client.post("/api/uploads", files={"file": ("invalid.wav", data)}, data={"kind": "audio"})
    assert response.status_code == 400
    assert not api.uploads and not list(api.UPLOAD_DIR.iterdir())


def test_audio_upload_limit_and_required_source(client, monkeypatch):
    monkeypatch.setattr(api, "MAX_AUDIO_BYTES", 8)
    result = client.post("/api/uploads", files={"file": ("large.wav", b"synthetic audio")}, data={"kind": "audio"})
    assert result.status_code == 413 and not list(api.UPLOAD_DIR.iterdir())
    result = client.post("/api/jobs", data={"payload": json.dumps({"kind": "audio", **payload()})})
    assert result.status_code == 404


def test_queued_job_reservation_cancellation_and_cleanup(client, source, monkeypatch):
    monkeypatch.setattr(audio, "OUTPUTS", api.OUTPUTS)
    uploaded = client.post("/api/uploads", files={"file": ("queue.wav", source["path"].read_bytes())}, data={"kind": "audio"}).json()
    form = {"payload": json.dumps({"kind": "audio", "upload_id": uploaded["id"], **payload()})}
    assert api.work_lock.acquire(timeout=2)
    try:
        created = client.post("/api/jobs", data=form)
        assert created.status_code == 200
        job_id = created.json()["id"]
        assert client.post("/api/jobs", data=form).status_code == 409
        assert client.delete("/api/uploads/" + uploaded["id"]).status_code == 409
        assert client.delete("/api/jobs/" + job_id).status_code == 409
        assert client.post("/api/jobs/" + job_id + "/cancel").status_code == 200
        for _ in range(150):
            snapshot = client.get("/api/jobs/" + job_id).json()
            if snapshot["state"] == "cancelled" and uploaded["id"] not in api.uploads:
                break
            time.sleep(.01)
        assert snapshot["state"] == "cancelled"
        assert not api.uploads and not list(api.UPLOAD_DIR.iterdir())
        assert not snapshot["result"]
    finally:
        api.work_lock.release()


def test_media_probe_uses_only_local_self_contained_formats(source, monkeypatch):
    calls = []
    real_open = audio.av.open
    def record(*args, **kwargs):
        calls.append(kwargs["options"])
        return real_open(*args, **kwargs)
    monkeypatch.setattr(audio.av, "open", record)
    audio.inspect_audio_upload(source["path"])
    assert calls == [audio.INPUT_OPTIONS]
    assert set(calls[0]["protocol_whitelist"].split(",")) == {"file", "pipe"}
    assert not {"hls", "concat"} & set(calls[0]["format_whitelist"].split(","))


def test_resampling_multichannel(source, tmp_path):
    path = tmp_path / "surround.wav"
    with wave.open(str(path), "wb") as target:
        target.setnchannels(6); target.setsampwidth(2); target.setframerate(16000)
        target.writeframes(np.tile(np.arange(16000, dtype="<i2")[:, None], (1, 6)).tobytes())
    item = {"path": path, "filename": "surround.wav", "details": audio.inspect_audio_upload(path)}
    result = audio.run_audio_studio(item, payload(format="flac"), threading.Event(), lambda *_: None)
    with av.open(str(result["path"])) as media:
        stream = media.streams.audio[0]
        assert stream.codec_context.channels == 2 and stream.codec_context.sample_rate == 48000
    assert result["channels"] == 2


@pytest.mark.parametrize("extension,codec", [("aac", "aac"), ("mp3", "libmp3lame"), ("ogg", "libvorbis"), ("opus", "libopus"), ("wma", "wmav2")])
def test_additional_source_formats_and_raw_vbr_timing(source, tmp_path, extension, codec):
    path = tmp_path / ("source." + extension)
    options = ["-q:a", "5", "-write_xing", "0"] if extension == "mp3" else []
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=880:sample_rate=48000:duration=30", "-af", "volume='if(lt(t,15),0,1)':eval=frame",
                    "-c:a", codec, *options, str(path)], check=True, capture_output=True)
    item = {"path": path, "filename": path.name, "details": audio.inspect_audio_upload(path)}
    assert item["details"]["duration"] == pytest.approx(30, abs=.1)
    whole = audio.run_audio_studio(item, payload(format="wav"), threading.Event(), lambda *_: None)
    assert whole["duration"] == pytest.approx(30, abs=.1)
    result = audio.run_audio_studio(item, payload(operation="trim", format="wav", start=20.175, end=20.825), threading.Event(), lambda *_: None)
    with wave.open(str(result["path"]), "rb") as cut:
        samples = np.frombuffer(cut.readframes(cut.getnframes()), dtype="<i2")
        frequency = np.fft.rfftfreq(samples.size, 1 / 48000)[np.argmax(np.abs(np.fft.rfft(samples)))]
        assert frequency == pytest.approx(880, abs=2)
        assert np.sqrt(np.mean(samples.astype(float) ** 2)) > 100
