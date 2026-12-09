import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from removebg.modules.decision_support.application.annotations import annotation_queue, confirm_annotation, export_annotations, update_aspects
from removebg.modules.decision_support.application.product_sentiment import analyze_product_sentiment, export_product_sentiment, sentiment_report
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


@router.get("/products/{product_id}/sentiment")
def product_sentiment(product_id: int):
    try:
        return sentiment_report(product_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/products/{product_id}/sentiment")
def run_product_sentiment(product_id: int):
    try:
        return analyze_product_sentiment(product_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except Exception as error:
        logger.exception("Product sentiment analysis failed")
        raise HTTPException(503, "Analisis terhenti. Periksa koneksi saat mengunduh model atau coba lanjutkan. Hasil batch sebelumnya tetap tersimpan.") from error


@router.get("/products/{product_id}/sentiment/export")
def product_sentiment_export(product_id: int):
    try:
        data = export_product_sentiment(product_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    return Response("\ufeff" + data, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="hasil-sentimen.csv"'})


@router.get("/annotations")
def annotations(category: str = Query(min_length=1, max_length=50),
                limit: int = Query(default=10, ge=1, le=30), offset: int = Query(default=0, ge=0),
                include_reviewed: bool = False):
    try:
        return annotation_queue(category, limit, offset, include_reviewed)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.put("/categories/{category}/aspects")
def save_aspects(category: str, payload: dict):
    try:
        return {"aspects": update_aspects(category, payload.get("aspects"))}
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.put("/reviews/{review_id}/annotations")
def save_annotation(review_id: int, payload: dict):
    if payload.get("confirmed") is not True:
        raise HTTPException(400, "Konfirmasikan bahwa seluruh aspek sudah diperiksa.")
    try:
        return confirm_annotation(review_id, payload.get("annotations"))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/annotations/export")
def annotation_export():
    return Response("\ufeff" + export_annotations(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="ulasan-berlabel.csv"'})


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
def model_status(category: str | None = Query(default=None, min_length=1, max_length=50)):
    result = predictor.health(category)
    if not result["ready"]:
        result["message"] = "Model ABSA belum dilatih. Siapkan data anotasi dan jalankan ml/src/decision_support_ml/training/train_absa.py."
    return result


@router.post("/analyze")
def analyze(limit: int = Query(default=100, ge=1, le=500),
            category: str = Query(default="tws", min_length=1, max_length=50)):
    try:
        return analyze_reviews(limit, category)
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error
    except Exception as error:
        raise HTTPException(500, "Analisis ulasan gagal.") from error
