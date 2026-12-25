import argparse
import json
from pathlib import Path

import numpy as np
import onnx
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
)

from pipeline.data import split
from pipeline.network import load_native
from scoring.engine import predict, session
from scoring.features import COLUMNS, TARGET, transform

THRESHOLD = 0.30


def metrics(y, p):
    predicted = p >= THRESHOLD
    return {
        "auc": float(roc_auc_score(y, p)),
        "average_precision": float(average_precision_score(y, p)),
        "log_loss": float(log_loss(y, p)),
        "f1": float(f1_score(y, predicted)),
        "precision": float(precision_score(y, predicted, zero_division=0)),
        "recall": float(recall_score(y, predicted)),
    }


def validate(folder, variant, frame, original=None):
    raw = transform(frame[COLUMNS])
    y = frame[TARGET]
    native = folder / f"{variant}.npz"
    baseline = load_native(native)(raw)
    if original is not None:
        np.testing.assert_allclose(original.predict_proba(raw)[:, 1], baseline, atol=1e-6)
    report = {"native": {**metrics(y, baseline), "bytes": native.stat().st_size}}
    for name, suffix in (("fp32", ".onnx"), ("int8", ".int8.onnx")):
        path = folder / (variant + suffix)
        onnx.checker.check_model(str(path))
        engine = session(path)
        scores = np.concatenate([predict(engine, x) for x in np.array_split(raw, 60)])
        diff = np.abs(scores - baseline)
        report[name] = {
            **metrics(y, scores),
            "bytes": path.stat().st_size,
            "mae": float(diff.mean()),
            "max_error": float(diff.max()),
            "changed": int(np.count_nonzero((scores >= THRESHOLD) != (baseline >= THRESHOLD))),
        }
    if report["fp32"]["max_error"] > 1e-5:
        raise ValueError("Ошибка конвертации ONNX")
    quant = report["int8"]
    if quant["mae"] > 0.01 or quant["bytes"] >= report["fp32"]["bytes"]:
        raise ValueError("Не выполнены условия квантизации")
    if quant["auc"] < max(0.72, report["native"]["auc"] - 0.005):
        raise ValueError("Недостаточный ROC AUC")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", type=Path, default=Path("models"))
    args = parser.parse_args()
    test = split()[2]
    print(json.dumps({v: validate(args.models, v, test) for v in "AB"}, indent=2))
