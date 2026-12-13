import os
from cryptography.fernet import Fernet, InvalidToken
import pytest

os.environ.setdefault("KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://localhost/test")
import backup
from analysis_data import assess
from experiment import sample


def test_chain(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "root", tmp_path)
    full = backup.save([dict(id="a"), dict(id="b")], False)
    inc = backup.save([dict(id="a", v=2), dict(id="c")], True)
    assert backup.restore(inc) == {"a": dict(id="a", v=2), "c": dict(id="c")}
    p = tmp_path / (full + ".bin")
    p.write_bytes(p.read_bytes()[:-10])
    with pytest.raises(ValueError):
        backup.restore(inc)
    with pytest.raises(InvalidToken):
        backup.restore(full)


def test_empty():
    assert assess([], {})["index"] is None


def test_hold_and_overlap():
    x = dict(
        next(sample()),
        id="a",
        owner="test",
        kind="txt",
        sha="same",
        hold=True,
        archived=False,
    )
    y = dict(x, id="b", hold=False)
    result = assess([x, y], {"Полис": [1, 20]}, dark=1)
    assert result["release"]["bytes"] == 16000
    assert result["waste"]["bytes"] == 32000
    assert result["percent"]["duplicate"] == 50
    assert x["action"].startswith("Спор")
