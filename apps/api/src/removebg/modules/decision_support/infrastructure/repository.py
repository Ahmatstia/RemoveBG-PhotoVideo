import json
from removebg.modules.decision_support.domain.taxonomy import default_aspects
from removebg.modules.decision_support.domain.text import normalize_text
from removebg.modules.decision_support.infrastructure.database import database


def list_categories():
    with database() as db:
        rows = db.execute("""SELECT c.key, c.name, c.aspects_json, COUNT(p.id) product_count
            FROM categories c LEFT JOIN products p ON p.category_key=c.key
            GROUP BY c.key ORDER BY c.name""").fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["aspects"] = json.loads(item.pop("aspects_json")) or default_aspects(item["key"])
        result.append(item)
    return result


def list_products(category, search, limit=50, offset=0):
    query = """SELECT COUNT(*) OVER() AS total, p.id, p.category_key, p.brand, p.model, p.variant, p.specs_json,
        (SELECT json_group_object(attribute_key, value) FROM (
            SELECT attribute_key, value, ROW_NUMBER() OVER (
                PARTITION BY attribute_key ORDER BY observed_at DESC, id DESC) pos
            FROM product_spec_observations WHERE product_id=p.id) WHERE pos=1) observed_specs,
        COUNT(DISTINCT r.id) review_count, AVG(r.rating) average_rating,
        (SELECT price FROM price_observations po WHERE po.product_id=p.id ORDER BY observed_at DESC, id DESC LIMIT 1) latest_price,
        (SELECT currency FROM price_observations po WHERE po.product_id=p.id ORDER BY observed_at DESC, id DESC LIMIT 1) currency,
        (SELECT observed_at FROM price_observations po WHERE po.product_id=p.id ORDER BY observed_at DESC, id DESC LIMIT 1) price_observed_at
        FROM products p LEFT JOIN reviews r ON r.product_id=p.id WHERE p.category_key=?"""
    args = [category]
    if search.strip():
        query += " AND (p.brand LIKE ? OR p.model LIKE ? OR p.variant LIKE ?)"
        term = f"%{search.strip()}%"
        args += [term, term, term]
    query += " GROUP BY p.id ORDER BY p.brand, p.model, p.id LIMIT ? OFFSET ?"
    with database() as db:
        found = db.execute(query, [*args, limit + 1, offset]).fetchall()
    result = []
    for row in found[:limit]:
        item = dict(row)
        del item["total"]
        item["specs"] = {**json.loads(item.pop("specs_json")), **json.loads(item.pop("observed_specs"))}
        item["average_rating"] = round(item["average_rating"], 2) if item["average_rating"] is not None else None
        result.append(item)
    return {"products": result, "total": found[0]["total"] if found else 0, "has_more": len(found) > limit}


def product_detail(product_id):
    with database() as db:
        row = db.execute("""SELECT p.*,
            (SELECT COUNT(*) FROM reviews WHERE product_id=p.id) review_count,
            (SELECT AVG(rating) FROM reviews WHERE product_id=p.id) average_rating
            FROM products p WHERE p.id=?""", (product_id,)).fetchone()
        if not row:
            return None
        product = dict(row)
        if product["average_rating"] is not None:
            product["average_rating"] = round(product["average_rating"], 2)
        product["specs"] = json.loads(product.pop("specs_json"))
        product["prices"] = [dict(item) for item in db.execute(
            "SELECT source_name, source_url, price, currency, observed_at FROM price_observations WHERE product_id=? ORDER BY observed_at DESC, id DESC LIMIT 30",
            (product_id,),
        )]
        latest_price = product["prices"][0] if product["prices"] else {}
        product.update(latest_price=latest_price.get("price"), currency=latest_price.get("currency"),
                       price_observed_at=latest_price.get("observed_at"))
        product["specification_sources"] = [dict(item) for item in db.execute(
            "SELECT attribute_key, value, source_name, source_url, observed_at FROM product_spec_observations WHERE product_id=? ORDER BY observed_at DESC, id DESC",
            (product_id,),
        )]
        for observation in reversed(product["specification_sources"]):
            product["specs"][observation["attribute_key"]] = observation["value"]
        product["reviews"] = [dict(item) for item in db.execute(
            "SELECT id, source_name, source_url, text, rating, review_date, imported_at FROM reviews WHERE product_id=? ORDER BY review_date DESC, id DESC LIMIT 100",
            (product_id,),
        )]
        product["aspect_insights"] = [dict(item) for item in db.execute("""
            SELECT pred.aspect_key, pred.sentiment, COUNT(*) evidence_count,
                AVG(pred.confidence) confidence
            FROM review_aspect_predictions pred JOIN reviews r ON r.id=pred.review_id
            WHERE r.product_id=? AND pred.model_version=(SELECT model_version FROM review_aspect_predictions
                WHERE review_id IN (SELECT id FROM reviews WHERE product_id=?) ORDER BY analyzed_at DESC LIMIT 1)
            GROUP BY pred.aspect_key, pred.sentiment ORDER BY pred.aspect_key, pred.sentiment
        """, (product_id, product_id))]
    return product


def process_import(rows, source_name, batch_id, imported_at, *, preview):
    """Run identical classification for preview and commit in a single transaction."""
    accepted = duplicates = rejected = products_added = reviews_added = prices_added = 0
    details, products_seen, categories_seen = [], set(), set()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        for row in rows:
            reason = "; ".join(row["problems"])
            if reason:
                status = "rejected"
                rejected += 1
            else:
                product_key = (row["category"], row["brand"], row["model"], row["variant"])
                db.execute("INSERT OR IGNORE INTO categories(key,name,aspects_json) VALUES (?,?,?)",
                           (row["category"], row["category"].replace("_", " ").title(),
                            json.dumps(default_aspects(row["category"]))))
                new_product = db.execute("""INSERT OR IGNORE INTO products
                    (category_key,brand,model,variant,specs_json,created_at) VALUES (?,?,?,?,?,?)""",
                    (*product_key, "{}", imported_at)).rowcount
                products_added += new_product
                pid = db.execute("""SELECT id FROM products WHERE category_key=? AND brand=? COLLATE NOCASE
                    AND model=? COLLATE NOCASE AND variant=? COLLATE NOCASE""", product_key).fetchone()[0]
                products_seen.add(pid)
                changed = new_product
                source = (pid, row["source_name"], row["source_url"])
                date = row["observed_at"]
                # Undated rows describe the same observation when retried on a different day.
                dated = int(row["explicit_date"])
                if row["price"] is not None:
                    value = (*source, row["price"], row["currency"])
                    inserted = db.execute("""INSERT INTO price_observations
                        (product_id,source_name,source_url,price,currency,observed_at)
                        SELECT ?,?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM price_observations
                        WHERE product_id=? AND source_name=? AND source_url=? AND price=? AND currency=?
                        AND (?=0 OR observed_at=?))""", (*value, date, *value, dated, date)).rowcount
                    prices_added += inserted
                    changed += inserted
                for key, spec in row["specs"].items():
                    values = (*source, key, spec)
                    changed += db.execute("""INSERT INTO product_spec_observations
                        (product_id,source_name,source_url,attribute_key,value,observed_at)
                        SELECT ?,?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM product_spec_observations
                        WHERE product_id=? AND source_name=? AND source_url=? AND attribute_key=? AND value=?
                        AND (?=0 OR observed_at=?))""", (*values, date, *values, dated, date)).rowcount
                if row["review_text"] or row["rating"] is not None:
                    inserted = db.execute("""INSERT OR IGNORE INTO reviews(product_id,source_name,source_url,
                        text,normalized_text,rating,review_date,imported_at,fingerprint) VALUES (?,?,?,?,?,?,?,?,?)""",
                        (*source, row["review_text"], normalize_text(row["review_text"]), row["rating"],
                         row["review_date"], imported_at, row["fingerprint"])).rowcount
                    changed += inserted
                    reviews_added += inserted
                if changed:
                    categories_seen.add(row["category"])
                    accepted += 1
                    status = "valid"
                else:
                    duplicates += 1
                    status, reason = "duplicate", "Observasi sudah pernah diimpor"
            if len(details) < 250:
                details.append({"line": row["line"], "status": status, "reason": reason})
        if not preview and not accepted and not duplicates:
            raise ValueError("Tidak ada baris valid untuk disimpan.")
        if preview or not accepted:
            db.rollback()
            batch_id = None
        else:
            db.execute("""INSERT INTO import_batches(id,source_name,imported_at,rows_seen,products_added,
                reviews_added,prices_added) VALUES (?,?,?,?,?,?,?)""",
                (batch_id, source_name, imported_at, len(rows), products_added, reviews_added, prices_added))
            db.commit()
    return {"batch_id": batch_id, "source_name": source_name, "imported_at": imported_at,
            "rows_seen": len(rows), "products_added": products_added, "reviews_added": reviews_added,
            "prices_added": prices_added, "accepted": accepted, "duplicates": duplicates,
            "duplicates_skipped": duplicates, "rejected": rejected, "distinct_products": len(products_seen),
            "rows": details, "category_keys": sorted(categories_seen)}


def pending_reviews(model_version, limit, category="tws"):
    with database() as db:
        return [dict(row) for row in db.execute("""SELECT r.id, r.text FROM reviews r JOIN products p ON p.id=r.product_id
            WHERE p.category_key=? AND trim(r.text)<>'' AND NOT EXISTS (
            SELECT 1 FROM review_analysis_runs run WHERE run.review_id=r.id AND run.model_version=?)
            ORDER BY r.id LIMIT ?""", (category, model_version, limit))]


def save_analysis(reviews, predictions, model_version, analyzed_at):
    with database() as db:
        db.executemany("""INSERT OR REPLACE INTO review_aspect_predictions
            (review_id, aspect_key, sentiment, confidence, model_version, analyzed_at) VALUES (?, ?, ?, ?, ?, ?)""",
            [(rid, key, label, confidence, model_version, analyzed_at) for rid, key, label, confidence in predictions])
        db.executemany("INSERT OR REPLACE INTO review_analysis_runs(review_id, model_version, analyzed_at) VALUES (?, ?, ?)",
                       [(review["id"], model_version, analyzed_at) for review in reviews])
        db.commit()
