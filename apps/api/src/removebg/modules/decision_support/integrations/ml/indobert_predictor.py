import json
from functools import lru_cache
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from removebg.config import ROOT
from removebg.modules.decision_support.domain.taxonomy import ASPECTS, LABELS, aspect_prompt

MODEL_PATH = ROOT / "ml" / "artifacts" / "decision-support-absa"


class IndoBertAspectPredictor:
    def model_version(self):
        version_path = MODEL_PATH / "MODEL_VERSION.txt"
        return version_path.read_text(encoding="utf-8").strip() if version_path.is_file() else "decision-support-absa-local"

    def health(self, category=None):
        weights_exist = any((MODEL_PATH / name).is_file() for name in ("model.safetensors", "pytorch_model.bin"))
        ready = (MODEL_PATH / "config.json").is_file() and (MODEL_PATH / "evaluation.json").is_file() and weights_exist
        evaluation = None
        categories = []
        category_context = False
        labels = list(LABELS)
        if ready:
            try:
                report = json.loads((MODEL_PATH / "evaluation.json").read_text(encoding="utf-8"))
                evaluation = report.get("best_eval")
                labels = report.get("labels", list(LABELS[:4]))
                categories = report.get("categories", ["tws"])
                category_context = report.get("category_context", False)
                if category is not None and category_context:
                    evaluation = (evaluation or {}).get("per_category", {}).get(category)
                    ready = ready and isinstance(evaluation, dict)
            except (OSError, json.JSONDecodeError):
                ready = False
        return {"ready": ready and (category is None or category in categories),
                "base_model": "indobenchmark/indobert-base-p1", "categories": categories,
                "category_context": category_context, "evaluation": evaluation, "labels": labels}

    @lru_cache(maxsize=1)
    def _load(self, version):
        tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH, local_files_only=True)
        model = AutoModelForSequenceClassification.from_pretrained(MODEL_PATH, local_files_only=True)
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model.to(device).eval()
        return tokenizer, model, device, version

    def analyze(self, reviews, aspects=None, category="tws"):
        tokenizer, model, device, version = self._load(self.model_version())
        predictions = []
        aspects = aspects or ASPECTS
        aspect_names = list(aspects)
        prompts = [aspect_prompt(category, aspects[key]) if self.health()["category_context"] else aspects[key]
                   for key in aspect_names]
        if any(label not in LABELS for label in model.config.id2label.values()):
            raise ValueError("Label model tidak sesuai dengan format sentimen aplikasi.")
        for review in reviews:
            inputs = tokenizer([review["text"]] * len(aspect_names), prompts,
                               return_tensors="pt", truncation=True, padding=True, max_length=192).to(device)
            with torch.inference_mode():
                probabilities = torch.softmax(model(**inputs).logits.float(), dim=-1).cpu()
            for aspect_key, probs in zip(aspect_names, probabilities.tolist()):
                label_index = max(range(len(probs)), key=probs.__getitem__)
                sentiment = model.config.id2label[label_index]
                if sentiment != "not_mentioned" and probs[label_index] >= 0.55:
                    predictions.append((review["id"], aspect_key, sentiment, probs[label_index]))
        return predictions, version


predictor = IndoBertAspectPredictor()
