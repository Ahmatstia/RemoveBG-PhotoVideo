import logging
from datetime import datetime, timezone

from removebg.modules.decision_support.infrastructure.repository import pending_reviews, save_analysis, list_categories
from removebg.modules.decision_support.integrations.ml.indobert_predictor import predictor

logger = logging.getLogger(__name__)


def analyze_reviews(limit, category="tws"):
    if not predictor.health(category)["ready"]:
        raise RuntimeError("Model ABSA belum tersedia. Latih model dengan data anotasi yang sah terlebih dahulu.")
    try:
        version = predictor.model_version()
        profile = next((item for item in list_categories() if item["key"] == category), None)
        if profile is None:
            raise RuntimeError("Kategori belum tersedia.")
        reviews = pending_reviews(version, limit, category)
        predictions, version = predictor.analyze(reviews, profile["aspects"], category)
    except Exception:
        logger.exception("Decision support ABSA failed")
        raise
    analyzed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save_analysis(reviews, predictions, version, analyzed_at)
    return {"reviews_analyzed": len(reviews), "aspect_predictions": len(predictions), "model_version": version}
