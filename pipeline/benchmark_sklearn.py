import argparse
import json
import os
import platform
from pathlib import Path

import numpy as np
import onnxruntime as rt
import sklearn
from threadpoolctl import threadpool_limits

from pipeline.benchmark import measure
from pipeline.data import split
from pipeline.network import fit
from scoring.engine import Model
from scoring.features import COLUMNS, transform


def verify_weights(net, path):
    with np.load(path, allow_pickle=False) as arrays:
        if len(arrays.files) != 2 * len(net.coefs_):
            raise ValueError("Разное число слоёв в сети и в файле весов")
        for i, (w, b) in enumerate(zip(net.coefs_, net.intercepts_, strict=True)):
            for name, actual in [(f"w{i}", w), (f"b{i}", b)]:
                saved = arrays[name]
                if saved.shape != actual.shape or saved.dtype != actual.dtype:
                    raise ValueError(f"Форма или тип массива {name} не совпадают")
                if saved.tobytes() != actual.tobytes():
                    raise ValueError(f"После обучения веса {name} отличаются от {path}")


def benchmark(repeats):
    manifest = json.loads(Path("models/manifest.json").read_text(encoding="utf-8"))
    spec = manifest["models"]["A"]
    train, _, test = split()
    net = fit(train, tuple(spec["widths"]), spec["seed"])
    verify_weights(net, "models/A.npz")
    engine = Model("models/A.onnx", spec).engine
    data = transform(test[COLUMNS])

    def sklearn_predict(x):
        return net.predict_proba(x)[:, 1]

    def onnx_predict(x):
        return engine.run(["probability"], {"features": x})[0].ravel()

    rows = []
    with threadpool_limits(limits=1):
        reference = sklearn_predict(data)
        converted = onnx_predict(data)
        np.testing.assert_allclose(converted, reference, atol=1e-5, rtol=0)
        threshold = manifest["threshold"]
        changes = np.count_nonzero((converted >= threshold) != (reference >= threshold))
        for size in (1, 32, 512):
            for workers in (1, 4):
                for name, fn in [("sklearn", sklearn_predict), ("cpu_fp32", onnx_predict)]:
                    rows.append({"engine": name, **measure(fn, data, size, workers, repeats)})
    return {
        "system": {
            "platform": platform.platform(),
            "cpu": os.getenv("CPU_NAME", platform.processor()),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "sklearn": sklearn.__version__,
            "runtime": rt.__version__,
            "provider": engine.get_providers()[0],
            "intra_threads": 1,
            "warmup": 30,
        },
        "validation": {
            "version": spec["version"],
            "seed": spec["seed"],
            "weights_identical": True,
            "test_rows": len(data),
            "max_error": float(np.max(np.abs(converted - reference))),
            "threshold": threshold,
            "changed": int(changes),
        },
        "measurements": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=1500)
    parser.add_argument("--output", type=Path, default=Path("reports/sklearn_cpu.json"))
    args = parser.parse_args()
    result = json.dumps(benchmark(args.repeats), indent=2)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(result + "\n", encoding="utf-8")
    print(result)
