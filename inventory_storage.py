import ctypes
import json
import os
from pathlib import Path
import subprocess
import tempfile


PACKED_ENTRY_BYTES = ctypes.sizeof(ctypes.c_uint64) + ctypes.sizeof(ctypes.c_uint8)

REQUESTS = [
    ("lookup", 10, 0),
    ("add", 10, 0),
    ("lookup", 10, 0),
    ("add", 10, 1),
    ("add", 2, 254),
    ("increase", 2, 1),
    ("add", 7, 42),
    ("add", 0, 9),
    ("increase", 2, 1),
    ("decrease", 10, 1),
    ("increase", 0, 3),
    ("remove", 0, 0),
    ("decrease", 7, 42),
    ("remove", 7, 0),
    ("add", 0, 9),
    ("remove", 10, 0),
    ("remove", 2, 0),
    ("remove", 0, 0),
]


class FixedInventory:
    def __init__(self):
        self.keys = (ctypes.c_uint64 * 3)()
        self.counts = (ctypes.c_uint8 * 3)()
        self.length = 0

    def apply(self, op, key, amount):
        keys = self.keys[: self.length]
        if op == "add":
            if key in keys:
                return "duplicate"
            if self.length == len(self.keys):
                return "full"
            if amount > 255:
                return "overflow"
            self.keys[self.length] = key
            self.counts[self.length] = amount
            self.length += 1
            return "added"
        if key not in keys:
            return "missing"
        index = keys.index(key)
        if op == "lookup":
            return str(self.counts[index])
        if op == "remove":
            self.length -= 1
            self.keys[index] = self.keys[self.length]
            self.counts[index] = self.counts[self.length]
            return "removed"
        count = self.counts[index] + {"increase": amount, "decrease": -amount}[op]
        if count < 0:
            return "underflow"
        if count > 255:
            return "overflow"
        self.counts[index] = count
        return "adjusted"

    def report(self):
        pairs = zip(self.keys[: self.length], self.counts[: self.length])
        return "".join(f" {key}:{count}" for key, count in sorted(pairs))


def compare(requests, reports):
    fixed = FixedInventory()
    slots = []
    high_water = 0
    for step, (request, line) in enumerate(zip(requests, reports, strict=True), 1):
        result = fixed.apply(*request)
        high_water = max(high_water, fixed.length)
        expected = f"{result} {high_water}{fixed.report()}"
        if line != expected:
            raise ValueError(f"step {step} {request}: expected {expected!r}, got {line!r}")
        slots.append(int(line.split()[1]))
    return {
        "map_bytes": [capacity * PACKED_ENTRY_BYTES for capacity in slots],
        "fixed_bytes": ctypes.sizeof(fixed.keys) + ctypes.sizeof(fixed.counts),
    }


def run():
    source = Path(os.environ["GILT_ROOT"]) / "examples/inventory.gilt"
    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / "inventory"
        build = subprocess.run(
            [os.environ["GILT_BIN"], "runtime", source, "--backend", "c", "--out", out],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        args = [str(field) for request in REQUESTS for field in request]
        replay = subprocess.run(
            [out / "program", str(len(REQUESTS)), *args],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        storage = compare(REQUESTS, replay.stdout.splitlines())
        manifest = json.loads(build.stdout)
        return {
            "protocol": "inventory-storage-v1",
            "source_sha256": manifest["source_sha256"],
            "compiler_sha256": manifest["compiler_sha256"],
            "requests": REQUESTS,
            "retained_entry_storage": storage,
        }


if __name__ == "__main__":
    print(json.dumps(run()))
