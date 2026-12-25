from pathlib import Path

from pipeline.data import split

if __name__ == "__main__":
    folder = Path("build/split")
    folder.mkdir(exist_ok=True, parents=True)
    for name, frame in zip(("train", "val", "test"), split()):
        frame.to_csv(folder / f"{name}.csv", index=False, lineterminator="\n")
