import os
import sys

import pytest

from scripts.init_env import prepare


def test_local_owner_and_key(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(os, "getuid", lambda: 1015, raising=False)
    prepare(tmp_path)
    settings = tmp_path / ".env"
    initial = settings.read_text()
    assert initial.startswith("API_KEY=")
    assert "SCORING_UID=1015" in initial
    prepare(tmp_path)
    assert settings.read_text() == initial


def test_existing_key_is_preserved(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(os, "getuid", lambda: 1002, raising=False)
    settings = tmp_path / ".env"
    settings.write_text("API_KEY=existing")
    prepare(tmp_path)
    assert settings.read_text().splitlines() == ["API_KEY=existing", "SCORING_UID=1002"]


def test_uid_mismatch(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(os, "getuid", lambda: 1015, raising=False)
    (tmp_path / ".env").write_text("SCORING_UID=1016\n")
    with pytest.raises(SystemExit, match="SCORING_UID"):
        prepare(tmp_path)
