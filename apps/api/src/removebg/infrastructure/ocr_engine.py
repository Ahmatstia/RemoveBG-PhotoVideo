"""Pinned EasyOCR models; only model assets leave/reach the network, never documents."""
import hashlib
import math
import os
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import requests
import torch

from removebg.config import MODELS
from removebg.domain import Cancelled

ENGINE_VERSION = "easyocr-1.7.2-craft-gen2-v1"


def model_specs(language):
    from easyocr.config import detection_models, recognition_models
    return [detection_models["craft"], recognition_models["gen2"]["latin_g2" if language == "id" else "english_g2"]]


def digest(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "md5").hexdigest()


def check_cancel(cancel):
    if cancel.is_set():
        raise Cancelled("OCR dibatalkan.")


def ensure_models(language, cancel, progress):
    cache = MODELS / "easyocr"
    cache.mkdir(parents=True, exist_ok=True)
    for index, spec in enumerate(model_specs(language)):
        check_cancel(cancel)
        target = cache / spec["filename"]
        if target.is_file() and digest(target) == spec["md5sum"]:
            continue
        progress(.12 + .06 * index, "Mengunduh model OCR resmi; file dokumen tetap lokal…")
        try:
            with tempfile.TemporaryDirectory(prefix=".download-", dir=cache) as temporary:
                archive = Path(temporary) / "model.zip"
                total = 0
                with requests.get(spec["url"], stream=True, timeout=(10, 30)) as response:
                    response.raise_for_status()
                    with archive.open("wb") as output:
                        for chunk in response.iter_content(64 * 1024):
                            check_cancel(cancel)
                            total += len(chunk)
                            if total > 150 * 1024**2:
                                raise ValueError("Ukuran unduhan model OCR tidak sesuai.")
                            output.write(chunk)
                with zipfile.ZipFile(archive) as zipped:
                    members = [info for info in zipped.infolist() if Path(info.filename).name == spec["filename"] and not info.is_dir()]
                    if len(members) != 1 or members[0].file_size > 250 * 1024**2:
                        raise ValueError("Arsip model OCR tidak valid.")
                    pending = Path(temporary) / "weights.pth"
                    with zipped.open(members[0]) as source, pending.open("wb") as output:
                        while chunk := source.read(1024 * 1024):
                            check_cancel(cancel)
                            output.write(chunk)
                if digest(pending) != spec["md5sum"]:
                    raise ValueError("Integritas model OCR tidak cocok; coba unduh ulang.")
                check_cancel(cancel)
                os.replace(pending, target)
        except Cancelled:
            raise
        except Exception as error:
            raise ValueError("Model OCR belum siap. Periksa internet/ruang disk, lalu ulangi. Dokumen tidak dikirim ke layanan OCR.") from error


@lru_cache(maxsize=1)
def get_reader(language):
    import easyocr
    # The upstream loader uses pickle; validate tensor-only assets before it runs.
    for spec in model_specs(language):
        path = MODELS / "easyocr" / spec["filename"]
        if not path.is_file() or digest(path) != spec["md5sum"]:
            raise ValueError("Model OCR hilang atau rusak. Jalankan OCR kembali untuk memperbaiki cache.")
        torch.load(path, map_location="cpu", weights_only=True)
    return easyocr.Reader(["id", "en"] if language == "id" else ["en"], gpu=False,
                          model_storage_directory=str(MODELS / "easyocr"),
                          user_network_directory=str(MODELS / "easyocr" / "user_network"),
                          download_enabled=False, verbose=False)


def recognize(image, language, cancel):
    check_cancel(cancel)
    reader = get_reader(language)
    hooks = []

    def interrupt(_module, _inputs):
        check_cancel(cancel)

    try:
        for model in [reader.detector, reader.recognizer]:
            hooks.append(model.register_forward_pre_hook(interrupt))
        pixels = np.asarray(image.convert("RGB"))[:, :, ::-1].copy()
        with torch.inference_mode():
            rows = reader.readtext(pixels, detail=1, paragraph=False, batch_size=1, workers=0, canvas_size=2560)
        check_cancel(cancel)
    finally:
        for hook in hooks:
            hook.remove()
    blocks = []
    for box, text, confidence in rows:
        score = float(confidence)
        if not math.isfinite(score) or not 0 <= score <= 1 or not isinstance(text, str):
            raise ValueError("Model OCR menghasilkan data tidak valid.")
        if not text.strip():
            continue
        if len(box) != 4 or any(len(point) != 2 or not all(math.isfinite(float(value)) for value in point) for point in box):
            raise ValueError("Koordinat hasil OCR tidak valid.")
        blocks.append({"text": text, "confidence": round(score, 5),
                       "box": [[round(float(point[0]), 2), round(float(point[1]), 2)] for point in box]})
    return blocks
