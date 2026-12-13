"""Run only on an empty demonstration installation."""

import os, secrets, base64, json
from datetime import date, timedelta
from pathlib import Path
import httpx


def sample():
    def ago(days):
        return str(date.today() - timedelta(days=days))

    for i in range(120):
        j = i - 1 if i % 5 == 4 else i
        age = 20 + i * 15
        raw = (f"INS-{j:06} | risk {j % 7} | ".encode() * 5000)[: (1 + i % 4) * 16000]
        if i % 5 == 4:
            raw = (f"INS-{j:06} | risk {j % 7} | ".encode() * 5000)[
                : (1 + j % 4) * 16000
            ]
        yield dict(
            name=f"file-{i:03}." + ["txt", "csv"][i % 2],
            policy="err" if i % 12 == 0 else f"INS-{i // 6:06}",
            department="" if i % 15 == 0 else ["Авто", "Жизнь", "Имущество"][i % 3],
            category=["Полис", "Убыток", "Расчёт"][i % 3],
            series="A",
            version=1 + i // 3 % 2,
            copy_type="резерв"
            if i % 10 == 4
            else "производная"
            if i % 10 == 9
            else "оригинал",
            limit=0 if i % 17 == 0 else 100000,
            paid=120000 if i % 11 == 0 else 0,
            created=ago(age),
            modified=ago(age),
            access=ago(age // 3 if i % 2 else 1),
            body=base64.b64encode(raw).decode(),
        )


def client():
    return httpx.Client(
        base_url=os.getenv("BASE_URL", "http://127.0.0.1:8000"),
        headers={"X-Eco": "1"},
        timeout=45,
    )


def post(c, path, body=None, expected=200):
    r = c.post("/" + path, json=body)
    assert r.status_code == expected, (path, r.status_code, r.text[:200])
    return r.json()


def state(c):
    r = c.get("/state")
    r.raise_for_status()
    return r.json()


def exercise():
    a, o, s, v = [client() for _ in range(4)]
    assert o.get("/state").status_code == 401
    post(a, "auth/login", dict(name="admin", pwd=os.environ["ADMIN_PASSWORD"]))
    assert not state(a)["rows"] and not state(a)["copies"], "Use a fresh demo database"
    pwd = secrets.token_urlsafe(16)
    Path("demo.secret").write_text(pwd)
    for c, role in [(o, "owner"), (s, "steward"), (v, "auditor")]:
        post(c, "auth/signup", dict(name=role, pwd=pwd))
        if c != o:
            post(a, "role?name=" + role + "&value=" + role)
    rows = list(sample())
    post(o, "import", rows)
    before = state(o)
    assert before["online"] and before["stats"]["n"] == 120
    assert before["stats"]["percent"]["duplicate"] == 20
    post(v, "import", rows[:1], 403)
    post(o, "role?name=owner&value=admin", expected=403)
    post(s, "rule?category=Полис&archive=10&retain=9", expected=422)
    post(o, "import", [dict(rows[0], created="2099-01-01")], 422)
    first = next(x for x in before["rows"] if x["name"] == "file-000.txt")
    assert post(o, "record/" + first["id"] + "/read") == rows[0]["body"]

    def path(x, op):
        return "record/" + x["id"] + "/" + op

    def approve(x, code=200):
        post(a, path(x, "approve?confirm=" + x["id"]), expected=code)

    post(o, path(first, "delete"))
    approve(first, 409)
    candidates = [
        x for x in before["rows"] if x["eligible"] and "duplicate" in x["flags"]
    ]
    target = candidates[0]
    post(s, path(target, "hold"))
    post(o, path(target, "delete"), expected=403)
    post(s, path(target, "hold"))
    full = post(a, "backup/full")
    for x in candidates:
        post(s, path(x, "verify"))
        post(o, path(x, "delete"))
        approve(x)
    after = state(o)
    inc = post(a, "backup/increment")
    assert inc["count"] == 120 - len(candidates)
    for snap in [full, inc, full]:
        restored = post(a, "backup/restore?confirm=true&name=" + snap["name"])
        assert restored == snap
    post(v, "backup/full", expected=403)
    assert state(v)["logs"]
    result = dict(
        before=before["stats"],
        after=after["stats"],
        removed=len(candidates),
        full=full,
        increment=inc,
    )
    Path("run-results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print("OK", len(candidates), before["stats"]["index"], after["stats"]["index"])


if __name__ == "__main__":
    exercise()
