import os
import secrets
import sys
from pathlib import Path


def prepare(root):
    (root / "runtime").mkdir(exist_ok=True)
    (root / "build").mkdir(exist_ok=True)
    path = root / ".env"
    if not path.exists():
        with path.open("x", encoding="ascii") as output:
            output.write("API_KEY=" + secrets.token_urlsafe(36) + "\n")
        path.chmod(0o600)
    if sys.platform == "linux":
        uid = os.getuid()
        if uid == 0:
            raise SystemExit("Запустите init_env.py от обычного пользователя без sudo")
        lines = path.read_text(encoding="utf-8").splitlines()
        existing = [line.split("=", 1)[1] for line in lines if line.startswith("SCORING_UID=")]
        if existing and existing[-1] != str(uid):
            raise SystemExit("SCORING_UID в .env отличается от UID текущего пользователя")
        if not existing:
            with path.open("a", encoding="utf-8") as output:
                output.write(f"\nSCORING_UID={uid}\n")


if __name__ == "__main__":
    prepare(Path(__file__).resolve().parents[1])
