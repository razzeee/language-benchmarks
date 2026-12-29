import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time


ROOT = Path(__file__).resolve().parent


def specialization_count(profile, expected):
    count = profile["measurements"]["counters"]["parse.specializations"]
    if count != expected:
        raise ValueError(f"expected {expected} specializations, got {count}")
    return count


def check_lookup(key, value, query, result):
    expected = (0, value) if query == key else (1, 0)
    if result != expected:
        raise ValueError(f"lookup({key}, {value}, {query}): expected {expected}, got {result}")


def check_library(path):
    library = ctypes.CDLL(str(path))
    word = ctypes.c_uint64
    pointer = ctypes.POINTER(word)
    for kind, key, value in [("item", 1, 0), ("part", 2, 300)]:
        lookup = getattr(library, f"gilt_v2_lookup_{kind}")
        lookup.argtypes = [pointer, ctypes.c_size_t, pointer, ctypes.c_size_t]
        lookup.restype = ctypes.c_int32
        for query in (1, 2):
            output = (word * 2)(99, 99)
            if lookup((word * 3)(key, value, query), 3, output, 2):
                raise ValueError(f"{kind} lookup rejected valid input")
            check_lookup(key, value, query, tuple(output))


def measure(compiler, source, expected, native):
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        path = work / "lookup.gilt"
        path.write_text(source)
        env = dict(os.environ, GILT_SPECIALIZATION_LIMIT="6")
        env.pop("PROOF_PROFILE", None)
        env.pop("GILT_PROFILE", None)

        def invoke(out, environment):
            args = (["runtime", path, "--emit", "sharedlib", "--out", out]
                    if native else ["samples", path, "--json"])
            start = time.perf_counter_ns()
            result = subprocess.run([compiler, *args], env=environment, capture_output=True,
                                    text=True, timeout=30, check=True)
            elapsed = time.perf_counter_ns() - start
            if native:
                check_library(out / "libprogram.so")
            elif json.loads(result.stdout)["tests_passed"] != 4:
                raise ValueError(result.stdout)
            return elapsed

        invoke(work / "profiled", dict(env, GILT_PROFILE=directory))
        profile, = work.glob("*.json")
        count = specialization_count(json.loads(profile.read_text()), expected)
        out = work / "timed"
        report = {"source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "specializations": count, "elapsed_ns": invoke(out, env)}
        if native:
            report["artifact_bytes"] = (out / "libprogram.so").stat().st_size
        return report


def run():
    compiler = Path(os.environ["GILT_BIN"]).resolve()
    generic = Path(os.environ["GILT_ROOT"]) / "examples/inventory-lookup.gilt"
    concrete = (ROOT / "inventory_concrete.gilt").read_text()
    declarations, _ = concrete.split("test item {")
    types = (ROOT / "inventory_types.gilt").read_text()
    return {
        "protocol": "inventory-specialization-v1",
        "compiler_sha256": hashlib.sha256(compiler.read_bytes()).hexdigest(),
        "samples": {
            "generic": measure(compiler, generic.read_text(), 6, False),
            "concrete": measure(compiler, concrete, 0, False),
        },
        "native_sharedlib": {
            "generic_types": measure(compiler, types, 4, True),
            "concrete": measure(compiler, declarations, 0, True),
        },
    }


if __name__ == "__main__":
    print(json.dumps(run()))
