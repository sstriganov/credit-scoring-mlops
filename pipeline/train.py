import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from pipeline.convert import export
from pipeline.data import split
from pipeline.network import fit, save_native
from pipeline.validate import THRESHOLD, validate
from scoring.features import COLUMNS

ARCHITECTURES = {"A": ((96, 48), 42), "B": ((64, 32), 128)}


def train_model(train, evaluation, folder, variant):
    widths, seed = ARCHITECTURES[variant]
    net = fit(train, widths, seed)
    save_native(net, folder / f"{variant}.npz")
    serving = folder / f"{variant}.onnx"
    export(net, serving)
    result = validate(folder, variant, evaluation, net)
    digest = hashlib.sha256(serving.read_bytes()).hexdigest()
    spec = {
        "version": f"mlp-{variant.lower()}-{digest[:10]}",
        "sha256": digest,
        "widths": widths,
        "seed": seed,
        "epochs": net.n_iter_,
        "auc": result["fp32"]["auc"],
    }
    return spec, result


def build(folder, prepared=None):
    folder.mkdir(exist_ok=True, parents=True)
    train, val, test = (
        split()
        if not prepared
        else [pd.read_csv(prepared / f"{part}.csv") for part in ("train", "val", "test")]
    )
    manifest = {"threshold": THRESHOLD, "columns": COLUMNS, "models": {}}
    scores = {"rows": {"train": len(train), "validation": len(val), "test": len(test)}}
    for v in ARCHITECTURES:
        manifest["models"][v], scores[v] = train_model(train, test, folder, v)
    for name, data in [("manifest", manifest), ("quality", scores)]:
        (folder / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(scores, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("models"))
    parser.add_argument("--prepared", type=Path)
    args = parser.parse_args()
    build(args.out, args.prepared)
