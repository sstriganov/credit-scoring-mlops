import numpy as np
import pytest

from pipeline.data import split
from pipeline.jobs import PERIOD, reasons
from pipeline.monitor import analyze, calibration_shift, read_window
from scoring.features import TARGET
from scoring.store import Store


def test_conditional_drift():
    p = np.repeat([0.2, 0.6], 100)
    y = np.tile([0, 1], 100)
    assert not any(b["detected"] for b in calibration_shift(y, p, y, p))
    assert all(b["detected"] for b in calibration_shift(y, p, np.ones(200), p))


def test_causes():
    current = {"snapshot": "x", "labeled": 1200, "alerts": ["data_drift"]}
    previous = {"snapshot": "x", "trained_at": 1}
    assert reasons(current, previous, 5) == []
    assert reasons(current, previous, PERIOD + 1) == ["monthly"]
    current["snapshot"] = "y"
    assert reasons(current, previous, 5) == ["new_batch", "data_drift"]
    current["labeled"] = 0
    assert reasons(current, previous, PERIOD + 1) == []


def test_late_labels(tmp_path, monkeypatch):
    monkeypatch.delenv("STORE_BUCKET", raising=False)
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    frame = split()[1].head(200).drop(columns=[TARGET])
    frame["ID"] = range(200)
    store = Store()
    store.write("incoming/current.csv", frame.to_csv(index=False).encode())
    summary = analyze(store)
    assert summary["concept_drift"] is None
    assert summary["variants"]["A"]["auc"] is None
    assert summary["labeled"] == 0
    assert store.json("reports/latest.json") == summary
    frame["ID"] = "repeat"
    with pytest.raises(ValueError):
        read_window(frame.to_csv(index=False).encode())
