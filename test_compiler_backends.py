import os
from pathlib import Path
import shutil
import tempfile
import unittest

import compiler_backends as backends


class BackendComparison(unittest.TestCase):
    def test_warm_output_precedes_the_timed_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "stream"
            program.write_text("""#!/usr/bin/env python3
import sys
for _ in range(2049):
    if sys.stdin.readline() != "0\\n":
        sys.exit(1)
    print(1, flush=True)
if sys.stdin.read() != "0\\n1\\n" * 2:
    sys.exit(2)
print("1\\n2\\n1\\n2")
""")
            program.chmod(0o700)
            elapsed, output = backends.stream(program, os.environ, b"0\n1\n", b"1\n2\n", 2, 5)
        self.assertGreater(elapsed, 0)
        self.assertEqual(output, backends.digest(b"1\n2\n1\n2\n"))

    def setUp(self):
        case = dict(source_sha256="source", baseline_sha256="baseline", input_sha256="inputs",
                    expected_sha256="answers")
        sample = dict(compiler="production", source_sha256="source", baseline_sha256="baseline", input_sha256="inputs",
                      output_sha256="answers", compiler_sha256="compiler", build_ns=100,
                      build_cpu_ns=90, startup_ns=10, steady_ns=50)
        routes = [dict(compiler="production", backend=b, status="complete", scope="inline",
                       identity=dict(compiler_sha256="compiler"), warmup=dict(sample, backend=b, round=0),
                       samples=[dict(sample, backend=b, round=i) for i in (1, 2)]) for b in ("c", "llvm")]
        case["routes"] = routes
        self.case = case

    def test_equal_but_stale_answers_and_changed_identities_are_excluded(self):
        case = self.case
        routes = case["routes"]
        self.assertEqual(len(list(backends.summarize(case, 2))), 2)
        for key in ("compiler_sha256", "source_sha256", "baseline_sha256", "input_sha256", "output_sha256"):
            for route in routes:
                route["samples"][1][key] = "stale"
            self.assertEqual(list(backends.summarize(case, 2)), [], key)
            for route in routes:
                route["samples"][1][key] = route["warmup"][key]

    def test_partial_and_unsupported_routes_never_rank(self):
        case = self.case
        _, other = case["routes"]
        for status in ("unsupported", "failed"):
            other["status"] = status
            self.assertEqual(list(backends.summarize(case, 2)), [])
        other["status"] = "complete"
        other["samples"] = [dict(other["samples"][0], build_ns=1)]
        self.assertEqual(list(backends.summarize(case, 2)), [])
        other["samples"] *= 2
        self.assertEqual(list(backends.summarize(case, 2)), [])

    def test_relabelled_backend_cannot_enter_summary(self):
        self.case["routes"][0]["backend"] = "direct"
        self.assertEqual(list(backends.summarize(self.case, 2)), [])

    def test_comparison_requires_two_backends_in_one_proof_scope(self):
        c, other = self.case["routes"]
        c["scope"] = "inline"
        other["scope"] = "standalone"
        for row in [other, other["warmup"], *other["samples"]]:
            row.update(compiler="installed", backend="direct")
        self.assertEqual(list(backends.summarize(self.case, 2)), [])
        for row in [other, other["warmup"], *other["samples"]]:
            row["compiler"] = "production"
        self.assertEqual(list(backends.summarize(self.case, 2)), [])

    @unittest.skipUnless(os.getenv("GILT_STAGE") and os.getenv("GILT_ROOT") and shutil.which("gilt"),
                         "requires release gilt, examples and an installed stage")
    def test_native_matrix(self):
        result = backends.compare(Path(os.environ["GILT_ROOT"]), Path(os.environ["GILT_STAGE"]))
        expected = {("production", "transfer", "direct"), ("production", "graph", "llvm")}
        for case in result["workloads"]:
            name = case["name"]
            self.assertEqual(len(case["routes"]), 6)
            for route in case["routes"]:
                compiler, backend = route["compiler"], route["backend"]
                unsupported = ((compiler, name, backend) in expected
                               or (compiler, backend) == ("installed", "llvm"))
                self.assertEqual(route["status"], "unsupported" if unsupported else "complete", route)
                self.assertEqual(len(route["samples"]), 0 if unsupported else 2)
                compared = [(s["compiler"], s["backend"]) for s in case["summary"]]
                self.assertEqual((compiler, backend) in compared, not unsupported)
                for sample in route["samples"]:
                    self.assertGreater(sample["startup_ns"], 0)
                    self.assertGreater(sample["steady_ns"], 0)
                    self.assertEqual(sample["output_sha256"], case["expected_sha256"])
