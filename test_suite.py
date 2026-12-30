import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import repair
from agents import aggregate
from bench import POLICY, ROOT, benchmark, measure, summarize
from blood import LOG_HASH, LOG_ID, OUTPUT_HASH, PATTERN, make_log
from calibrate import STUDY, compiler_identity, protocol, select_model, trial_timer
from dashboard import build, calibration_evaluator
from efficiency import counters, joules, packages, paired_times
from json_stream import oracle
from loops import SOURCE, compare
from report import report, verify
from scale import FUNCTIONS, sources
from search import timed
from workloads import corpus, policy


class Benchmarks(unittest.TestCase):
    @patch.dict(os.environ, {"SPLIT_ENERGY": "0", "SPLIT_PACKAGE_MAX_WATTS": "100"})
    def test_energy_requires_authorization(self):
        path = Mock()
        with self.assertRaises(PermissionError):
            counters({"package-0": (path, 100)})
        path.read_text.assert_not_called()
        with patch("search.packages") as discover:
            commands = {"gilt": ["true"], "blood": ["true"]}
            for enabled, reason in [("0", "disabled"), ("1", "no Linux powercap")]:
                os.environ["SPLIT_ENERGY"] = enabled
                discover.side_effect = RuntimeError("no Linux powercap package counters")
                group = timed(ROOT, commands, b"", False, random.Random(1), 1)
                if enabled == "0":
                    discover.assert_not_called()
                self.assertIn(reason, group["energy_unavailable"])
                self.assertEqual(group["package_ranges_uj"], {})
                for row in group["rows"].values():
                    self.assertNotIn("package_j", verify(row, 1)["execute"])

    @patch.dict(os.environ, {"SPLIT_ENERGY": "1", "SPLIT_PACKAGE_MAX_WATTS": "100"})
    @patch("search.packages", return_value={"package-0": (None, 1000000)})
    def test_paired_energy(self, packages):
        readings = [{"package-0": 900000}, {"package-0": 100000}] * 4
        commands = {"a": ["true"], "b": ["true"]}
        for failure in [None, PermissionError(), InterruptedError(), FileNotFoundError()]:
            trace = readings.copy()
            if failure:
                trace[-1] = failure
            with patch("bench.counters", side_effect=trace), \
                    patch("bench.time.perf_counter_ns", side_effect=[0, 1, 2000000, 3000000] * 4):
                group = timed(ROOT, commands, b"", False, random.Random(1), 1)
            self.assertEqual(group["validated_runs"], 2)
            self.assertEqual(group["package_max_watts"], 100)
            self.assertIn("loadavg_1m", group)
            for row in group["rows"].values():
                summary = verify(row, 1)["execute"]
                if failure:
                    self.assertIn(type(failure).__name__, group["energy_unavailable"])
                    self.assertNotIn("package_j", summary)
                    self.assertNotIn("package_j", row["samples"][0]["execute"])
                else:
                    self.assertEqual(summary["package_j"]["median"], 0.2)

    def test_energy_interval(self):
        zones = {"package-0": (None, 1000000)}
        before = {"package-0": 900000}
        after = {"package-0": 100000}
        self.assertEqual(joules(zones, before, after, 3000000, 100), 0.2)
        for elapsed, reason in [(10000000, "ambiguous"), (1000000, "exceeds")]:
            with self.assertRaisesRegex(ValueError, reason):
                joules(zones, before, after, elapsed, 100)
        with self.assertRaisesRegex(ValueError, "missing"):
            joules(zones, before, {}, 3000000, 100)

    @patch.dict(os.environ, {"SPLIT_ENERGY": "1", "SPLIT_PACKAGE_MAX_WATTS": "100"})
    @patch("search.packages", return_value={"package-0": (None, 1000000)})
    def test_ambiguous_energy_report(self, packages):
        commands = {"gilt": ["true"], "blood": ["true"]}
        with patch("bench.counters", side_effect=[{"package-0": 1}, {"package-0": 2}]), \
                patch("bench.time.perf_counter_ns", side_effect=[0, 1, 2, 10000000] + [1, 2] * 3):
            group = timed(ROOT, commands, b"", False, random.Random(1), 1)
        local = dict(cpu="cpu", platform="test", started_utc="today", suites=[],
                     stream={"groups": {"fixture": group}}, verification={"groups": {}})
        grep = dict(workload=LOG_ID, input_sha256=LOG_HASH, output_sha256=OUTPUT_HASH,
                    pattern=PATTERN, rows={})
        lines = []
        for line in report(local, grep, {}, {}, dict(rounds=1, results=[])):
            if line.startswith("## Verification"):
                break
            lines.append(line)
        text = "\n".join(lines)
        self.assertIn("ambiguous counter interval", text)
        self.assertNotIn("Package J", text)
        self.assertEqual(group["excluded_counter_elapsed_ns"], 10000000)

    def test_compact_repair(self):
        study = Mock()
        study.config = protocol(False, True)
        self.assertNotEqual(study.config, protocol(False))
        study.load = lambda path: json.loads(path.read_text())
        study.f.save = lambda path, value: path.write_text(json.dumps(value))
        answer = {"body": ["true", "left"], "checks": ["accepted"]}
        study.f.generate.side_effect = lambda _, model, *args, **kwargs: {
            "model": model,
            "text": json.dumps(
                answer
                if study.f.generate.call_count == 1
                else {"body": {"0": "authorized"}}
            ),
        }
        study.f.assess.side_effect = [
            {
                "stage": "reject",
                "log": 'error[postcondition]: failed\n  counterexample: {"last":9223372036854775808}\n'
                + "x" * 3000,
            },
            {"stage": "pass"},
        ]
        study.audit.return_value = {"independent": {"stage": "reject"}}
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"TMPDIR": "/tmp"}),
        ):
            study.OUT = Path(tmp)
            row = study.config["schedule"][0]
            repair.trial(study, row)
            repair.trial(study, row)
            prompt = study.f.generate.call_args.args[2]
            self.assertIn('"last":9223372036854775808', prompt)
            self.assertNotIn("Old body:", prompt)
            self.assertNotIn("x" * 100, prompt)
            self.assertEqual(study.f.generate.call_count, 2)
            self.assertEqual(study.f.assess.call_count, 2)
            study.audit.assert_called_once_with(
                study.adapter.return_value,
                {"body": ["authorized", "left"], "checks": ["accepted"]},
            )
        for edits in ({"body": {"-1": "x"}}, {"checks": {"1": "x"}}, {"hidden": []}):
            with self.assertRaises(ValueError):
                repair.apply_patch(answer, edits)
        with self.assertRaises(ValueError):
            repair.feedback({"stage": "hidden-fail"})
        self.assertNotIn(
            "accepted", repair.repair_prompt("task", answer, {"stage": "format"})
        )

    def test_round_pairs(self):
        def row(values):
            return {
                "status": "matched",
                "samples": [{"execute": {"ms": v}} for v in values],
            }

        group = {
            "rounds": 10,
            "warmups": 1,
            "order": [["a", "b"], ["b", "a"]] * 5 + [["a", "b"]],
            "rows": {"a": row([i * i for i in range(1, 11)]), "b": row(range(1, 11))},
        }
        self.assertEqual(paired_times(group, "a", "b"), (5.5, (2, 9)))
        group["order"][1] = ["a", "a"]
        with self.assertRaises(ValueError):
            paired_times(group, "a", "b")
        group["order"][1] = ["a", "b"]
        group["rows"]["a"] = row([0] * 10)
        with self.assertRaises(ValueError):
            paired_times(group, "a", "b")

    @patch.dict(os.environ, {"SPLIT_ENERGY": "1", "SPLIT_ENERGY_READER": "sudo-cat"})
    @patch("efficiency.subprocess.run")
    def test_read_only_energy(self, run):
        path = Path("/sys/class/powercap/intel-rapl:0/energy_uj")
        for invalid in [Path("/tmp/energy_uj"), path.with_name("name"),
                        Path("/sys/class/powercap/intel-rapl:0:1/energy_uj")]:
            with self.assertRaises(ValueError):
                counters({"package-0": (invalid, 100)})
        run.assert_not_called()
        zones = {"package-0": (path, 100)}
        run.return_value = Mock(returncode=1)
        with self.assertRaises(PermissionError):
            counters(zones)
        run.return_value = Mock(returncode=0, stdout=b"42\n")
        self.assertEqual(counters(zones), {"package-0": 42})
        self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", "--", "/usr/bin/cat", str(path)])

    @patch.dict(os.environ, {"SPLIT_ENERGY": "1", "SPLIT_ENERGY_READER": "direct"})
    def test_package_energy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(RuntimeError):
                packages(root)
            for suffix in ("0", "1", "0:0"):
                zone = root / f"intel-rapl:{suffix}"
                zone.mkdir()
                (zone / "name").write_text(f"package-{suffix}")
                (zone / "max_energy_range_uj").write_text("1000000")
                (zone / "energy_uj").write_text("900000")
            zones = packages(root)
            before = counters(zones)
            self.assertEqual(len(before), 2)
            with self.assertRaises(ValueError):
                joules(zones, before, before, 3000000, 100)
            for path, _ in zones.values():
                path.write_text("100000")
            self.assertEqual(joules(zones, before, counters(zones), 3000000, 100), 0.4)
            with patch("bench.counters", side_effect=[before, counters(zones)]), \
                    patch("bench.time.perf_counter_ns", side_effect=[0, 1, 2000000, 3000000]):
                sample = measure(root, "cat", b"a", b"a", zones=zones, max_watts=100)
            self.assertEqual(sample["package_j"], 0.4)
            self.assertEqual(sample["counter_elapsed_ns"], 3000000)
            self.assertGreaterEqual(sample["cpu_ms"], 0)
            with self.assertRaises(ValueError):
                summarize([{"execute": sample}, {"execute": measure(root, "true")}])

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_dashboard_javascript(self):
        subprocess.run(["node", ROOT / "checks/dashboard.mjs"], check=True, timeout=30)

    @unittest.skipUnless(
        shutil.which("gilt") and shutil.which(os.getenv("GILT_Z3", "z3")),
        "requires gilt and Z3",
    )
    def test_dashboard_compilation(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "web"
            measure(
                ROOT,
                [
                    "gilt",
                    "build",
                    "dashboard.gilt",
                    "--baseline",
                    "dashboard.contracts.json",
                    "--target",
                    "web",
                    "--out",
                    str(out),
                    "--view",
                    "views.gilt",
                ],
            )
            self.assertEqual(
                (out / "program.mjs").read_bytes(),
                (ROOT / "dashboard.mjs").read_bytes(),
            )

    def test_json_event_oracle(self):
        result = oracle(b'{"x":-0,"x":"\\ud83d\\ude00"}', 1)
        self.assertIn(b"keys=2 strs=1 nums=1", result)
        self.assertIn(b"key_bytes=2 str_bytes=4", result)
        self.assertIn(b"num_bits_sum=8000000000000000", result)

    def test_dashboard(self):
        page = build(ROOT / "results")
        for marker in [
            "STYLE_DATA",
            "RESULT_DATA",
            "FONT_DATA",
            "BODY_DATA",
            "BODY_LICENSE",
            "APP_DATA",
            "POLICY_DATA",
            "FONT_LICENSE",
            "MONO_DATA",
            "WATCH_DATA",
            "MONO_LICENSE",
        ]:
            self.assertNotIn(marker, page)
        self.assertIn("gilt-fixed", page)
        self.assertIn("runtime main.gilt", page)
        self.assertIn("Prefix reversal", page)
        self.assertIn("runtime reverse.gilt --verify", page)
        self.assertNotIn("<script src=", page)
        self.assertIn("data:image/webp;base64,", page)
        self.assertEqual(page.count("data:font/woff2;base64,"), 3)

    def test_calibration_evaluator_only_for_recorded_trials(self):
        trials = json.loads((ROOT / "results/agents.json").read_text())["trials"]
        self.assertEqual(calibration_evaluator(trials), "5d30cc4cf7dc0f8918a1718abc53d1fcf6efd96d")
        next(t for t in trials if t["study"] == STUDY)["id"] = "replacement"
        self.assertIsNone(calibration_evaluator(trials))

    @unittest.skipUnless(
        shutil.which("gilt")
        and shutil.which(os.getenv("GILT_Z3", os.getenv("PROOF_Z3", "z3"))),
        "requires gilt runtime and Z3",
    )
    def test_reverse(self):
        receipt = compare(1)
        self.assertIn("prove", receipt["rows"]["gilt-verified"]["summary"])
        self.assertNotIn("prove", receipt["rows"]["gilt-runtime"]["summary"])
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for i, bad in enumerate(
                ["order[end] = order[i];", "order[end] = first + 1;"]
            ):
                (d / "bad.gilt").write_text(
                    SOURCE.read_text().replace("order[end] = first;", bad)
                )
                measure(d, f"gilt runtime bad.gilt --out mutant{i}")
                with self.assertRaisesRegex(RuntimeError, "assertion failed"):
                    measure(d, f"mutant{i}/program 2 1")
                with self.assertRaisesRegex(
                    RuntimeError,
                    "(cannot prove|solver inconclusive for) loop invariant after an iteration",
                ):
                    measure(d, "gilt runtime bad.gilt --verify --out broken")
                self.assertFalse((d / "broken").exists())

    @unittest.skipUnless(shutil.which("gilt"), "requires gilt runtime")
    def test_gilt_kernels(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in ("log", "fannkuch"):
                shutil.copyfile(ROOT / f"kernels/{name}.gilt", d / f"{name}.gilt")
                measure(d, f"gilt runtime {name}.gilt --out {name}")
            for n, checksum, maximum in [
                (1, 0, 0),
                (2, -1, 1),
                (3, 2, 2),
                (7, 228, 16),
                (10, 73196, 38),
            ]:
                measure(
                    d,
                    f"fannkuch/program {n}",
                    expected=f"{checksum}\nPfannkuchen({n}) = {maximum}\n".encode(),
                )
            lines = [
                f"svc-{s:02}ms={ms}\n"
                for s in range(32)
                for ms in (79, 799, 800, 899, 900, 999, 1000, 8999)
            ]
            lines += [
                "svc-16svc-00 ms=7ms=999\n",
                "ms=999svc-00\n",
                "svc-15ms=88X\n",
                "svc-00ms=800",
            ]
            (d / "sample").write_text("".join(lines))
            expected = "".join(line for line in lines if re.search(PATTERN, line))
            measure(d, f"log/program -j1 {PATTERN} sample", expected=expected.encode())
            with self.assertRaises(RuntimeError):
                measure(d, "log/program -j1 other sample")

    def test_scale_edit(self):
        for lang, (filename, _) in FUNCTIONS.items():
            before = sources(lang, 100, "active && (epoch == ticket)")[filename]
            after = sources(lang, 100, "undefinedbenchmarkname")[filename]
            self.assertEqual(before.splitlines()[:-1], after.splitlines()[:-1])
            self.assertIn("rule99", after.splitlines()[-1])
            self.assertIn("undefinedbenchmarkname", after.splitlines()[-1])

    def test_domain(self):
        data, expected = corpus()
        cases = dict(zip(data.splitlines(), expected.splitlines(), strict=True))
        self.assertEqual(len(cases), 131072)
        self.assertEqual(expected.count(b"1"), 256)
        for n in (0, 255):
            self.assertEqual(cases[f"0 1 {n} {n}".encode()], b"1")
            self.assertEqual(cases[f"0 0 {n} {n}".encode()], b"0")
            self.assertEqual(cases[f"0 1 {n} {255 - n}".encode()], b"0")

    def test_edit(self):
        for lang in POLICY:
            with self.subTest(lang=lang):
                before, after = policy(lang), policy(lang, True)
                self.assertEqual(before.keys(), after.keys())
                self.assertEqual(sum(before[k] != after[k] for k in before), 1)
                self.assertEqual(before.get("trusted.json"), after.get("trusted.json"))

    def test_exact_output(self):
        with tempfile.TemporaryDirectory() as d:
            measure(d, "cat", b"1\n", b"1\n")
            with self.assertRaisesRegex(ValueError, "output mismatch"):
                measure(d, "cat", b"1", b"1\n")

    def test_missing(self):
        with patch("bench.version", return_value=None):
            rows = benchmark("publish", ["lean", "rattle"], 1, None, 41)["rows"]
        self.assertEqual(rows["lean"]["status"], "missing-tool")
        self.assertEqual(rows["rattle"]["status"], "no-adapter")

    def test_log(self):
        with tempfile.TemporaryDirectory() as d:
            output = make_log(Path(d) / "log")
            self.assertEqual(output.count(b"\n"), 28166)

    def test_tampering(self):
        samples = [{"execute": {"ms": n, "max_rss_kib": 4}} for n in range(1, 11)]
        row = {"samples": samples, "summary": summarize(samples), "status": "matched"}
        self.assertEqual(verify(row, 10)["execute"]["ms"], {"median": 5.5, "p95": 10})
        with self.assertRaises(ValueError):
            verify(row, 11)
        samples[0]["execute"]["ms"] = 100
        with self.assertRaises(ValueError):
            verify(row, 10)


def trial(*states):
    return {
        "study": "example",
        "task": "publish",
        "model": "test",
        "language": "c",
        "id": "1",
        "faults": {"inactive": "missed", "stale": "caught"},
        "turns": [{"outcome": state, "tokens": None} for state in states],
    }


class Agents(unittest.TestCase):
    def test_compiler_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            tool = Path(tmp) / "compiler"
            self.assertEqual(compiler_identity(tool), {})
            tool.write_bytes(b"abc")
            with patch("calibrate.subprocess.run", return_value=Mock(returncode=0, stdout="tool 1.2\n")):
                self.assertEqual(compiler_identity(tool), {
                    "version": "tool 1.2",
                    "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                })

    def test_trial_timer_excludes_mutations_and_preserves_receipts(self):
        study = Mock()
        generate, assess = study.f.generate, study.f.assess
        row = ["model", "rust", 0]

        def run(row):
            folder = study.OUT / "model-rust-0"
            if folder.exists():
                return
            folder.mkdir()
            (folder / "prompt-1.json").touch()
            for _ in range(2):
                study.f.generate()
                study.f.assess("clearing", "rust", {})
            study.f.assess("clearing", "rust", {}, 1)
            study.f.assess("clearing", "rust", {})
            study.f.assess("clearing", "rust", {})

        with tempfile.TemporaryDirectory() as tmp, trial_timer(study) as timed:
            study.OUT = Path(tmp)
            with patch("calibrate.time.perf_counter_ns", side_effect=range(0, 12_000_000_000, 10**9)):
                timed(row, run)
                timed(row, run)
        study.f.save.assert_called_once_with(
            study.OUT / "model-rust-0/timing.json",
            {"requests": [1, 1], "checks": [1, 1, 1, 1], "elapsed": 11},
        )
        self.assertIs(study.f.generate, generate)
        self.assertIs(study.f.assess, assess)
        self.assertEqual(assess.call_count, 5)

    def test_timing_populations(self):
        repaired = dict(trial("public-fail", "pass"), timing={
            "requests": [1, 3], "checks": [0.2, 0.3, 0.4, 0.1], "elapsed": 6,
        })
        failed = dict(trial("hidden-fail"), id="failed", timing={
            "requests": [7], "checks": [1, 1, 1], "elapsed": 12,
        })
        timeout = dict(trial("timeout"), id="timeout", timing={"requests": [180], "checks": []})
        old = dict(trial("pass"), id="old")
        self.assertNotIn("timing", aggregate([old])[0])
        timing = aggregate([repaired, failed, timeout, old])[0]["timing"]
        self.assertEqual(timing["request_seconds"], {"median": 5, "samples": 4})
        self.assertEqual(timing["grading_seconds"], {"median": 2, "samples": 2})
        self.assertEqual(timing["pass_seconds"], {"median": 6, "samples": 1})
        self.assertNotIn("pass_seconds", aggregate([failed])[0]["timing"])
        for value in (True, -1, float("nan"), float("inf"), 4):
            repaired["timing"]["elapsed"] = value
            with self.assertRaises(ValueError):
                aggregate([repaired])

    @unittest.skipUnless(
        shutil.which("gilt") and shutil.which(os.getenv("GILT_Z3", "z3")),
        "requires gilt and Z3",
    )
    def test_clearing_sequence(self):
        replay = json.loads((ROOT / "results/clearing-replay.json").read_text())
        last, seq = replay["input"][2:4]
        half = 1 << 63
        cases = [(last, seq)]
        for start in [0, 1, half - 1, half, half + 1, 2 * half - 1]:
            for distance in [0, 1, half - 1, half, half + 1, 2 * half - 1]:
                cases.append((start, (start + distance) % (2 * half)))
        source = (ROOT / "checks/sequence.gilt").read_text()
        for i, (start, end) in enumerate(cases):
            expected = 0 < (end - start) % (2 * half) < half
            if i == 0:
                self.assertEqual(expected, replay["expected"][0])
            source += f"\ntest case_{i} {{ newer({start}, {end}) == {str(expected).lower()} }}\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sequence.gilt"
            path.write_text(source)
            measure(path.parent, "gilt prove sequence.gilt")
            path.write_text(
                source.replace(">= 9223372036854775809", ">= 9223372036854775808")
            )
            failure = subprocess.run(
                ["gilt", "samples", str(path), "--json"],
                check=False,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(failure.returncode, 1)
            diagnostics = json.loads(failure.stdout)["diagnostics"]
            self.assertTrue(
                any(
                    d["code"] == "postcondition" and "`case_0`" in d["message"]
                    for d in diagnostics
                )
            )

    def test_clearing_replay(self):
        root = ROOT / "results"
        data = json.loads((root / "agents.json").read_text())
        replay = json.loads((root / "clearing-replay.json").read_text())["replay"]
        rows = {r["id"]: r for r in data["trials"] if r["study"] == "clearing-author"}
        self.assertEqual(len(rows), 16)
        self.assertEqual(set(rows), {r["id"] for r in replay})
        for case in replay:
            trial = rows[case["id"]]
            self.assertEqual(trial["independent"], case["outcome"])
            self.assertEqual(len(trial["turns"]), case["attempt"])
            if case["outcome"] == "reject":
                self.assertEqual(trial["turns"][-1]["outcome"], "hidden-fail")
                self.assertFalse(trial["faults"])

    def test_matched_models_stay_separate(self):
        a = dict(trial("pass"), model={"id": "astra", "variant": "medium"})
        b = dict(
            trial("hidden-fail"), model={"id": "sol", "variant": "medium"}, faults={}
        )
        rows = aggregate([a, b])
        self.assertEqual([r["final_pass"] for r in rows], [1, 0])
        self.assertEqual([r["defects"] for r in rows], [2, 0])

    def test_model_selection(self):
        data = json.loads((ROOT / "results/agents.json").read_text())
        rows = [t for t in data["trials"] if t["study"] == STUDY]
        self.assertEqual(len(rows), 32)
        self.assertEqual(select_model(rows[::-1]), data["calibration"])
        self.assertEqual(data["calibration"]["selected"], "gpt-6.3-astra")
        self.assertFalse(data["calibration"]["scores"]["gpt-6-luna"]["eligible"])
        frozen = json.loads((ROOT / "results/calibration-protocol.json").read_text())
        self.assertEqual(protocol(True), frozen)
        single = protocol(False)["schedule"]
        self.assertEqual(len(single), 8)
        self.assertEqual({row[0] for row in single}, {"gpt-6.3-astra"})
        with self.assertRaises(ValueError):
            select_model(rows[:-1])
        with self.assertRaises(ValueError):
            select_model(rows[:-1] + [rows[0]])
        for row in rows:
            if row["model"]["id"] == "gpt-6.3-astra":
                row["turns"] = [{"outcome": "timeout", "tokens": None}]
                row["faults"] = {}
        self.assertEqual(select_model(rows)["selected"], "gpt-6.1-terra")

    def test_repairs(self):
        t = trial("public-fail", "hidden-fail", "pass")
        t["turns"][2]["tokens"] = {"input": 20, "output": 12, "reasoning": 3}
        row = aggregate([t])[0]
        self.assertEqual(row["first_pass"], 0)
        self.assertEqual(row["final_pass"], 1)
        self.assertEqual(row["repair_requests"], 2)
        self.assertEqual(row["rejected"], 1)
        self.assertEqual(row["hidden_fail"], 1)
        self.assertEqual(row["unknown_usage"], 2)
        self.assertIsNone(row["initial_input"])
        self.assertIsNone(row["repair_input"])
        self.assertIsNone(row["tokens_per_pass"])
        self.assertEqual(row["known_tokens"]["output"], 12)
        self.assertEqual(row["missed_defects"], 1)

    def test_effort_includes_failed_attempts(self):
        repaired = trial("public-fail", "pass")
        failed = dict(trial("hidden-fail"), id="failed", faults={})
        for i, turn in enumerate(repaired["turns"] + failed["turns"], 1):
            turn["tokens"] = {
                "input": 10 * i,
                "output": 2,
                "reasoning": 1,
                "cache": {"read": 4, "write": 1},
            }
        row = aggregate([repaired, failed])[0]
        self.assertEqual(row["initial_input"], 40)
        self.assertEqual(row["repair_input"], 20)
        self.assertEqual(row["total_tokens"], 84)
        self.assertEqual(row["tokens_per_pass"], 84)
        row = aggregate([failed])[0]
        self.assertEqual(row["repair_input"], 0)
        self.assertIsNone(row["tokens_per_pass"])

    def test_absences(self):
        row = aggregate([trial("timeout", "transport", "missing")])[0]
        self.assertEqual(row["timeouts"], 1)
        self.assertEqual(row["no_response"], 2)
        self.assertEqual(row["rejected"], 0)
        self.assertEqual(row["known_tokens"], {})

    def test_invalid_trials(self):
        t = trial("pass")
        for rows in ([t, t], [trial()], [trial("unknown")]):
            with self.assertRaises(ValueError):
                aggregate(rows)
        t["turns"][0]["tokens"] = {
            "input": 1,
            "output": 0,
            "reasoning": 0,
            "cache": {"read": -1},
        }
        with self.assertRaises(ValueError):
            aggregate([t])
