import csv
import importlib.util
import io
import json
from pathlib import Path

import pytest

from test_audit_regressions import BASE, client, import_csv
from removebg.modules.decision_support.infrastructure import database as storage


def seed(client):
    text = "category,brand,model,review_text,rating\nlaptop,A,L,Proses cepat tetapi panas,4\nbaju,B,K,Kain lembut dan ukuran pas,5\nalat_lab,C,M,Alat sesuai deskripsi,4\nlaptop,A,L,,3\n"
    assert import_csv(client, text).status_code == 200


def queue(client, category="laptop", include_reviewed=False):
    response = client.get(BASE + "/annotations", params={"category": category, "include_reviewed": include_reviewed})
    assert response.status_code == 200
    return response.json()


def reviewed_payload(data):
    text = data["reviews"][0]["text"]
    values = [{"aspect_key": key, "sentiment": "not_mentioned", "evidence": ""}
              for key in data["aspects"]]
    values[0].update(sentiment="positive", evidence=text)
    return {"confirmed": True, "annotations": values}


def test_categories_get_suitable_defaults_and_custom_categories_are_supported(client):
    seed(client)
    categories = {item["key"]: item for item in client.get(BASE + "/categories").json()["categories"]}
    assert "performance" in categories["laptop"]["aspects"]
    assert "fabric" in categories["baju"]["aspects"]
    assert "description_match" in categories["alat_lab"]["aspects"]
    with storage.database() as db:
        db.execute("UPDATE categories SET aspects_json='{}' WHERE key='laptop'")
        db.commit()
    assert "performance" in queue(client)["aspects"]


def test_annotation_requires_confirmation_complete_aspects_and_exact_evidence(client):
    seed(client)
    data = queue(client)
    assert data["total"] == 1 and data["reviewed"] == 0
    review_id = data["reviews"][0]["id"]
    payload = reviewed_payload(data)
    path = BASE + f"/reviews/{review_id}/annotations"
    assert client.put(path, json={**payload, "confirmed": False}).status_code == 400
    assert client.put(path, json={**payload, "annotations": payload["annotations"][:-1]}).status_code == 400
    payload["annotations"][0]["evidence"] = "Kutipan yang tidak ada"
    assert client.put(path, json=payload).status_code == 400
    with storage.database() as db:
        assert db.execute("SELECT count(*) FROM review_annotations").fetchone()[0] == 0
    payload = reviewed_payload(data)
    assert client.put(path, json=payload).status_code == 200
    assert queue(client)["reviewed"] == 1 and queue(client)["reviews"] == []
    saved = queue(client, include_reviewed=True)
    assert len(saved["reviews"][0]["annotations"]) == len(data["aspects"])
    export = client.get(BASE + "/annotations/export")
    rows = list(csv.DictReader(io.StringIO(export.content.decode("utf-8-sig"))))
    assert len(rows) == len(data["aspects"])
    assert all(row["reviewed"] == "true" and row["category"] == "laptop" for row in rows)
    assert all(row["review_text"] == data["reviews"][0]["text"] for row in rows)
    # Other categories and rating-only reviews remain unmodified.
    with storage.database() as db:
        assert db.execute("SELECT count(*) FROM reviews").fetchone()[0] == 4


def test_renaming_aspects_retains_labels_but_requires_review_and_invalidates_derived_results(client):
    seed(client)
    data = queue(client)
    review_id = data["reviews"][0]["id"]
    assert client.put(BASE + f"/reviews/{review_id}/annotations", json=reviewed_payload(data)).status_code == 200
    with storage.database() as db:
        db.execute("INSERT INTO review_analysis_runs VALUES (?,?,?)", (review_id, "fixture", "2026"))
        db.execute("INSERT INTO review_aspect_predictions VALUES (?,?,?,?,?,?)",
                   (review_id, "performance", "positive", .9, "fixture", "2026"))
        db.commit()
    aspects = dict(data["aspects"])
    key = next(iter(aspects))
    aspects[key] = "Nama aspek yang diubah"
    assert client.put(BASE + "/categories/laptop/aspects", json={"aspects": aspects}).status_code == 200
    assert queue(client)["reviewed"] == 0
    with storage.database() as db:
        assert db.execute("SELECT count(*) FROM review_annotations").fetchone()[0] == len(data["aspects"])
        assert db.execute("SELECT count(*) FROM review_analysis_runs").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM review_aspect_predictions").fetchone()[0] == 0
    assert list(csv.DictReader(io.StringIO(client.get(BASE + "/annotations/export").content.decode("utf-8-sig")))) == []


@pytest.mark.parametrize("payload", [
    {"aspects": {}}, {"aspects": {"bad key": "Nama"}},
    {"aspects": {"key": None}}, {"aspects": {"key": " "}},
    {"aspects": {"a": "Nama", "b": "nama"}}, {"aspects": {"key": "Nama\nAspek"}},
])
def test_invalid_aspect_configuration_is_rejected(client, payload):
    seed(client)
    assert client.put(BASE + "/categories/laptop/aspects", json=payload).status_code == 400
    assert "performance" in queue(client)["aspects"]


def training_module():
    path = Path(__file__).resolve().parents[3] / "ml/src/decision_support_ml/training/train_absa.py"
    spec = importlib.util.spec_from_file_location("training_annotations_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_training(path, category, group, text, reviewed="true"):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, ["format", "category", "product_group", "review_text", "aspect", "sentiment", "reviewed"])
        writer.writeheader()
        writer.writerow({"format": "mytools-absa-v1", "category": category, "product_group": group,
                         "review_text": text, "aspect": "Bahan kain", "sentiment": "positive", "reviewed": reviewed})


def test_training_accepts_other_categories_and_rejects_unreviewed_data(tmp_path):
    training = training_module()
    path = tmp_path / "data.csv"
    write_training(path, "baju", "A", "Kain lembut")
    examples = training.read_examples(path)
    assert examples[0][1] == "baju · Bahan kain"
    write_training(path, "baju", "A", "Kain lembut", reviewed="false")
    with pytest.raises(ValueError, match="belum ditinjau"):
        training.read_examples(path)


def test_training_prevents_product_and_text_leakage_across_splits(tmp_path):
    training = training_module()
    train, evaluation = tmp_path / "train.csv", tmp_path / "eval.csv"
    write_training(train, "baju", "A", "Kain lembut")
    write_training(evaluation, "baju", "A", "Ukuran sesuai")
    with pytest.raises(ValueError, match="Produk yang sama"):
        training.validate_split(train, evaluation)
    write_training(evaluation, "baju", "B", "KAIN  LEMBUT")
    with pytest.raises(ValueError, match="Komentar yang sama"):
        training.validate_split(train, evaluation)
    write_training(evaluation, "baju", "B", "Ukuran sesuai")
    assert training.validate_split(train, evaluation) == ["baju"]


def test_predictor_uses_category_aspects_and_preserves_legacy_label_order(monkeypatch):
    import torch
    from types import SimpleNamespace
    from transformers import BatchEncoding
    from removebg.modules.decision_support.integrations.ml.indobert_predictor import IndoBertAspectPredictor

    predictor = IndoBertAspectPredictor()
    prompts = []

    def tokenizer(texts, aspects, **_):
        prompts.extend(aspects)
        return BatchEncoding({"input_ids": torch.zeros((len(texts), 2), dtype=torch.long)})

    labels = ("not_mentioned", "negative", "neutral", "positive")
    class Model:
        config = SimpleNamespace(id2label=dict(enumerate(labels)))
        def __call__(self, **_):
            return SimpleNamespace(logits=torch.tensor([[0., 0., 0., 12.], [0., 12., 0., 0.]]))

    monkeypatch.setattr(predictor, "model_version", lambda: "fixture-v1")
    monkeypatch.setattr(predictor, "health", lambda: {"category_context": True})
    monkeypatch.setattr(predictor, "_load", lambda version: (tokenizer, Model(), "cpu", version))
    predictions, version = predictor.analyze([{"id": 7, "text": "contoh sintetis"}],
                                              {"performance": "Performa", "battery": "Baterai"}, "laptop")
    assert prompts == ["laptop · Performa", "laptop · Baterai"]
    assert [(row[0], row[1], row[2]) for row in predictions] == [
        (7, "performance", "positive"), (7, "battery", "negative"),
    ]
    assert version == "fixture-v1"


def test_evaluation_reports_results_for_each_category():
    import torch
    from types import SimpleNamespace
    from torch.utils.data import DataLoader, TensorDataset

    training = training_module()
    class Model:
        def eval(self):
            return self
        def __call__(self, **_):
            return SimpleNamespace(logits=torch.tensor([[0., 0., 0., 12., 0.], [0., 12., 0., 0., 0.]]))

    data = torch.zeros((2, 2), dtype=torch.long)
    loader = DataLoader(TensorDataset(data, data, data, torch.tensor([3, 1])), batch_size=2)
    result = training.evaluate(Model(), loader, "cpu", ["laptop", "baju"])
    assert set(result["per_category"]) == {"laptop", "baju"}
    assert result["per_category"]["laptop"]["per_class"]["positive"]["recall"] == 1
    assert result["per_category"]["baju"]["per_class"]["negative"]["recall"] == 1


def test_legacy_training_csv_and_four_label_metrics_remain_supported(tmp_path):
    training = training_module()
    path = tmp_path / "legacy.csv"
    path.write_text("review_text,aspect,sentiment\nBaterai tahan lama,battery,positive\n", encoding="utf-8")
    assert training.read_examples(path)[0][1] == "tws · Baterai"
    labels = training.LABELS[:4]
    matrix = [[int(i == j) for j in range(4)] for i in range(4)]
    assert training.classification_metrics(matrix, labels)["macro_f1"] == 1


def test_model_availability_is_scoped_to_evaluated_category_and_legacy_labels(tmp_path, monkeypatch):
    from removebg.modules.decision_support.integrations.ml import indobert_predictor as adapter

    monkeypatch.setattr(adapter, "MODEL_PATH", tmp_path)
    (tmp_path / "config.json").write_text("{}")
    (tmp_path / "model.safetensors").write_bytes(b"fixture metadata only, never loaded")
    report = {"labels": list(adapter.LABELS[:4]), "best_eval": {"macro_f1": .5}}
    (tmp_path / "evaluation.json").write_text(json.dumps(report))
    assert adapter.predictor.health("tws")["ready"]
    assert adapter.predictor.health("tws")["labels"] == list(adapter.LABELS[:4])
    assert not adapter.predictor.health("laptop")["ready"]
    report.update(categories=["laptop", "baju"], category_context=True,
                  best_eval={"macro_f1": .5, "per_category": {"laptop": {"macro_f1": .6}}})
    (tmp_path / "evaluation.json").write_text(json.dumps(report))
    assert adapter.predictor.health("laptop")["evaluation"]["macro_f1"] == .6
    assert not adapter.predictor.health("baju")["ready"]
