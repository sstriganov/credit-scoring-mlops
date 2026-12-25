import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from scoring.features import COLUMNS, TARGET


def check(frame, require_label=True):
    columns = COLUMNS + ([TARGET] if require_label else [])
    values = frame[columns].to_numpy(dtype=float)
    if len(frame) == 0 or not np.isfinite(values).all() or (values != np.trunc(values)).any():
        raise ValueError("Нужны целочисленные наблюдения без пропусков")
    low = [1] + [-2] * 6 + [-10000000] * 6 + [0] * 6
    high = [10000000] + [8] * 6 + [10000000] * 12
    if (values[:, :19] < low).any() or (values[:, :19] > high).any():
        raise ValueError("Значения вне диапазона")
    if require_label and not frame[TARGET].isin([0, 1]).all():
        raise ValueError("Ожидалась бинарная метка")


def split(path="data/credit.csv"):
    frame = pd.read_csv(path, usecols=COLUMNS + [TARGET])[COLUMNS + [TARGET]]
    check(frame)
    rest, test = train_test_split(frame, test_size=0.2, random_state=42, stratify=frame[TARGET])
    train, val = train_test_split(rest, test_size=0.125, random_state=42, stratify=rest[TARGET])
    return train, val, test
