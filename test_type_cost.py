from dataclasses import replace
import json
import os
from pathlib import Path
import unittest
import tempfile
from unittest.mock import patch

from type_cost import CALLER, WIDTHS, allocations, budget, collect, comparisons, floating, integer, shared, strings
from integer_cost import validate
from workloads import digest


class TypeCost(unittest.TestCase):
    def test_tool_change_during_warmup_stops_before_the_next_phase(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "tests").mkdir()
            (root / "tests/native_strings.c").write_bytes(b"")
            for name in ("gilt", "gcc", "z3"):
                tool = root / name
                tool.write_text("#!/bin/sh\necho version\n")
                tool.chmod(0o700)
            with patch.dict(os.environ, dict(PATH=work), clear=True):
                compiler = root / "gilt"
                compiler.write_text("""#!/bin/sh
if [ "$1" = --version ]; then echo version; exit; fi
echo 'echo replaced' >> "$PATH/z3"
echo '{}'
""")
                result = collect(compiler, root, [integer("u8")], 1)
            self.assertEqual(result["failures"][0]["phase"], "clean")
            self.assertIn("z3 identity changed", result["failures"][0]["error"])
            self.assertFalse(result["samples"])
            self.assertFalse(result["comparisons"])

    def test_preflight_covers_every_width_and_both_revisions(self):
        receipt = Path(__file__).parent / "results/type-cost-v1-preflight.json"
        self.assertEqual(set(WIDTHS), {"u8", "u16", "u32", "u64", "i8", "i16", "i32", "i64"})
        cases = [integer(ty, full) for full in (False, True) for ty in WIDTHS]
        cases.extend([floating("f32"), floating("f64"), strings()])
        workloads = {}
        for case in cases:
            if case.name.startswith("shared-"):
                self.assertEqual(shared(cases[0], case), 3072)
            workloads[case.name] = dict(
                requests=len(case.inputs.splitlines()) if case.inputs else None,
                input_sha256=digest(case.inputs) if case.inputs else CALLER,
                baseline_sha256=digest(case.baseline),
                clean_sha256=digest(case.clean), edit_sha256=digest(case.edited),
                original_sha256=digest(case.original_answers), edited_sha256=digest(case.edited_answers))
        encoded = json.dumps(workloads, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(digest(encoded), json.loads(receipt.read_text())["workloads_sha256"])

    def test_only_the_shared_graph_is_comparable(self):
        control = integer("u8")
        signed = integer("i8")
        self.assertEqual(shared(control, signed), 3072)
        self.assertEqual(signed.inputs.splitlines()[-1], b"23 127")
        full = integer("i8", full=True)
        self.assertEqual(full.inputs.splitlines()[0], b"0 -128")
        self.assertEqual(len(full.inputs.splitlines()), 6144)
        for variant in (full, replace(signed, baseline=full.baseline),
                        replace(signed, inputs=signed.inputs[::-1]),
                        replace(signed, edited_answers=signed.original_answers)):
            with self.assertRaises(ValueError):
                shared(control, variant)

    def test_constant_answers_cannot_replace_graph_calls(self):
        cases = [integer("u8"), integer("i8")]
        for index, case in enumerate(cases):
            for revision, answer in (("clean", b"1"), ("edited", b"7")):
                with self.subTest(case=case.name, revision=revision):
                    source = getattr(case, revision)
                    self.assertEqual(source.count(b"node0(x)"), 23)
                    pair = cases.copy()
                    pair[index] = replace(case, **{revision: source.replace(b"node0(x)", answer)})
                    with self.assertRaises(ValueError):
                        shared(*pair)

    def test_budget_requires_complete_pairs_and_both_allowances(self):
        def artifact(control, variant):
            return budget("artifact_bytes", control, variant)

        self.assertIsNone(artifact([1] * 5, [None] * 5)["breach"])
        self.assertFalse(artifact([100] * 5, [612] * 5)["breach"])
        self.assertFalse(artifact([20000] * 5, [20999] * 5)["breach"])
        self.assertTrue(artifact([100] * 5, [613] * 5)["breach"])
        self.assertIsNone(artifact([100], [1000])["breach"])
        with self.assertRaises(ValueError):
            artifact([100] * 5, [1000] * 4)

    def test_rounding_boundaries_are_precision_specific(self):
        for ty, bits in (("f32", b"4b800001"), ("f64", b"4340000000000001")):
            case = floating(ty)
            self.assertIn(bits, case.inputs.splitlines()[1])
            self.assertEqual(case.edited_answers, b"0\n1\n0\n0\n")
            with self.assertRaises(ValueError):
                shared(integer("u8"), case)

    def test_clean_string_library_cannot_answer_the_edit(self):
        case = strings()
        clean = b"x\0\xf0\x9f\x98\x80"
        rows = [dict(phase=phase, source_sha256=digest(case.edited if phase == "edit" else case.clean),
                     output_sha256=digest(clean), compiler_sha256="compiler")
                for phase in ("clean", "no-op", "edit")]
        with self.assertRaisesRegex(ValueError, "full-string edit: wrong output_sha256"):
            validate(case, rows, "compiler")
        rows[-1]["output_sha256"] = digest(b"y\0\xf0\x9f\x98\x80")
        validate(case, rows, "compiler")

    def test_release_must_free_every_byte_after_observed_allocations(self):
        self.assertEqual(allocations(b"peak 36 bytes, retained 0 bytes\n"),
                         dict(peak_bytes=36, retained_bytes=0, iterations=1000, peak_breach=False))
        self.assertTrue(allocations(b"peak 37 bytes, retained 0 bytes\n")["peak_breach"])
        for output in (b"", b"peak 0 bytes, retained 0 bytes\n", b"peak 36 bytes, retained 8 bytes\n"):
            with self.assertRaises(ValueError):
                allocations(output)

    def test_only_the_edited_solver_exceeds_its_budget(self):
        cases = [integer("u8"), integer("i8"), integer("u8", full=True)]
        rows = []
        for case in cases:
            for phase in ("clean", "no-op", "edit"):
                for turn in range(1, 6):
                    context = dict(workload=case.name, phase=phase, round=turn)
                    rows.append({**context, "pass": "timed", "cpu_seconds": .01, "elapsed_ns": 10,
                                 "peak_rss_kib": 100, "execution_ns": 5, "artifact_bytes": 1000})
                    large = case.name == "shared-i8" and phase == "edit"
                    rows.append({**context, "pass": "profile",
                                 "solver": dict(cpu_seconds=.01, elapsed_ns=10, peak_rss_kib=100,
                                                query_bytes=1600 if large else 1000)})
        result = comparisons(cases, rows, 5)
        self.assertEqual(list(result), ["shared-i8"])
        breaches = [(phase, mode, metric) for phase, passes in result["shared-i8"].items()
                    for mode, metrics in passes.items() for metric, value in metrics.items()
                    if value["breach"]]
        self.assertEqual(breaches, [("edit", "profile", "query_bytes")])
        with self.assertRaises(ValueError):
            comparisons(cases, rows + rows[:1], 5)

    @unittest.skipUnless(os.getenv("GILT_TYPE_COMPILER"), "requires rebuilt gilt and GILT_ROOT")
    def test_native_round_validates_both_passes(self):
        cases = [integer("u8"), integer("i8"), integer("i8", full=True),
                 floating("f32"), floating("f64"), strings()]
        result = collect(Path(os.environ["GILT_TYPE_COMPILER"]), Path(os.environ["GILT_ROOT"]), cases, 1)
        self.assertEqual(result["failures"], [])
        self.assertEqual(len(result["samples"]), 36)
        self.assertEqual(list(result["comparisons"]), ["shared-i8"])
        for row in result["samples"]:
            self.assertEqual("execution_ns" in row, row["pass"] == "timed")
            self.assertEqual("solver" in row, row["pass"] == "profile")
            if row["workload"] == "full-string" and row["pass"] == "profile":
                self.assertEqual(row["allocations"]["retained_bytes"], 0)

    @unittest.skipUnless(os.getenv("GILT_TYPE_COMPILER"), "requires rebuilt gilt and GILT_ROOT")
    def test_stale_string_library_stops_warmup(self):
        case = strings()
        result = collect(Path(os.environ["GILT_TYPE_COMPILER"]), Path(os.environ["GILT_ROOT"]),
                         [replace(case, edited=case.clean)], 1)
        failure, = result["failures"]
        self.assertEqual((failure["pass"], failure["phase"]), ("warmup", "edit"))
        self.assertIn("prefix(kept, 3)", failure["error"])
        self.assertFalse(result["samples"])
        self.assertFalse(result["comparisons"])

    @unittest.skipUnless(os.getenv("GILT_TYPE_COMPILER"), "requires rebuilt gilt and GILT_ROOT")
    def test_stale_graph_prevents_comparison(self):
        case = integer("i8", full=True)
        result = collect(Path(os.environ["GILT_TYPE_COMPILER"]), Path(os.environ["GILT_ROOT"]),
                         [integer("u8"), integer("i8"), replace(case, edited=case.clean)], 1)
        self.assertIn("expected 7", result["failures"][0]["error"])
        self.assertEqual(result["failures"][0]["pass"], "warmup")
        self.assertFalse(result["comparisons"])
