from prometheus_client import Counter, Gauge, Histogram

REQUESTS = Counter("scoring_requests_total", "Requests to predict", ["status"])
DURATION = Histogram(
    "scoring_request_duration_seconds",
    "Prediction latency",
    buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
DECISIONS = Counter(
    "scoring_predictions_total",
    "Served predictions",
    ["variant", "version", "decision"],
)
PROBABILITY = Histogram(
    "scoring_probability",
    "Estimated probability",
    ["variant"],
    buckets=tuple(i / 20 for i in range(21)),
)
DISAGREEMENTS = Counter("scoring_shadow_disagreements_total", "Shadow class differs")
DRIFT = Gauge("scoring_drift_share", "Share of shifted input columns")
CONCEPT = Gauge("scoring_concept_drift", "Calibration shift within risk bands")
TIME = Gauge("scoring_monitor_timestamp_seconds", "Last monitoring run")
AUC = Gauge("scoring_auc", "Measured ROC AUC", ["variant"])
DROP = Gauge("scoring_auc_drop", "Reference minus measured ROC AUC", ["variant"])
LABELED = Gauge("scoring_labeled_rows", "Number of labeled predictions", ["variant"])


def update(report):
    DRIFT.set(report["drift_share"])
    CONCEPT.set(float("nan") if report["concept_drift"] is None else int(report["concept_drift"]))
    for v in "AB":
        stats = report["variants"][v]
        LABELED.labels(v).set(stats["labeled"])
        for gauge, key in [(AUC, "auc"), (DROP, "auc_drop")]:
            gauge.labels(v).set(stats[key] if stats[key] is not None else float("nan"))
    TIME.set(report["timestamp"])
