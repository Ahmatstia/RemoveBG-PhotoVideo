from functools import lru_cache

import torch
from huggingface_hub import snapshot_download
from huggingface_hub.errors import LocalEntryNotFoundError
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from removebg.config import MODELS

MODEL_ID = "w11wo/indonesian-roberta-base-sentiment-classifier"
MODEL_REVISION = "ac452dcb0f4966130bba44f4ee0013bb5d52c282"
MODEL_VERSION = MODEL_ID + "@" + MODEL_REVISION + ":windows256-v1"
SENTIMENTS = ("positive", "neutral", "negative")


class SentimentPredictor:
    @lru_cache(maxsize=1)
    def _load(self):
        options = dict(revision=MODEL_REVISION, token=False, cache_dir=MODELS / "sentiment-roberta",
                       allow_patterns=["*.json", "*.txt", "model.safetensors"])
        def load(path):
            tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
            model = AutoModelForSequenceClassification.from_pretrained(
                path, local_files_only=True, trust_remote_code=False, use_safetensors=True,
            ).to("cpu").eval()
            return tokenizer, model

        try:
            path = snapshot_download(MODEL_ID, local_files_only=True, **options)
            tokenizer, model = load(path)
        except (LocalEntryNotFoundError, OSError):
            # Resume an interrupted first download as well as an empty cache.
            path = snapshot_download(MODEL_ID, **options)
            tokenizer, model = load(path)
        if set(model.config.id2label.values()) != set(SENTIMENTS):
            raise ValueError("Label model sentimen tidak sesuai.")
        return tokenizer, model

    def predict(self, texts):
        if not texts:
            return []
        tokenizer, model = self._load()
        results = []
        for start in range(0, len(texts), 8):
            batch = texts[start:start + 8]
            # Include the end of long comments instead of silently discarding it.
            encoded = tokenizer(batch, padding=True, truncation=True, max_length=256, stride=32,
                                return_overflowing_tokens=True, return_tensors="pt")
            mapping = encoded.pop("overflow_to_sample_mapping").tolist()
            totals = torch.zeros((len(batch), 3))
            windows = torch.zeros(len(batch))
            for offset in range(0, len(mapping), 8):
                inputs = {key: value[offset:offset + 8] for key, value in encoded.items()}
                with torch.inference_mode():
                    probabilities = torch.softmax(model(**inputs).logits.float(), dim=-1)
                for index, scores in zip(mapping[offset:offset + 8], probabilities):
                    totals[index] += scores
                    windows[index] += 1
            if torch.any(windows == 0) or not torch.isfinite(totals).all():
                raise ValueError("Model tidak menghasilkan prediksi yang valid.")
            for scores in (totals / windows.unsqueeze(1)).tolist():
                label_id = max(range(3), key=scores.__getitem__)
                results.append({"sentiment": model.config.id2label[label_id],
                                "confidence": scores[label_id]})
        return results


sentiment_predictor = SentimentPredictor()
