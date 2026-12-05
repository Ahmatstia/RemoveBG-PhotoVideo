import os
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PORT = int(os.environ.get("MYTOOLS_PORT", "7860"))
SHOPEE_PAGE_DELAY_SECONDS = 3
CACHE_NAME = "RemoveBG-Local" if PORT == 7860 else f"RemoveBG-Local-{PORT}"
OUTPUTS = Path(tempfile.gettempdir()) / CACHE_NAME / "outputs"
MODELS = ROOT / "models"
SAM_ID = "facebook/sam2.1-hiera-small"


def clear_outputs():
    shutil.rmtree(OUTPUTS, ignore_errors=True)


def prepare_dirs():
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    MODELS.mkdir(parents=True, exist_ok=True)
