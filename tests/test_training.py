from pathlib import Path

import numpy as np
import pytest

from pipeline.data import check, split
from pipeline.validate import validate
from scoring.features import COLUMNS, TARGET, WIDTH, transform


def test_split():
    train, val, test = split()
    assert [len(train), len(val), len(test)] == [21000, 3000, 6000]
    assert len(set(train.index) | set(val.index) | set(test.index)) == 30000
    assert all(abs(x[TARGET].mean() - 0.2212) < 0.001 for x in (train, val, test))


@pytest.mark.parametrize("field,value", [("LIMIT_BAL", 0), ("PAY_2", 12), (TARGET, 2)])
def test_bad_source(field, value):
    frame = split()[0].head(100).copy()
    frame[field] = value
    with pytest.raises(ValueError):
        check(frame)


def test_features():
    raw = split()[0][COLUMNS].head(10)
    x = transform(raw)
    assert np.isfinite(x).all() and x.shape == (10, WIDTH)
    np.testing.assert_array_equal(x[:1], transform(raw.iloc[0]))


@pytest.mark.parametrize("variant", ["A", "B"])
def test_conversion(variant):
    report = validate(Path("models"), variant, split()[2])
    assert report["fp32"]["changed"] == 0
    assert report["int8"]["bytes"] < 0.6 * report["fp32"]["bytes"]
