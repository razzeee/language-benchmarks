import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import runtime_services as services


class ServiceCosts(unittest.TestCase):
    def test_silent_success_cannot_pass_as_a_numeric_or_input_check(self):
        for name in ("numeric", "stdin"):
            with self.assertRaisesRegex(ValueError, "negative"):
                services.replay(Path("/bin/true"), name, False)

    @unittest.skipUnless(os.getenv("GILT_BIN"), "requires a native gilt compiler and libcurl")
    def test_native_service_matrix(self):
        rows = services.compare(Path(os.environ["GILT_BIN"]))["cases"]
        self.assertEqual(set(rows), {
            "numeric", "output", "stdin", "stdout", "stderr", "wall", "monotonic",
            "file_read", "file_create", "file_replace", "http",
        })
        self.assertEqual(rows["numeric"]["needed"], ["libc.so.6"])
        self.assertIn("curl_easy_perform", rows["http"]["imports"])
        self.assertEqual(rows["http"]["peak"]["pending_bytes"], 513)
        for name, row in rows.items():
            self.assertGreater(row["bytes"], 0)
            self.assertEqual(sum(row["retained"].values()), 0)
            if name != "numeric":
                self.assertIn("runtime-target", row["module"])
                self.assertIn("runtime-target", row["sharedlib"])

    def test_rejects_wrong_plain_output_and_bad_profiles(self):
        for output, profile, counts in [
            (b"41\n", False, b""),
            (b"41\n", True, b"profile 0 0 0 0 0 0 0 0\n"),
            (b"42\n", True, b""),
            (b"42\n", True, b"profile 0 0 0 0 1 0 0 0\n"),
        ]:
            result = subprocess.CompletedProcess([], 0, output, counts)
            with self.assertRaises(ValueError):
                services.validate(result, "output", profile)

    def test_rejects_missing_peak_or_retained_handle(self):
        for counts in [b"0 0 0 0 0 0 0 0", b"1 0 1 1 1 0 0 0"]:
            result = subprocess.CompletedProcess([], 0, b"", b"profile " + counts + b"\n")
            with self.assertRaises(ValueError):
                services.validate(result, "file_read", True)

    def test_numeric_rejects_network_even_with_only_libc(self):
        with tempfile.TemporaryDirectory() as directory:
            program = Path(directory) / "program"
            for operation, flags in [
                ("socket(0,0,0)", []),
                ("0", ["-Wl,--no-as-needed", "-lcurl"]),
            ]:
                subprocess.run(
                    ["gcc", "-x", "c", "-", "-o", program, *flags],
                    input=f"#include <sys/socket.h>\nint main(void){{return {operation};}}",
                    text=True, check=True,
                )
                with self.assertRaisesRegex(ValueError, "numeric"):
                    services.dependencies(program, "numeric")
