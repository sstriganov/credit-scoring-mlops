import argparse
import json
import tempfile
from pathlib import Path
from time import time

import pandas as pd
from sklearn.metrics import roc_auc_score

from pipeline.data import split
from pipeline.monitor import analyze, read_window
from pipeline.train import train_model
from scoring.engine import Model, predict
from scoring.features import COLUMNS, TARGET, transform
from scoring.registry import Registry
from scoring.store import Store

PERIOD = 30 * 24 * 3600


def reasons(report, previous, now):
    if report["labeled"] < 100:
        return []
    causes = []
    if now - previous.get("trained_at", 0) >= PERIOD:
        causes.append("monthly")
    if previous.get("snapshot") != report["snapshot"]:
        if report["labeled"] >= 1000:
            causes.append("new_batch")
        causes += report["alerts"]
    return causes


def decide(store):
    report = store.json("reports/latest.json")
    previous = store.json("registry/last_training.json", {})
    return reasons(report, previous, int(time()))


def retrain(store):
    causes = decide(store)
    if not causes:
        return {"action": "skip"}
    report = store.json("reports/latest.json")
    digest = report["snapshot"]
    window = read_window(store.read(f"windows/{digest}.csv"))
    labeled = window.dropna(subset=[TARGET])[COLUMNS + [TARGET]].astype(int)
    train, val, _ = split()
    data = pd.concat([train, labeled], ignore_index=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        spec, quality = train_model(data, val, folder, "B")
        candidate = (folder / "B.onnx").read_bytes()
        Model(candidate, spec)
        baseline = Registry().bundled["A"]
        reference = float(
            roc_auc_score(val[TARGET], predict(baseline.engine, transform(val[COLUMNS])))
        )
        accepted = spec["auc"] >= max(0.72, reference - 0.01)
        summary = {
            "snapshot": digest,
            "trained_at": int(time()),
            "reasons": causes,
            "version": spec["version"],
            "rows": len(data),
            "reference_auc": reference,
            "candidate_auc": spec["auc"],
            "action": "publish_B" if accepted else "reject",
        }
        prefix = "registry/" + spec["sha256"]
        store.write(prefix + "/B.onnx", candidate)
        store.save(prefix + "/validation.json", quality)
        store.save(prefix + "/manifest.json", spec)
        if accepted:
            store.save("registry/current.json", spec)
        store.save("registry/last_training.json", summary)
        return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["monitor", "decide", "train", "rollback", "load"])
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    store = Store()
    if args.step == "load":
        if not args.csv:
            parser.error("Нужен параметр --csv")
        blob = args.csv.read_bytes()
        read_window(blob)
        store.write("incoming/current.csv", blob)
        return
    if args.step == "rollback":
        store.save("registry/current.json", {"bundled": True})
        return
    if args.step == "decide":
        causes = decide(store)
        print(json.dumps(causes))
        if not causes:
            raise SystemExit(99)
        return
    print(json.dumps((analyze if args.step == "monitor" else retrain)(store), indent=2))


if __name__ == "__main__":
    main()
