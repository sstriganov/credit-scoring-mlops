import hashlib
import json
import os
import re
from pathlib import Path

from scoring.engine import Model
from scoring.features import COLUMNS


def assignment(client_id, percent):
    digest = hashlib.sha256(f"credit-v1:{client_id}".encode()).digest()
    bucket = int.from_bytes(digest[:8], "big") % 100
    return "B" if bucket < percent else "A"


def allocation():
    value = int(os.getenv("AB_PERCENT", "20"))
    if not 0 <= value <= 100:
        raise ValueError("AB_PERCENT должен быть от 0 до 100")
    return value


class Registry:
    def __init__(self, path=Path("models")):
        self.manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        if self.manifest["columns"] != COLUMNS:
            raise ValueError("Несовместимая схема модели")
        self.threshold = self.manifest["threshold"]
        self.bundled = {v: Model(path / f"{v}.onnx", self.manifest["models"][v]) for v in "AB"}
        self.active = self.bundled.copy()

    def refresh(self, store):
        spec = store.json("registry/current.json", {})
        if not spec or spec.get("bundled"):
            self.active = self.bundled.copy()
            return
        digest = spec["sha256"]
        if not re.fullmatch("[0-9a-f]{64}", digest) or spec["version"] != "mlp-b-" + digest[:10]:
            raise ValueError("Некорректная версия B")
        if self.active["B"].version != spec["version"]:
            model = Model(store.read(f"registry/{digest}/B.onnx"), spec)
            self.active = {"A": self.bundled["A"], "B": model}
