import argparse
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen


def check(url):
    with urlopen(url + "/healthz", timeout=5) as response:
        assert response.read().strip() == b"ok"
    with urlopen(url + "/", timeout=5) as response:
        assert "Оценка заявки" in response.read().decode()
    request = Request(
        url + "/api/predict",
        Path("examples/request.json").read_bytes(),
        {"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=5) as response:
        data = json.load(response)
    assert data["variant"] in ["A", "B"] and data["model_version"].startswith("mlp-")
    assert 0 <= data["probability"] <= 1 and data["prediction"] == int(
        data["probability"] >= data["threshold"]
    )
    print("OK", data["model_version"], data["variant"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    args = parser.parse_args()
    for attempt in range(20):
        try:
            check(args.url.rstrip("/"))
            break
        except OSError:
            if attempt == 19:
                raise
            time.sleep(2)
