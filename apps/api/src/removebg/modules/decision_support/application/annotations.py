import csv
import hashlib
import io
import json
import re
from datetime import datetime, timezone

from removebg.domain import spreadsheet_row
from removebg.modules.decision_support.domain.taxonomy import LABELS, default_aspects
from removebg.modules.decision_support.infrastructure.database import database


def category_aspects(db, category):
    row = db.execute("SELECT aspects_json FROM categories WHERE key=?", (category,)).fetchone()
    if row is None:
        raise LookupError("Kategori tidak ditemukan.")
    return json.loads(row["aspects_json"]) or default_aspects(category)


def update_aspects(category, aspects):
    if not isinstance(aspects, dict) or not 1 <= len(aspects) <= 20:
        raise ValueError("Isi 1–20 aspek untuk kategori ini.")
    if any(not re.fullmatch(r"[a-z0-9_]{1,50}", key) or not isinstance(name, str)
           or not name.strip() or len(name) > 80 or re.search(r"[\r\n\t]", name) for key, name in aspects.items()):
        raise ValueError("Kunci aspek memakai huruf kecil, angka, dan _. Nama aspek maksimal 80 karakter.")
    aspects = {key: name.strip() for key, name in aspects.items()}
    if len({name.casefold() for name in aspects.values()}) != len(aspects):
        raise ValueError("Nama setiap aspek harus berbeda.")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        previous = category_aspects(db, category)
        db.execute("UPDATE categories SET aspects_json=? WHERE key=?", (json.dumps(aspects), category))
        if previous != aspects:
            review_ids = "SELECT id FROM reviews WHERE product_id IN (SELECT id FROM products WHERE category_key=?)"
            db.execute("DELETE FROM review_aspect_predictions WHERE review_id IN (" + review_ids + ")", (category,))
            db.execute("DELETE FROM review_analysis_runs WHERE review_id IN (" + review_ids + ")", (category,))
        db.commit()
    return aspects


# An edited aspect name requires another human review of its meaning.
REVIEWED = """NOT EXISTS (SELECT 1 FROM json_each(?) aspect WHERE NOT EXISTS (
    SELECT 1 FROM review_annotations a WHERE a.review_id=r.id
    AND a.aspect_key=aspect.key AND a.aspect_name=aspect.value))"""


def annotation_queue(category, limit, offset, include_reviewed=False):
    with database() as db:
        db.execute("BEGIN")
        aspects = category_aspects(db, category)
        encoded = json.dumps(aspects)
        base = " FROM reviews r JOIN products p ON p.id=r.product_id WHERE p.category_key=? AND trim(r.text)<>''"
        stats = db.execute(f"SELECT COUNT(*) total, COALESCE(SUM({REVIEWED}),0) reviewed" + base,
                           (encoded, category)).fetchone()
        where, args = base, [category]
        if not include_reviewed:
            where += f" AND NOT ({REVIEWED})"
            args.append(encoded)
        rows = db.execute("""SELECT r.id, r.product_id, r.text, r.rating, r.source_url, r.review_date,
            p.brand, p.model, p.variant""" + where + """ ORDER BY ROW_NUMBER() OVER (
            PARTITION BY p.brand,p.model,COALESCE(r.rating,-1) ORDER BY r.id),
            COALESCE(r.rating,-1),p.id,r.id LIMIT ? OFFSET ?""",
                          (*args, limit, offset)).fetchall()
        reviews = []
        for row in rows:
            item = dict(row)
            item["annotations"] = [dict(annotation) for annotation in db.execute(
                "SELECT aspect_key, aspect_name, sentiment, evidence FROM review_annotations WHERE review_id=?",
                (item["id"],)) if aspects.get(annotation["aspect_key"]) == annotation["aspect_name"]]
            reviews.append(item)
    return {"category": category, "aspects": aspects, "labels": list(LABELS),
            "total": stats["total"], "reviewed": stats["reviewed"], "reviews": reviews}


def confirm_annotation(review_id, annotations):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        review = db.execute("""SELECT r.text, p.category_key FROM reviews r
            JOIN products p ON p.id=r.product_id WHERE r.id=?""", (review_id,)).fetchone()
        if review is None:
            raise LookupError("Ulasan tidak ditemukan.")
        if not review["text"].strip():
            raise ValueError("Penilaian tanpa teks hanya dipakai untuk statistik rating.")
        aspects = category_aspects(db, review["category_key"])
        if not isinstance(annotations, list) or len(annotations) != len(aspects):
            raise ValueError("Periksa seluruh aspek sebelum menyimpan label.")
        keys = [item.get("aspect_key") for item in annotations if isinstance(item, dict)]
        if (len(keys) != len(annotations) or any(not isinstance(key, str) for key in keys)
                or set(keys) != set(aspects) or len(set(keys)) != len(keys)):
            raise ValueError("Aspek berubah atau tidak lengkap. Muat ulang formulir label.")
        values = []
        for item in annotations:
            key, label = item["aspect_key"], item.get("sentiment")
            evidence = item.get("evidence", "")
            if label not in LABELS or not isinstance(evidence, str):
                raise ValueError("Pilih sentimen yang valid untuk setiap aspek.")
            if label == "not_mentioned":
                evidence = ""
            elif not evidence.strip() or evidence not in review["text"]:
                raise ValueError("Bukti harus berupa kutipan persis dari ulasan asli.")
            values.append((review_id, key, aspects[key], label, evidence,
                           datetime.now(timezone.utc).isoformat(timespec="seconds")))
        db.executemany("""INSERT INTO review_annotations
            (review_id,aspect_key,aspect_name,sentiment,evidence,confirmed_at) VALUES (?,?,?,?,?,?)
            ON CONFLICT(review_id,aspect_key) DO UPDATE SET aspect_name=excluded.aspect_name,
            sentiment=excluded.sentiment,evidence=excluded.evidence,confirmed_at=excluded.confirmed_at""", values)
        db.commit()
    return {"review_id": review_id, "saved": len(values)}


def export_annotations():
    output = io.StringIO(newline="")
    fields = ["format", "category", "product_group", "review_id", "review_text",
              "aspect_key", "aspect", "sentiment", "evidence", "reviewed"]
    writer = csv.DictWriter(output, fields)
    writer.writeheader()
    with database() as db:
        db.execute("BEGIN")
        categories = db.execute("SELECT key FROM categories ORDER BY key").fetchall()
        for category in categories:
            aspects = category_aspects(db, category["key"])
            encoded = json.dumps(aspects)
            rows = db.execute("""SELECT r.id, r.text, r.source_url, p.category_key, p.brand, p.model
                FROM reviews r JOIN products p ON p.id=r.product_id
                WHERE p.category_key=? AND trim(r.text)<>'' AND """ + REVIEWED + " ORDER BY r.id",
                              (category["key"], encoded)).fetchall()
            for row in rows:
                # Keep variants and repeated imports of one product in the same evaluation group.
                identity = row["source_url"] or json.dumps([row["category_key"], row["brand"].casefold(), row["model"].casefold()])
                group = hashlib.sha256(identity.encode()).hexdigest()[:20]
                for annotation in db.execute("SELECT * FROM review_annotations WHERE review_id=?", (row["id"],)):
                    if aspects.get(annotation["aspect_key"]) != annotation["aspect_name"]:
                        continue
                    writer.writerow(spreadsheet_row({
                        "format": "mytools-absa-v1", "category": row["category_key"],
                        "product_group": group, "review_id": row["id"], "review_text": row["text"],
                        "aspect_key": annotation["aspect_key"], "aspect": annotation["aspect_name"],
                        "sentiment": annotation["sentiment"], "evidence": annotation["evidence"], "reviewed": "true",
                    }))
    return output.getvalue()
