import numpy as np

COLUMNS = [
    "LIMIT_BAL",
    "PAY_0",
    "PAY_2",
    "PAY_3",
    "PAY_4",
    "PAY_5",
    "PAY_6",
    *(f"BILL_AMT{i}" for i in range(1, 7)),
    *(f"PAY_AMT{i}" for i in range(1, 7)),
]
TARGET = "default.payment.next.month"
WIDTH = 26


def transform(raw):
    x = np.asarray(raw, dtype=np.float32).reshape(-1, len(COLUMNS))
    limit, status, bill, paid = x[:, :1], x[:, 1:7], x[:, 7:13], x[:, 13:]
    utilization = (bill / limit).clip(-1, 3)
    return np.column_stack(
        [
            np.log(limit / 100000),
            status / 2,
            utilization,
            np.log1p(paid / 1000),
            (status > 0).mean(axis=1),
            (status >= 2).mean(axis=1),
            status.max(axis=1) / 2,
            utilization.mean(axis=1),
            utilization[:, 0] - utilization[:, -1],
            (paid == 0).mean(axis=1),
            (paid / (np.abs(bill) + 1000)).clip(0, 2).mean(axis=1),
        ]
    ).astype(np.float32)
