import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from workloads import digest


SHAPES = ("independent", "chain", "fan-out")
SIZES = (10, 100, 1000, 5000)


def oracle(size, seed):
    inputs, answers = bytearray(), bytearray()
    for index in range(size):
        for x in (0, 1, 255):
            inputs.extend(f"{index} {x}\n".encode())
            answers.extend(f"{x + seed + index}\n".encode())
    return bytes(inputs), bytes(answers)


def generate(shape, size, seed):
    if shape not in SHAPES or size not in SIZES or not 0 <= seed < 2**32:
        raise ValueError((shape, size, seed))
    functions, edges = [], []
    for i in range(size):
        body = f"x + {seed + i}"
        if i and shape != "independent":
            callee = i - 1 if shape == "chain" else 0
            edges.append([i, callee])
            body = f"f{callee}(x) + {i - callee}"
        functions.append(
            f"fn f{i}(x: u64) -> u64 requires x <= 255; "
            f"ensures result == x + {seed + i}; {{ {body} }}\n"
        )
    source = "".join(functions).encode()
    inputs, expected = oracle(size, seed)
    return source, inputs, expected, {
        "shape": shape, "seed": seed, "functions": len(functions), "edges": edges,
        "source_bytes": len(source), "source_sha256": digest(source),
        "input_sha256": digest(inputs), "expected_sha256": digest(expected),
    }


def contracts(functions):
    return json.dumps(dict(schema_version=1, semantics="proof-pure-unsigned-v2",
                           functions=functions)).encode()


def graph_contracts(size, seed):
    return contracts({
        f"f{i}": dict(parameters=[["x", "u64"]], returns="u64", requires=["(x <= 255)"],
                      ensures=[f"(result == (x + {seed + i}))"]) for i in range(size)})


def scalar_contracts():
    return contracts({
        name: dict(parameters=[["x", "u8"]], returns="u8", requires=[], ensures=[post])
        for name, post in (("choose", "(result <= 10)"), ("identity", "(result == x)"))})


def check_proof(proof, source, trusted):
    if (proof["source_sha256"] != digest(source) or proof["baseline_sha256"] != digest(trusted)
            or proof["proof_mode"] != "inline" or proof["diagnostics"] or proof["status"] != "passed"
            or sorted(f["name"] for f in proof["functions"]) != sorted(json.loads(trusted)["functions"])
            or any(f["status"] != "verified" for f in proof["functions"])):
        raise ValueError("incomplete source proof")


def execute(root, compiler, source, inputs, trusted, timeout):
    program = root / "policy.gilt"
    baseline = root / "contracts.json"
    out = root / "native"
    program.write_bytes(source)
    baseline.write_bytes(trusted)
    build = subprocess.run([compiler, "build", program, "--baseline", baseline,
                            "--backend", "c", "--out", out],
                           check=True, capture_output=True, timeout=timeout)
    check_proof(json.loads(build.stdout)["source_proof"], source, trusted)
    return subprocess.run([out / "program"], input=inputs, check=True,
                          capture_output=True, timeout=timeout).stdout


def check(sizes, seed, compiler="gilt", timeout=60):
    for size in sizes:
        for shape in SHAPES:
            row = {"requested_functions": size, "functions": None, "shape": shape, "seed": seed}
            try:
                source, inputs, expected, identity = generate(shape, size, seed)
            except ValueError as error:
                yield dict(row, status="unsupported", error=f"unsupported corpus: {error}")
                continue
            row.update(identity)
            if not shutil.which(compiler):
                yield dict(row, status="unsupported", error=f"missing compiler: {compiler}")
                continue
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    trusted = graph_contracts(size, seed)
                    row["baseline_sha256"] = digest(trusted)
                    output = execute(Path(tmp), compiler, source, inputs, trusted, timeout)
                row["output_sha256"] = digest(output)
                if output != expected:
                    raise ValueError("executable output differs from oracle")
                row["status"] = "matched"
            except subprocess.CalledProcessError as error:
                detail = (error.stderr + error.stdout).decode(errors="replace").replace(tmp + "/", "")
                status = "unsupported" if "unsupported" in detail.lower() else "failed"
                row.update(status=status, exit=error.returncode, error=detail or "command failed")
            except subprocess.TimeoutExpired:
                row.update(status="timeout", error=f"command exceeded {timeout} seconds")
            except (OSError, ValueError, KeyError, TypeError) as error:
                row.update(status="failed", error=str(error))
            yield row


def main():
    parser = argparse.ArgumentParser(description="Check generated gilt graphs against fixed answers")
    parser.add_argument("--sizes", nargs="+", type=int, default=SIZES)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--timeout", type=int, default=60, help="seconds per command")
    args = parser.parse_args()
    failed = False
    for row in check(args.sizes, args.seed, timeout=args.timeout):
        print(json.dumps(row), flush=True)
        failed |= row["status"] != "matched"
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
