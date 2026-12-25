import secrets
from pathlib import Path

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    (root / "runtime").mkdir(exist_ok=True)
    (root / "build").mkdir(exist_ok=True)
    path = root / ".env"
    if not path.exists():
        with path.open("x", encoding="ascii") as output:
            output.write("API_KEY=" + secrets.token_urlsafe(36) + "\n")
        path.chmod(0o600)
