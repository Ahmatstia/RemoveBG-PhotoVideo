import csv
import io
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from test_audit_regressions import BASE, client, import_csv
from removebg.modules.decision_support.application import product_sentiment as service


@pytest.fixture
def classified(client, monkeypatch):
    text = ("category,brand,model,variant,review_text,rating\n"
            "laptop,A,L,8,+Barang bagus,5\nlaptop,A,L,16,Barang rusak,1\n"
            "laptop,A,L,8,Paket diterima kemarin,3\nlaptop,A,L,8,,4\n"
            "baju,B,K,M,Kain nyaman,5\n")
    assert import_csv(client, text).status_code == 200
    labels = {"+Barang bagus": "positive", "Barang rusak": "negative", "Paket diterima kemarin": "neutral"}
    predictor = Mock(side_effect=lambda texts: [
        {"sentiment": labels[text], "confidence": .9} for text in texts
    ])
    monkeypatch.setattr(service.sentiment_predictor, "predict", predictor)
    return predictor


def test_automatic_analysis_counts_all_variants_and_skips_rating_only(client, classified):
    path = BASE + "/products/1/sentiment"
    report = client.get(path).json()
    assert (report["total"], report["with_text"], report["rating_only"], report["pending"]) == (4, 3, 1, 3)
    assert report["analyzed"] == 0
    report = client.post(path).json()
    assert report["pending"] == 0 and report["analyzed"] == 3
    assert report["counts"] == {"positive": 1, "neutral": 1, "negative": 1}
    assert report["examples"]["negative"][0]["text"] == "Barang rusak"
    assert client.post(path).json()["analyzed"] == 3
    classified.assert_called_once()
    exported = client.get(path + "/export")
    rows = list(csv.DictReader(io.StringIO(exported.content.decode("utf-8-sig"))))
    assert len(rows) == 3
    assert rows[0]["review_text"] == "'+Barang bagus"
    assert all(row["model_version"] == service.MODEL_VERSION for row in rows)


def test_completed_batches_survive_failure_and_resume(client, classified):
    report = service.analyze_product_sentiment(1, limit=1)
    assert report["analyzed"] == 1 and report["pending"] == 2
    original = classified.side_effect
    classified.side_effect = RuntimeError("synthetic interrupted inference")
    path = BASE + "/products/1/sentiment"
    assert client.post(path).status_code == 503
    assert client.get(path).json()["analyzed"] == 1
    classified.side_effect = original
    result = client.post(path).json()
    assert result["analyzed"] == 3 and result["pending"] == 0


def test_concurrent_analysis_reuses_predictions(client, classified):
    path = BASE + "/products/1/sentiment"
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda _: client.post(path), range(2)))
    assert all(response.status_code == 200 and response.json()["analyzed"] == 3 for response in responses)
    classified.assert_called_once()


@pytest.mark.parametrize("predictions", [
    [], [{"sentiment": "positive", "confidence": float("nan")}] * 3,
    [{"sentiment": "unrecognized", "confidence": .9}] * 3,
])
def test_invalid_predictions_do_not_leave_partial_batch(client, classified, predictions):
    classified.side_effect = None
    classified.return_value = predictions
    path = BASE + "/products/1/sentiment"
    assert client.post(path).status_code == 503
    assert client.get(path).json()["analyzed"] == 0


def test_rating_only_product_needs_no_model_and_missing_product_is_404(client, monkeypatch):
    assert import_csv(client, "category,brand,model,rating\nother,A,R,5\n").status_code == 200
    predictor = Mock(side_effect=AssertionError("model should not be used"))
    monkeypatch.setattr(service.sentiment_predictor, "predict", predictor)
    report = client.post(BASE + "/products/1/sentiment").json()
    assert report["total"] == 1 and report["with_text"] == 0 and report["pending"] == 0
    assert client.get(BASE + "/products/999/sentiment").status_code == 404
    predictor.assert_not_called()


def test_generic_rating_observations_are_preserved_across_variants(client):
    raw = "category,brand,model,variant,rating\nother,A,R,X,5\nother,A,R,Y,5\n"
    assert import_csv(client, raw).status_code == 200
    assert client.get(BASE + "/products/1/sentiment").json()["total"] == 2


def test_model_predictions_map_configured_labels_and_include_long_review_windows(monkeypatch):
    import torch
    from types import SimpleNamespace
    from transformers import BatchEncoding
    from removebg.modules.decision_support.integrations.ml.sentiment_predictor import SentimentPredictor

    predictor = SentimentPredictor()
    observed = {}

    def tokenizer(texts, **kwargs):
        observed.update(kwargs)
        return BatchEncoding({"input_ids": torch.zeros((3, 2), dtype=torch.long),
                              "attention_mask": torch.ones((3, 2), dtype=torch.long),
                              "overflow_to_sample_mapping": torch.tensor([0, 0, 1])})

    class Model:
        config = SimpleNamespace(id2label={0: "positive", 1: "neutral", 2: "negative"})
        def __call__(self, **_):
            return SimpleNamespace(logits=torch.tensor([[12., 0., 0.], [0., 0., 12.], [0., 12., 0.]]))

    monkeypatch.setattr(predictor, "_load", lambda: (tokenizer, Model()))
    results = predictor.predict(["komentar panjang", "komentar kedua"])
    assert observed["return_overflowing_tokens"] is True
    assert len(results) == 2 and .49 < results[0]["confidence"] < .51
    assert results[1]["sentiment"] == "neutral"


def test_interrupted_model_download_can_resume(monkeypatch):
    from types import SimpleNamespace
    from removebg.modules.decision_support.integrations.ml import sentiment_predictor as module

    download = Mock(side_effect=["incomplete-cache", "complete-cache"])
    tokenizer = Mock(side_effect=[OSError("missing tokenizer file"), "tokenizer"])
    model = Mock()
    model.to.return_value.eval.return_value.config = SimpleNamespace(
        id2label={0: "positive", 1: "neutral", 2: "negative"})
    monkeypatch.setattr(module, "snapshot_download", download)
    monkeypatch.setattr(module.AutoTokenizer, "from_pretrained", tokenizer)
    monkeypatch.setattr(module.AutoModelForSequenceClassification, "from_pretrained", Mock(return_value=model))
    assert module.SentimentPredictor()._load()[0] == "tokenizer"
    assert download.call_args_list[0].kwargs["local_files_only"] is True
    assert "local_files_only" not in download.call_args_list[1].kwargs
