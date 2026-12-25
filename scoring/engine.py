from hashlib import sha256
from pathlib import Path

import numpy as np
import onnxruntime as rt

from scoring.features import WIDTH


def session(model, provider="CPUExecutionProvider", profile=None):
    if provider not in rt.get_available_providers():
        raise RuntimeError(f"Недоступен {provider}")
    options = rt.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.execution_mode = rt.ExecutionMode.ORT_SEQUENTIAL
    if provider == "DmlExecutionProvider":
        options.enable_mem_pattern = False
    if profile:
        options.enable_profiling = True
        options.profile_file_prefix = str(profile)
    result = rt.InferenceSession(model, options, providers=[provider])
    if result.get_providers()[0] != provider:
        raise RuntimeError(f"Провайдер {provider} не запустился")
    return result


def predict(engine, batch):
    result = engine.run(["probability"], {"features": batch})[0].ravel()
    if len(result) != len(batch) or not np.all((result >= 0) & (result <= 1)):
        raise ValueError("Некорректный выход модели")
    return result


class Model:
    def __init__(self, path_or_bytes, spec):
        data = (
            path_or_bytes
            if isinstance(path_or_bytes, bytes)
            else Path(path_or_bytes).read_bytes()
        )
        if sha256(data).hexdigest() != spec["sha256"]:
            raise ValueError("Нарушена контрольная сумма модели")
        self.version = spec["version"]
        self.engine = session(data)
        predict(self.engine, np.zeros((1, WIDTH), dtype=np.float32))

    def score(self, features):
        return float(predict(self.engine, features)[0])
