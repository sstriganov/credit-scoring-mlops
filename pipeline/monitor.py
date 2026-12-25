from hashlib import sha256
from io import BytesIO
from time import time

import numpy as np
import pandas as pd
from evidently import Report
from evidently.presets import DataDriftPreset
from sklearn.metrics import roc_auc_score

from pipeline.data import check, split
from scoring.engine import predict
from scoring.features import COLUMNS, TARGET, transform
from scoring.registry import Registry, allocation, assignment


def read_window(blob):
    current = pd.read_csv(BytesIO(blob), dtype={"ID": str})
    if len(current) < 100 or current.ID.isna().any() or current.ID.duplicated().any():
        raise ValueError("Нужно минимум 100 наблюдений с уникальными ID")
    if not current.ID.str.fullmatch(r"[a-zA-Z0-9_-]{1,64}").all():
        raise ValueError("Некорректный ID")
    check(current, require_label=False)
    if TARGET not in current:
        current[TARGET] = np.nan
    if not current[TARGET].dropna().isin([0, 1]).all():
        raise ValueError("Ожидались метки 0, 1 или пустое значение")
    return current


def calibration_shift(ref_y, ref_p, y, p):
    bands = [0, 0.15, 0.30, 0.50, 0.70, 1.01]
    comparisons = []
    for lo, hi in zip(bands, bands[1:]):
        old = (ref_y - ref_p)[(ref_p >= lo) & (ref_p < hi)]
        new = (y - p)[(p >= lo) & (p < hi)]
        if min(len(old), len(new)) < 50:
            continue
        change = float(new.mean() - old.mean())
        se = float(np.sqrt(old.var(ddof=1) / len(old) + new.var(ddof=1) / len(new)))
        comparisons.append(
            {
                "range": [lo, hi],
                "n": len(new),
                "delta": change,
                "detected": abs(change) >= max(0.08, 3 * se),
            }
        )
    return comparisons


def analyze(store):
    blob = store.read("incoming/current.csv")
    current = read_window(blob)
    reference, validation, _ = split()
    report = Report([DataDriftPreset(columns=COLUMNS, drift_share=0.3)])
    result = report.run(current_data=current[COLUMNS], reference_data=reference[COLUMNS])
    details = result.dict()["metrics"]
    drift = next(m["value"] for m in details if m["metric_id"].startswith("DriftedColumnsCount"))
    snapshot = sha256(blob).hexdigest()
    store.write(f"windows/{snapshot}.csv", blob)
    store.write(f"reports/{snapshot}/evidently.json", result.json().encode())
    registry = Registry()
    registry.refresh(store)
    percent = allocation()
    groups = np.array([assignment(uid, percent) for uid in current.ID])
    x = transform(current[COLUMNS])
    base_x = transform(validation[COLUMNS])
    labels = current[TARGET].to_numpy(dtype=float)
    known = np.isfinite(labels)
    ref_y = validation[TARGET].to_numpy()
    variants = {}
    triggers = []
    if drift["share"] >= 0.30:
        triggers.append("data_drift")
    for v, model in registry.active.items():
        p = predict(model.engine, x)
        ref = predict(model.engine, base_x)
        mask = (groups == v) & known
        n = int(mask.sum())
        auc = drop = None
        base = float(roc_auc_score(ref_y, ref))
        if n >= 100 and np.unique(labels[mask]).size == 2:
            auc = float(roc_auc_score(labels[mask], p[mask]))
            drop = base - auc
            if drop >= 0.05:
                triggers.append("quality_" + v)
        variants[v] = {
            "version": model.version,
            "served_cohort": int((groups == v).sum()),
            "labeled": n,
            "auc": auc,
            "reference_auc": base,
            "auc_drop": drop,
        }
        if v == "A":
            bands = calibration_shift(ref_y, ref, labels[known], p[known])
    concept = any(b["detected"] for b in bands) if bands else None
    if concept:
        triggers.append("concept_drift")
    summary = {
        "snapshot": snapshot,
        "timestamp": int(time()),
        "rows": len(current),
        "labeled": int(known.sum()),
        "ab_percent": percent,
        "drift_share": float(drift["share"]),
        "shifted_columns": int(drift["count"]),
        "concept_drift": concept,
        "bands": bands,
        "variants": variants,
        "alerts": triggers,
    }
    store.save(f"reports/{snapshot}/summary.json", summary)
    store.save("reports/latest.json", summary)
    return summary
