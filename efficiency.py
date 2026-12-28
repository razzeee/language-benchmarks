import math
import os
import statistics
import subprocess
from pathlib import Path

COUNTER_ERRORS = (OSError, ValueError, subprocess.TimeoutExpired)


def packages(root=Path("/sys/class/powercap")):
    if os.getenv("SPLIT_ENERGY", "0") == "0":
        return {}
    if os.getenv("SPLIT_ENERGY") != "1":
        raise ValueError("SPLIT_ENERGY must be 0 or 1")
    if os.getenv("SPLIT_ENERGY_READER", "direct") not in ("direct", "sudo-cat"):
        raise ValueError("SPLIT_ENERGY_READER must be direct or sudo-cat")
    zones = {}
    for zone in sorted(root.glob("intel-rapl:*")):
        if not zone.name.removeprefix("intel-rapl:").isdecimal():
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
    if os.getenv("SPLIT_ENERGY") != "1":
        raise PermissionError("package energy collection disabled")
    readings = {}
    for name, (path, maximum) in zones.items():
        if os.getenv("SPLIT_ENERGY_READER") == "sudo-cat":
            if (path.parent.parent != Path("/sys/class/powercap")
                    or not path.parent.name.startswith("intel-rapl:")
                    or not path.parent.name.removeprefix("intel-rapl:").isdecimal()
                    or path.name != "energy_uj"):
                raise ValueError("expected a Linux package energy counter")
            result = subprocess.run(
                ["/usr/bin/sudo", "-n", "--", "/usr/bin/cat", str(path)],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=5,
            )
            if result.returncode:
                raise PermissionError(f"administrator approval required to read {path}")
            value = int(result.stdout)
        else:
            value = int(path.read_text())
        if not 0 <= value <= maximum:
            raise ValueError(f"invalid energy reading: {name}")
        readings[name] = value
    return readings


def joules(zones, before, after, elapsed_ns, max_watts):
    if not zones or before.keys() != zones.keys() or after.keys() != zones.keys():
        raise ValueError("missing or changed package counters")
    if elapsed_ns <= 0 or max_watts <= 0:
        raise ValueError("invalid interval or power bound")
    bound_nj = elapsed_ns * max_watts
    total = 0
    for name, (_, maximum) in zones.items():
        if bound_nj >= maximum * 1000:
            raise ValueError(f"ambiguous counter interval: {name}")
        delta = after[name] - before[name]
        if delta < 0:
            delta += maximum
        if delta <= 0:
            raise ValueError(f"no measurable energy change: {name}")
        if delta * 1000 > bound_nj:
            raise ValueError(f"energy exceeds package power bound: {name}")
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
    return paired_ratio(*times)


def paired_ratio(target, reference):
    ratios = sorted(a / b for a, b in zip(target, reference, strict=True))
    n = len(ratios)
    tail = 0
    interval = None
    for i in range(n // 2):
        tail += math.comb(n, i)
        if 40 * tail > 2**n:
            break
        interval = (ratios[i], ratios[-1 - i])
    return statistics.median(ratios), interval
