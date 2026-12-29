import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter_ns


CASES = [
    ((0, 17, 42, 91, 8, 0, 0), b"\x08\x5b\x63"),
    ((1, 255, 1, 0, 255, 0, 0), b"\x01\xff\x00"),
    ((0, 17, 42, 91, 8, 2, 0), b"\x08\x5b\x63\x00\x00"),
    ((1, 17, 42, 91, 8, 3, 0), b"\x2a\x11\x3b\x00\x00\x00"),
    ((0, 17, 42, 91, 8, 3, 0), b"\x08\x5b\x63\x00"),
    ((1, 17, 42, 91, 8, 9, 0), b"\x2a\x11\x3b\x00"),
    ((0, 17, 42, 91, 8, 2, 1), b""),
    ((0, 17, 42, 91, 256, 0, 0), None),
]


COUNTERS = (
    "allocations", "copies", "copied_bytes", "peak_bytes",
    "live_at_output_bytes", "retained_bytes",
)


CURRENT = "packet-storage-v2"
DIAGNOSTICS = {
    "packet-storage-v1": b"gilt: index out of range\n",
    CURRENT: b"gilt: invalid byte 256 at offset 172\n",
}


def replay(command, profile=False, protocol=CURRENT):
    rows = []
    for args, reply in CASES:
        run = subprocess.run([*command, *map(str, args)], capture_output=True, timeout=5)
        stderr = run.stderr
        if profile:
            stderr, marker, counts = stderr.rpartition(b"profile ")
            if not marker:
                raise ValueError(f"{command[0]} {args}: missing profile")
            rows.append(dict(zip(COUNTERS, map(int, counts.split()), strict=True)))
        expected = (2, b"", DIAGNOSTICS[protocol]) if reply is None else (0, reply, b"")
        for field, actual, wanted in zip(
            ("status", "stdout", "stderr"), (run.returncode, run.stdout, stderr), expected
        ):
            if actual != wanted:
                raise ValueError(f"{command[0]} {args}: {field} expected {wanted!r}, got {actual!r}")
    return rows


def compare(readers, profiles, protocol=CURRENT):
    for command in readers.values():
        replay(command, protocol=protocol)
    packets = [args for args, _ in CASES]
    digest = sha256(json.dumps(packets, separators=(",", ":")).encode()).hexdigest()
    report = {"packets": packets}
    for name in readers:
        report[name] = {
            "workload_sha256": digest,
            "profile": replay(profiles[name], profile=True, protocol=protocol),
            "elapsed_ns": [],
        }
    for order in (readers, reversed(readers)):
        for name in order:
            start = perf_counter_ns()
            replay(readers[name], protocol=protocol)
            report[name]["elapsed_ns"].append(perf_counter_ns() - start)
    return report


def run(protocol=CURRENT):
    root = Path(__file__).parent
    source = Path(os.environ["GILT_ROOT"]) / "examples/packet_reuse.gilt"
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        build = subprocess.run(
            [os.environ["GILT_BIN"], "runtime", source, "--backend", "c", "--out", base / "out"],
            check=True, capture_output=True, timeout=30,
        )
        manifest = json.loads(build.stdout)
        readers, profiles = {}, {}
        sources = {"copy": root / "packet_copy.c", "reuse": base / "out/program.c"}
        profiler = root / "packet_profile.c"
        for name, path in sources.items():
            readers[name] = [base / name]
            profiles[name] = [base / f"{name}-profile"]
            compile_reader = ["gcc", "-O2", "-fno-builtin", path]
            if name == "copy" and protocol == "packet-storage-v1":
                compile_reader.append("-DPACKET_STORAGE_V1")
            subprocess.run([*compile_reader, "-o", *readers[name]], check=True, timeout=30)
            subprocess.run([
                *compile_reader, profiler,
                "-Wl,--wrap=calloc,--wrap=free,--wrap=memcpy,--wrap=fputc",
                "-o", *profiles[name],
            ], check=True, timeout=30)
        report = compare(readers, profiles, protocol)
        return {
            "protocol": protocol,
            "compiler": manifest["compiler"],
            "compiler_sha256": manifest["compiler_sha256"],
            "source_sha256": manifest["source_sha256"],
            "gcc": subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0],
            "c_sha256": {
                name: sha256(path.read_bytes()).hexdigest()
                for name, path in {**sources, "profile": profiler}.items()
            },
            **report,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--protocol", choices=DIAGNOSTICS, default=CURRENT)
    print(json.dumps(run(parser.parse_args().protocol), indent=2))
