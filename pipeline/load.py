import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import httpx
import numpy as np
from sklearn.metrics import roc_auc_score

from pipeline.data import split
from scoring.engine import predict
from scoring.features import COLUMNS, TARGET, transform
from scoring.registry import Registry, allocation, assignment


def run(url):
    frame = split()[2]
    raw = frame[COLUMNS].to_numpy(dtype=int)
    labels = frame[TARGET].to_numpy()
    keys = [f"sample-{i}" for i in frame.index]
    payloads = [
        {
            "client_id": key,
            "limit_bal": row[0],
            "status": row[1:7],
            "bill": row[7:13],
            "paid": row[13:],
        }
        for key, row in zip(keys, raw.tolist())
    ]
    registry = Registry()
    percent = allocation()
    control = {v: predict(m.engine, transform(raw)) for v, m in registry.active.items()}
    latencies = []
    headers = {"X-API-Key": os.getenv("API_KEY", "")}
    with httpx.Client(base_url=url, headers=headers, timeout=10, trust_env=False) as client:

        def score(i):
            started = perf_counter()
            response = client.post("/api/predict", json=payloads[i])
            elapsed = (perf_counter() - started) * 1000
            response.raise_for_status()
            data = response.json()
            v = assignment(keys[i], percent)
            p = data["probability"]
            if data["variant"] != v or abs(p - control[v][i]) > 1e-5:
                raise RuntimeError("Неверная маршрутизация или другая версия модели")
            return elapsed, v, p

        for i in range(20):
            score(i)
        for threads in [1, 8]:
            count = 1000 if threads == 1 else len(frame)
            with ThreadPoolExecutor(max_workers=threads) as pool:
                start = perf_counter()
                results = list(pool.map(score, range(count)))
                duration = perf_counter() - start
            elapsed = [r[0] for r in results]
            latencies.append(
                {
                    "threads": threads,
                    "calls": count,
                    "rps": round(count / duration, 2),
                    "p50_ms": round(float(np.median(elapsed)), 3),
                    "p95_ms": round(float(np.percentile(elapsed, 95)), 3),
                }
            )
    cohorts = {}
    for v in "AB":
        indices = [i for i, r in enumerate(results) if r[1] == v]
        if len(set(labels[indices])) < 2:
            continue
        p = [results[i][2] for i in indices]
        cohorts[v] = {"size": len(indices), "auc": float(roc_auc_score(labels[indices], p))}
    return {
        "warmup": 20,
        "http": latencies,
        "ab_percent": percent,
        "test_cohorts": cohorts,
        "disagreements": int(
            np.sum((control["A"] >= registry.threshold) != (control["B"] >= registry.threshold))
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    result = json.dumps(run(parser.parse_args().url), indent=2)
    Path("reports/http.json").write_text(result + "\n")
    print(result)
