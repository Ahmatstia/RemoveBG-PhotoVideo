import csv
import io
import math
import threading
from datetime import datetime, timezone

from removebg.domain import spreadsheet_row
from removebg.modules.decision_support.infrastructure.database import database
from removebg.modules.decision_support.integrations.ml.sentiment_predictor import (
    MODEL_ID, MODEL_VERSION, SENTIMENTS, sentiment_predictor,
)

analysis_lock = threading.Lock()
SCOPE = """WITH candidates AS (
    SELECT r.*, p.variant, ROW_NUMBER() OVER (
        PARTITION BY r.source_name,r.source_url,
            CASE WHEN r.fingerprint LIKE 'shopee:%' THEN r.fingerprint ELSE CAST(r.id AS TEXT) END
        ORDER BY r.id) position
    FROM reviews r JOIN products p ON p.id=r.product_id
    WHERE p.category_key=? AND p.brand=? COLLATE NOCASE AND p.model=? COLLATE NOCASE
), scoped AS (SELECT * FROM candidates WHERE position=1) """


def product_scope(db, product_id):
    row = db.execute("SELECT id,category_key,brand,model FROM products WHERE id=?", (product_id,)).fetchone()
    if row is None:
        raise LookupError("Produk tidak ditemukan.")
    product = dict(row)
    return product, (product["category_key"], product["brand"], product["model"])


def sentiment_report(product_id):
    with database() as db:
        db.execute("BEGIN")
        product, args = product_scope(db, product_id)
        stats = db.execute(SCOPE + """SELECT COUNT(*) total,
            COALESCE(SUM(trim(r.text)<>''),0) with_text,
            COALESCE(SUM(trim(r.text)<>'' AND p.review_id IS NOT NULL),0) analyzed,
            AVG(r.rating) average_rating
            FROM scoped r LEFT JOIN review_sentiment_predictions p
            ON p.review_id=r.id AND p.model_version=?""", (*args, MODEL_VERSION)).fetchone()
        counts = dict.fromkeys(SENTIMENTS, 0)
        for row in db.execute(SCOPE + """SELECT p.sentiment,COUNT(*) amount
            FROM scoped r JOIN review_sentiment_predictions p ON p.review_id=r.id
            WHERE p.model_version=? AND trim(r.text)<>'' GROUP BY p.sentiment""", (*args, MODEL_VERSION)):
            counts[row["sentiment"]] = row["amount"]
        examples = {}
        for sentiment in SENTIMENTS:
            examples[sentiment] = [dict(row) for row in db.execute(SCOPE + """SELECT r.id,r.text,
                r.rating,r.source_url,r.review_date,r.variant,p.confidence
                FROM scoped r JOIN review_sentiment_predictions p ON p.review_id=r.id
                WHERE p.model_version=? AND p.sentiment=? AND trim(r.text)<>''
                ORDER BY p.confidence DESC,r.id DESC LIMIT 3""", (*args, MODEL_VERSION, sentiment))]
    pending = stats["with_text"] - stats["analyzed"]
    if not stats["with_text"]:
        headline = "Data produk ini berisi penilaian tanpa komentar tertulis."
    elif not stats["analyzed"]:
        headline = "Komentar siap dianalisis."
    else:
        headline = (f"Dari {stats['analyzed']} komentar yang dianalisis, "
                    f"{counts['positive']} positif, {counts['negative']} negatif, "
                    f"dan {counts['neutral']} netral.")
    return {"product": product, "total": stats["total"], "with_text": stats["with_text"],
            "rating_only": stats["total"] - stats["with_text"], "analyzed": stats["analyzed"],
            "pending": pending, "average_rating": stats["average_rating"], "counts": counts,
            "examples": examples, "headline": headline, "model_id": MODEL_ID, "model_version": MODEL_VERSION}


def analyze_product_sentiment(product_id, limit=128):
    with analysis_lock:
        with database() as db:
            _, args = product_scope(db, product_id)
            rows = db.execute(SCOPE + """SELECT r.id,r.text FROM scoped r
                WHERE trim(r.text)<>'' AND NOT EXISTS (SELECT 1 FROM review_sentiment_predictions p
                WHERE p.review_id=r.id AND p.model_version=?) ORDER BY r.id LIMIT ?""",
                              (*args, MODEL_VERSION, limit)).fetchall()
        if rows:
            predictions = sentiment_predictor.predict([row["text"] for row in rows])
            if len(predictions) != len(rows):
                raise ValueError("Jumlah hasil model tidak sesuai dengan jumlah komentar.")
            values = []
            for row, prediction in zip(rows, predictions):
                label, score = prediction["sentiment"], prediction["confidence"]
                if label not in SENTIMENTS or not math.isfinite(score) or not 0 <= score <= 1:
                    raise ValueError("Hasil model sentimen tidak valid.")
                values.append((row["id"], MODEL_VERSION, label, score,
                               datetime.now(timezone.utc).isoformat(timespec="seconds")))
            with database() as db:
                db.executemany("""INSERT INTO review_sentiment_predictions
                    (review_id,model_version,sentiment,confidence,analyzed_at) VALUES (?,?,?,?,?)
                    ON CONFLICT(review_id,model_version) DO UPDATE SET sentiment=excluded.sentiment,
                    confidence=excluded.confidence,analyzed_at=excluded.analyzed_at""", values)
                db.commit()
    return sentiment_report(product_id)


def export_product_sentiment(product_id):
    output = io.StringIO(newline="")
    fields = ["review_id", "review_text", "rating", "sentiment", "confidence", "source_url", "model_version"]
    writer = csv.DictWriter(output, fields)
    writer.writeheader()
    with database() as db:
        db.execute("BEGIN")
        _, args = product_scope(db, product_id)
        for row in db.execute(SCOPE + """SELECT r.id review_id,r.text review_text,r.rating,
            p.sentiment,p.confidence,r.source_url,p.model_version
            FROM scoped r JOIN review_sentiment_predictions p ON p.review_id=r.id
            WHERE p.model_version=? AND trim(r.text)<>'' ORDER BY r.id""", (*args, MODEL_VERSION)):
            writer.writerow(spreadsheet_row(dict(row)))
    return output.getvalue()
