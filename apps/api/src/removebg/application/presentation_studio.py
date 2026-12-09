"""Finalize browser recordings, including separate webcam, into seekable MP4."""
import math
import shutil
import uuid
from pathlib import Path

import av

from removebg.application.video_studio import inspect_video_studio_upload
from removebg.config import OUTPUTS, prepare_dirs
from removebg.domain import Cancelled
from removebg.infrastructure.local_media_process import MAX_MEDIA_OUTPUT_BYTES, run_ffmpeg

MAX_RECORDING_BYTES = 500 * 1024**2
POSITIONS = {"bottom-right", "bottom-left", "top-right", "top-left"}


def inspect_recording_upload(path):
    path = Path(path)
    if not 0 < path.stat().st_size <= MAX_RECORDING_BYTES:
        raise ValueError("Rekaman harus berisi data dan maksimal 500 MB.")
    try:
        with av.open(str(path), options={"protocol_whitelist":"file,pipe", "format_whitelist":"matroska,webm"}) as container:
            stream = next(iter(container.streams.video), None)
            if stream is None or stream.codec_context.name not in {"vp8", "vp9"}:
                raise ValueError("Pilih rekaman WebM VP8/VP9 dari Studio Presentasi.")
            w,h = stream.codec_context.width,stream.codec_context.height
            if not 2 <= w <= 1920 or not 2 <= h <= 1920 or w*h > 2_073_600:
                raise ValueError("Rekaman maksimal 1080p (2,1 MP), 1.920 piksel per sisi.")
            duration = float(container.duration or 0)/av.time_base
            if not math.isfinite(duration) or duration > 1800.25:
                raise ValueError("Rekaman maksimal 30 menit.")
            if next(container.decode(stream),None) is None:
                raise ValueError("Rekaman belum berisi gambar yang dapat dibaca.")
            return {"width":w,"height":h,"size":path.stat().st_size,"duration":duration or None}
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("Rekaman tidak dapat dibaca. Coba cadangan lokal atau unduh file mentah.") from error


def validate_presentation_job(payload, items):
    if not 1 <= len(items) <= 2 or sum(item["details"]["size"] for item in items) > MAX_RECORDING_BYTES:
        raise ValueError("Pilih rekaman utama dan opsional webcam; maksimal 500 MB total.")
    duration = payload.get("duration")
    if type(duration) not in (int,float) or not math.isfinite(duration) or not .1 <= duration <= 1800:
        raise ValueError("Durasi rekaman harus 0,1 detik–30 menit.")
    position,size = payload.get("position","bottom-right"),payload.get("camera_size",25)
    if not isinstance(position,str) or position not in POSITIONS or type(size) is not int or size not in (20,25,30):
        raise ValueError("Pilih posisi webcam dan ukuran 20/25/30%.")
    delay = payload.get("camera_delay",0)
    if type(delay) not in (int,float) or not math.isfinite(delay) or not 0 <= delay <= 1:
        raise ValueError("Selisih awal webcam tidak valid.")
    mirror,camera_only = payload.get("camera_mirror",False),payload.get("camera_only",False)
    if type(mirror) is not bool or type(camera_only) is not bool or (camera_only and len(items)!=1):
        raise ValueError("Pengaturan arah webcam tidak valid. Webcam saja harus memakai satu sumber.")
    return duration,position,size,delay,mirror,camera_only


def run_presentation_studio(items,payload,cancel,progress):
    duration,position,size,delay,mirror,camera_only = validate_presentation_job(payload,items)
    if cancel.is_set():raise Cancelled("Pembuatan MP4 dibatalkan.")
    prepare_dirs()
    if shutil.disk_usage(OUTPUTS).free < MAX_MEDIA_OUTPUT_BYTES+256*1024**2:
        raise ValueError("Sediakan minimal 1,25 GB ruang disk kosong untuk MP4 dan cadangan.")
    folder=OUTPUTS/("presentation-"+uuid.uuid4().hex);folder.mkdir()
    try:
        target=folder/"rekaman-presentasi.mp4"
        arguments=[]
        for item in items:
            arguments.extend(["-protocol_whitelist","file,pipe","-format_whitelist","matroska,webm","-i",str(item["path"])])
        primary_flip=",hflip" if mirror and camera_only else ""
        camera_flip=",hflip" if mirror else ""
        primary=f"[0:v:0]setpts=PTS-STARTPTS{primary_flip},scale=1280:720:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=1280:720:(ow-iw)/2:(oh-ih)/2:black,setsar=1"
        if len(items)==2:
            w=1280*size//100//2*2;h=round(w*9/16)//2*2
            x="W-w-16" if position.endswith("right") else "16"
            y="H-h-16" if position.startswith("bottom") else "16"
            filters=primary+"[base];"+f"[1:v:0]setpts=PTS-STARTPTS+{delay}/TB{camera_flip},scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1[cam];[base][cam]overlay={x}:{y}:eof_action=pass:repeatlast=0[out]"
        else:filters=primary+"[out]"
        arguments.extend(["-filter_complex",filters,"-map","[out]","-map","0:a:0?","-sn","-dn","-map_metadata","-1","-map_chapters","-1",
                          "-t","1800","-c:v","libx264","-preset","veryfast","-crf","23","-pix_fmt","yuv420p","-r","30","-threads","2",
                          "-c:a","aac","-b:a","160k","-ac","2","-ar","48000","-af","asetpts=PTS-STARTPTS","-movflags","+faststart"])
        run_ffmpeg(arguments,target,duration,cancel,progress,"presentasi")
        details=inspect_video_studio_upload(target,output=True)
        if cancel.is_set():raise Cancelled("Pembuatan MP4 dibatalkan.")
        return {"path":target,**details,"output_bytes":target.stat().st_size,"source_name":"rekaman-presentasi.webm",
                "camera":len(items)==2,"position":position,"camera_size":size,"camera_mirror":mirror,"camera_only":camera_only,
                "note":"MP4 720p/30 fps dengan audio yang tersedia. Cadangan mentah tetap di browser sampai dihapus secara eksplisit."}
    except BaseException:
        shutil.rmtree(folder,ignore_errors=True)
        raise
