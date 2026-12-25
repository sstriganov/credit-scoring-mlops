import argparse
import json
import os
import platform
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import onnxruntime as rt
from threadpoolctl import threadpool_limits

from pipeline.data import split
from pipeline.network import load_native
from scoring.engine import predict, session
from scoring.features import COLUMNS, transform


def gpu_check(provider, batch, baseline):
    with tempfile.TemporaryDirectory() as tmp:
        engine = session("models/A.onnx", provider, Path(tmp) / "trace")
        actual = predict(engine, batch)
        trace = json.loads(Path(engine.end_profiling()).read_text(encoding="utf-8"))
    nodes = sorted(
        {item["name"] for item in trace if item.get("args", {}).get("provider") == provider}
    )
    if not nodes:
        raise RuntimeError("В профиле нет операций GPU")
    np.testing.assert_allclose(actual, baseline, atol=1e-4)
    return nodes


def measure(fn, data, size, workers, repeats):
    batches = [data[i : i + size] for i in range(0, len(data) - size + 1, size)]
    for i in range(30):
        fn(batches[i % len(batches)])

    def run(offset):
        latencies = []
        for i in range(repeats):
            batch = batches[(i + offset) % len(batches)]
            start = perf_counter_ns()
            fn(batch)
            latencies.append((perf_counter_ns() - start) / 1e6)
        return latencies

    with ThreadPoolExecutor(max_workers=workers) as pool:
        start = perf_counter_ns()
        times = np.concatenate(list(pool.map(run, range(workers))))
        seconds = (perf_counter_ns() - start) / 1e9
    return {
        "batch": size,
        "workers": workers,
        "calls": len(times),
        "p50_ms": round(float(np.median(times)), 5),
        "p95_ms": round(float(np.percentile(times, 95)), 5),
        "rows_per_sec": round(len(times) * size / seconds),
    }


def main(args):
    data = transform(split()[2][COLUMNS])
    native = load_native(Path("models/A.npz"))
    meta = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "cpu": os.getenv("CPU_NAME", platform.processor()),
        "runtime": rt.__version__,
        "numpy": np.__version__,
        "intra_threads": 1,
        "warmup": 30,
    }
    engines = {
        "cpu_fp32": session("models/A.onnx"),
        "cpu_int8": session("models/A.int8.onnx"),
    }
    if args.gpu:
        provider = {"dml": "DmlExecutionProvider", "cuda": "CUDAExecutionProvider"}[args.gpu]
        meta["gpu"] = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
            text=True,
        ).strip()
        meta["gpu_nodes"] = gpu_check(provider, data[:256], native(data[:256]))
        engines[f"{args.gpu}_fp32"] = session("models/A.onnx", provider)
    runners = {
        "numpy": native,
        **{
            k: lambda x, s=s: s.run(["probability"], {"features": x})[0].ravel()
            for k, s in engines.items()
        },
    }
    rows = []
    with threadpool_limits(limits=1):
        for name, fn in runners.items():
            for n in (1, 32, 512):
                for workers in [1, 4] if name.startswith("cpu") else [1]:
                    row = {
                        "engine": name,
                        **measure(fn, data, n, workers, args.repeats),
                    }
                    print(row)
                    rows.append(row)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps({"system": meta, "measurements": rows}, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpu", choices=["dml", "cuda"])
    parser.add_argument("--repeats", type=int, default=1500)
    parser.add_argument("--output", type=Path, default=Path("reports/benchmark.json"))
    main(parser.parse_args())
