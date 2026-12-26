import math
import os
import statistics
from pathlib import Path


def packages(root=Path("/sys/class/powercap")):
    if os.getenv("SPLIT_ENERGY", "0") == "0":
        return {}
    if os.getenv("SPLIT_ENERGY") != "1":
        raise ValueError("SPLIT_ENERGY must be 0 or 1")
    zones = {}
    for zone in sorted(root.glob("intel-rapl:*")):
        if zone.name.count(":") != 1:
            continue
        name = (zone / "name").read_text().strip()
        if name.startswith("package-"):
            maximum = int((zone / "max_energy_range_uj").read_text())
            if maximum <= 0 or name in zones:
                raise ValueError(f"invalid package counter: {name}")
            zones[name] = (zone / "energy_uj", maximum)
    if not zones:
        raise RuntimeError("no Linux powercap package counters")
    return zones


def counters(zones):
    readings = {}
    for name, (path, maximum) in zones.items():
        value = int(path.read_text())
        if not 0 <= value <= maximum:
            raise ValueError(f"invalid energy reading: {name}")
        readings[name] = value
    return readings


def joules(zones, before, after):
    total = 0
    for name, (_, maximum) in zones.items():
        delta = after[name] - before[name]
        if delta < 0:
            delta += maximum
        if delta <= 0:
            raise ValueError(f"no measurable energy change: {name}")
        total += delta
    return total / 1e6


def paired_times(group, target, reference):
    rows = group["rows"]
    n = group["rounds"]
    if (
        n < 1
        or len(group["order"]) != n + group["warmups"]
        or any(sorted(order) != sorted(rows) for order in group["order"])
    ):
        raise ValueError("invalid round order")
    times = []
    for name in (target, reference):
        row = rows[name]
        values = [sample["execute"]["ms"] for sample in row["samples"]]
        if (
            row["status"] != "matched"
            or len(values) != n
            or any(not math.isfinite(x) or x <= 0 for x in values)
        ):
            raise ValueError("invalid paired observations")
        times.append(values)
    ratios = sorted(a / b for a, b in zip(*times, strict=True))
    tail = 0
    interval = None
    for i in range(n // 2):
        tail += math.comb(n, i)
        if 40 * tail > 2**n:
            break
        interval = (ratios[i], ratios[-1 - i])
    return statistics.median(ratios), interval
