import hashlib
import re
import shutil
import unittest
from unittest.mock import patch

import compiler_corpus as corpus


class CompilerCorpus(unittest.TestCase):
    @unittest.skipUnless(all(shutil.which(x) for x in ("gilt", "z3", "gcc")), "needs gilt, Z3 and GCC")
    def test_weaker_contract_with_same_answers_fails(self):
        generate = corpus.generate

        def weakened(*args):
            source, inputs, answers, identity = generate(*args)
            source = source.replace(b"result == x + 7", b"result >= x + 7")
            return source, inputs, answers, dict(identity, source_sha256=corpus.digest(source))

        with patch.object(corpus, "generate", weakened):
            for row in corpus.check((10,), 7):
                self.assertEqual(row["status"], "failed")
                self.assertIn("contract", row["error"])

    def test_graphs(self):
        last_answers = {
            10: b"16\n17\n271\n",
            100: b"106\n107\n361\n",
            1000: b"1006\n1007\n1261\n",
            5000: b"5006\n5007\n5261\n",
        }
        for seed in (7, 42):
            for size in last_answers:
                for shape in ("independent", "chain", "fan-out"):
                    with self.subTest(seed=seed, size=size, shape=shape):
                        case = corpus.generate(shape, size, seed)
                        self.assertEqual(case, corpus.generate(shape, size, seed))
                        source, inputs, answers, row = case
                        self.assertEqual(row["source_bytes"], len(source))
                        for name, data in zip(("source", "input", "expected"), case[:3]):
                            self.assertEqual(row[name + "_sha256"], hashlib.sha256(data).hexdigest())
                        self.assertEqual(row["functions"], size)
                        self.assertEqual(row["seed"], seed)
                        self.assertEqual(row["shape"], shape)
                        self.assertEqual(len(inputs.splitlines()), size * 3)
                        self.assertEqual(len(answers.splitlines()), size * 3)
                        functions = re.findall(rb"fn f(\d+)\(.*?\{([^}]+)}", source, re.S)
                        self.assertEqual([int(i) for i, _ in functions], list(range(size)))
                        edges = [[int(i), int(j)] for i, body in functions
                                 for j in re.findall(rb"f(\d+)\(", body)]
                        self.assertEqual(row["edges"], edges)
                        expected = [] if shape == "independent" else [
                            [i, i - 1 if shape == "chain" else 0] for i in range(1, size)]
                        self.assertEqual(edges, expected)
                        if seed == 7:
                            self.assertTrue(inputs.startswith(b"0 0\n0 1\n0 255\n"))
                            self.assertTrue(answers.startswith(b"7\n8\n262\n8\n9\n263\n"))
                            self.assertTrue(answers.endswith(last_answers[size]))
                        else:
                            self.assertTrue(answers.startswith(b"42\n43\n297\n"))

    def test_unavailable_compiler_preserves_requests(self):
        rows = list(corpus.check((10, 5000, 5001), 7, compiler="/missing/gilt"))
        self.assertEqual(len(rows), 9)
        for row in rows:
            self.assertEqual(row["status"], "unsupported")
            self.assertTrue(row["error"])
            size = row["requested_functions"]
            if size == 5001:
                self.assertIsNone(row["functions"])
            else:
                self.assertEqual(row["functions"], size)
                self.assertIn("source_sha256", row)

    def test_failed_build_preserves_size(self):
        for row in corpus.check((5000,), 7, compiler="/bin/false"):
            self.assertEqual(row["status"], "failed")
            self.assertEqual(row["functions"], 5000)
            self.assertEqual(row["requested_functions"], 5000)
            self.assertNotIn("PosixPath", row["error"])

    @unittest.skipUnless(all(shutil.which(x) for x in ("gilt", "z3", "gcc")), "needs gilt, Z3 and GCC")
    def test_native_controls(self):
        rows = list(corpus.check((10,), 7))
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row["status"], "matched", row)
            self.assertEqual(row["output_sha256"], row["expected_sha256"])
