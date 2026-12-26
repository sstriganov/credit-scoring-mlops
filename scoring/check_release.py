from scoring.registry import Registry
from scoring.store import Store


def verify():
    store = Store()
    report = store.json("reports/latest.json")
    training = store.json("registry/last_training.json")
    assert report["snapshot"] == training["snapshot"]
    assert report["rows"] == report["labeled"] == 3000
    assert training["action"] == "publish_B"
    registry = Registry()
    registry.refresh(store)
    assert registry.active["B"].version == training["version"]
    assert registry.active["B"].version != registry.bundled["B"].version
    print("API loaded", registry.active["B"].version, "from the Airflow run")


if __name__ == "__main__":
    verify()
