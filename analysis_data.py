from datetime import date
from collections import Counter
import base64, zlib, re


def assess(rows, rules, dark=90, price=3.0, energy=0.02, budget=10):
    today = date.today()
    seen = set()
    latest = {}
    for x in rows:
        key = (x["owner"], x["policy"], x["category"], x["series"])
        latest[key] = max(latest.get(key, 0), x["version"])
    groups = {k: Counter() for k in ("kind", "category", "department")}
    count = Counter()
    ages = []
    total = compressed = waste = release = idle_bytes = redundant_bytes = 0
    for x in sorted(rows, key=lambda r: (r["created"], r["id"])):
        raw = base64.b64decode(x["body"])
        size = len(raw)
        total += size
        compressed += len(zlib.compress(raw))
        for k, g in groups.items():
            g[x[k] or "Без отдела"] += size
        age = (today - date.fromisoformat(x["created"])).days
        ages.append(age)
        idle = (today - date.fromisoformat(x["access"])).days
        expired = age >= rules[x["category"]][1]
        duplicate = x["sha"] in seen
        seen.add(x["sha"])
        old = x["version"] < latest[x["owner"], x["policy"], x["category"], x["series"]]
        copy = x["copy_type"] != "оригинал"
        missing = not (x["department"] and x["policy"])
        invalid = not re.fullmatch(r"INS-\d{6}", x["policy"])
        conflict = x["paid"] > x["limit"]
        anomaly = x["limit"] > 100_000_000 or x["limit"] == 0
        flags = dict(
            duplicate=duplicate,
            old=old,
            backup=x["copy_type"] == "резерв",
            derived=x["copy_type"] == "производная",
            dark=idle >= dark,
            expired=expired,
            missing=missing,
            invalid=invalid,
            conflict=conflict,
            anomaly=anomaly,
        )
        count.update(flags)
        redundant = duplicate or old or copy
        if redundant:
            redundant_bytes += size
        if idle >= dark:
            idle_bytes += size
        if redundant or idle >= dark:
            waste += size
        eligible = expired and not x["hold"]
        action = (
            "Проверить срок"
            if eligible
            else ("Архив" if idle >= dark and not x["archived"] else "Оставить")
        )
        if eligible:
            release += size
        if x["hold"]:
            action = "Спор • хранить"
        if missing or invalid or conflict or anomaly:
            action += " · исправить"
        x.update(
            size=size,
            age=age,
            flags=[k for k, v in flags.items() if v],
            action=action,
            eligible=eligible,
            risk=sum(flags.values()),
        )
    n = len(rows) or 1
    ratios = {k: v / n for k, v in count.items()}

    def mean(*keys):
        return sum(ratios.get(k, 0) for k in keys) / len(keys)

    pressure = min(1, total / (budget * 1048576))
    excess = (
        ratios.get("duplicate", 0)
        + ratios.get("backup", 0)
        + ratios.get("derived", 0)
        + ratios.get("old", 0)
    ) / 3
    stale = mean("dark", "expired")
    quality = mean("missing", "invalid", "conflict", "anomaly")
    index = 100 * (1 - 0.1 * pressure - 0.25 * excess - 0.30 * stale - 0.35 * quality)

    def impact(b):
        return dict(bytes=b, rub=b * price / 1e9, kwh=b * energy / 1e9)

    return dict(
        index=round(index, 3) if rows else None,
        n=len(rows),
        groups=groups,
        percent={k: round(v * 100, 3) for k, v in ratios.items()},
        average=sum(ages) / n,
        maximum=max(ages, default=0),
        compression=total / compressed if compressed else 0,
        total=impact(total),
        waste=impact(waste),
        release=impact(release),
        idle=impact(idle_bytes),
        redundant=impact(redundant_bytes),
        components=[pressure, excess, stale, quality],
    )
