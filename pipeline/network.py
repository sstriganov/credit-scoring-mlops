import numpy as np
from sklearn.neural_network import MLPClassifier
from threadpoolctl import threadpool_limits

from scoring.features import COLUMNS, TARGET, transform


def fit(train, widths, seed):
    net = MLPClassifier(
        hidden_layer_sizes=widths,
        random_state=seed,
        batch_size=256,
        learning_rate_init=0.002,
        max_iter=100,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=10,
        alpha=0.03,
    )
    with threadpool_limits(limits=1):
        net.fit(transform(train[COLUMNS]), train[TARGET].to_numpy())
    return net


def save_native(net, path):
    layers = {}
    for i, (w, b) in enumerate(zip(net.coefs_, net.intercepts_)):
        layers[f"w{i}"] = w
        layers[f"b{i}"] = b
    np.savez(path, **layers)


def load_native(path):
    with np.load(path, allow_pickle=False) as arrays:
        layers = [(arrays[f"w{i}"], arrays[f"b{i}"]) for i in range(len(arrays.files) // 2)]

    def forward(x):
        for w, b in layers[:-1]:
            x = np.maximum(0, x @ w + b)
        w, b = layers[-1]
        logits = (x @ w + b).clip(-80, 80)
        return (1 / (1 + np.exp(-logits))).ravel()

    return forward
