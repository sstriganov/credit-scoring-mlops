import argparse
import json
import os
import tempfile
from pathlib import Path

from pipeline.data import split
from pipeline.jobs import retrain
from pipeline.monitor import analyze
from scoring.features import COLUMNS, TARGET
from scoring.registry import Registry
from scoring.store import Store


def demo(output, sample=False):
    if os.getenv("STORE_BUCKET"):
        raise RuntimeError("Демонстрация работает только локально")
    base = split()[0].sample(n=3000, random_state=17).copy()
    base.insert(0, "ID", ["case" + str(i) for i in range(len(base))])
    if sample:
        Path("build").mkdir(exist_ok=True)
        base.to_csv("build/example.csv", index=False, lineterminator="\n")
        return
    output.mkdir(exist_ok=True, parents=True)
    changed = base.copy()
    for col in COLUMNS[1:7]:
        changed[col] = (changed[col] + 2).clip(upper=8)
    changed[TARGET] = 1 - changed[TARGET]
    with tempfile.TemporaryDirectory() as temp:
        store = Store()
        store.root = Path(temp)
        for name, frame in [("control", base), ("shift", changed)]:
            store.write("incoming/current.csv", frame.to_csv(index=False).encode())
            summary = analyze(store)
            result = store.read(f"reports/{summary['snapshot']}/evidently.json")
            (output / f"evidently_{name}.json").write_bytes(result)
            summary.pop("timestamp")
            (output / f"{name}.json").write_text(json.dumps(summary, indent=2) + "\n")
            print(name, summary["drift_share"], summary["alerts"])
        store.write("incoming/current.csv", base.to_csv(index=False).encode())
        analyze(store)
        training = retrain(store)
        registry = Registry()
        registry.refresh(store)
        training["active_B"] = registry.active["B"].version
        training["second_call"] = retrain(store)["action"]
        training.pop("trained_at")
        (output / "retraining.json").write_text(json.dumps(training, indent=2) + "\n")
        print(training)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", action="store_true")
    demo(Path("reports"), parser.parse_args().sample)
