"""Authenticated full snapshots and chained changes of the document register."""

from pathlib import Path
import json, re
from model import pack, unpack, digest, now

root = Path("vault")
root.mkdir(exist_ok=True)


def files():
    return sorted(p.stem for p in root.glob("*.bin"))


def restore(name):
    chain = []
    expected = None
    while name:
        if not re.fullmatch("[0-9]{20}_[FI]", name):
            raise ValueError
        raw = (root / (name + ".bin")).read_bytes()
        if expected and digest(raw) != expected:
            raise ValueError
        part = unpack(raw)
        if part["name"] != name:
            raise ValueError
        chain.append(part)
        name, expected = part["parent"], part["hash"]
    state = {}
    for part in reversed(chain):
        for key in part["removed"]:
            state.pop(key)
        state.update(part["changed"])
        if checksum(state) != part["sum"]:
            raise ValueError
    return state


def checksum(state):
    return digest(json.dumps(state, sort_keys=True).encode())


def save(rows, increment):
    state = {x["id"]: x for x in rows}
    parent = files()[-1] if increment else None
    old = restore(parent)
    name = now().strftime("%Y%m%d%H%M%S%f") + ("_I" if increment else "_F")
    raw = pack(
        dict(
            name=name,
            parent=parent,
            hash=digest((root / (parent + ".bin")).read_bytes()) if parent else None,
            changed={k: v for k, v in state.items() if old.get(k) != v},
            removed=list(old.keys() - state.keys()),
            sum=checksum(state),
        )
    )
    path = root / (name + ".bin")
    path.with_suffix(".tmp").write_bytes(raw)
    path.with_suffix(".tmp").replace(path)
    return name
