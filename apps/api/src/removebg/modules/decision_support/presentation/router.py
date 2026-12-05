import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from removebg.modules.decision_support.application.csv_import import MAX_CSV_BYTES, parse_csv
from removebg.modules.decision_support.application.review_analysis import analyze_reviews
from removebg.modules.decision_support.infrastructure.repository import (
    process_import,
    list_categories,
    list_products,
    product_detail,
)
from removebg.modules.decision_support.integrations.ml.indobert_predictor import predictor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/decision-support", tags=["decision-support"])


@router.get("/categories")
def categories():
    return {"categories": list_categories()}


@router.get("/products")
def products(category: str = Query(min_length=1, max_length=50), search: str = Query(default="", max_length=160),
             limit: int = Query(default=50, ge=1, le=300), offset: int = Query(default=0, ge=0)):
    return list_products(category, search, limit, offset)


@router.get("/products/{product_id}")
def product(product_id: int):
    result = product_detail(product_id)
    if result is None:
        raise HTTPException(404, "Data pembanding tidak ditemukan.")
    return result


async def read_csv_upload(file, identity):
    name = Path(file.filename or "dataset.csv").name
    if Path(name).suffix.lower() != ".csv":
        await file.close()
        raise HTTPException(400, "Unggah file CSV.")
    content = await file.read(MAX_CSV_BYTES + 1)
    await file.close()
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(413, "Ukuran CSV maksimal 20 MB.")
    try:
        return name, parse_csv(content, identity)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


async def import_file(file, category, brand, model, *, preview):
    from starlette.concurrency import run_in_threadpool
    name, rows = await read_csv_upload(file, {"category": category, "brand": brand, "model": model})
    try:
        return await run_in_threadpool(process_import, rows, name, uuid.uuid4().hex,
                                       datetime.now(timezone.utc).isoformat(timespec="seconds"), preview=preview)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/imports/preview")
async def preview_import(file: UploadFile = File(...), category: str = Form(""),
                         brand: str = Form(""), model: str = Form("")):
    return await import_file(file, category, brand, model, preview=True)


@router.post("/imports")
async def commit_import(file: UploadFile = File(...), category: str = Form(""),
                        brand: str = Form(""), model: str = Form("")):
    return await import_file(file, category, brand, model, preview=False)


@router.get("/model")
def model_status():
    result = predictor.health()
    if not result["ready"]:
        result["message"] = "Model ABSA belum dilatih. Siapkan data anotasi dan jalankan ml/src/decision_support_ml/training/train_absa.py."
    return result


@router.post("/analyze")
def analyze(limit: int = Query(default=100, ge=1, le=500)):
    try:
        return analyze_reviews(limit)
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error
    except Exception as error:
        raise HTTPException(500, "Analisis ulasan gagal.") from error
