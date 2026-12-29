import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import runtime_services as services


class ServiceCosts(unittest.TestCase):
    def test_http_rejects_clients_that_ignore_status_or_body(self):
        with tempfile.TemporaryDirectory() as work:
            program = Path(work) / "client"
            for check in ("response.status == 200", "response.read() == b'*'"):
                program.write_text(f"""#!/usr/bin/env python3
import http.client, sys, urllib.parse
url = urllib.parse.urlsplit(sys.argv[2])
conn = http.client.HTTPConnection(url.hostname, url.port)
conn.request('GET', url.path)
response = conn.getresponse()
if not ({check}):
    print('gilt: assertion failed', file=sys.stderr)
    sys.exit(2)
""")
                program.chmod(0o700)
                with self.assertRaisesRegex(ValueError, "negative"):
                    services.replay(program, "http", False)

    @unittest.skipUnless(os.getenv("GILT_BIN"), "requires a native gilt compiler")
    def test_native_constant_clocks_fail_before_comparison(self):
        with tempfile.TemporaryDirectory() as work:
            for name in ("wall", "monotonic"):
                directory = Path(work) / name
                src = directory.with_suffix(".gilt")
                call = f"clock.{name}_ns()"
                src.write_text(services.source(name).replace(call, "105"))
                subprocess.run(
                    [os.environ["GILT_BIN"], "runtime", src, "--backend", "c", "--out", directory],
                    check=True, stdout=subprocess.DEVNULL, timeout=30,
                )
                services.instrument(directory, name)
                for executable in ("program", "profile"):
                    with self.subTest(name=name, executable=executable):
                        with self.assertRaisesRegex(ValueError, f"{name}: expected ordered readings"):
                            services.replay(directory / executable, name, executable == "profile")

    def test_constant_clock_cannot_pass_both_host_intervals(self):
        with tempfile.TemporaryDirectory() as directory:
            program = Path(directory) / "clock"
            for name, output in (("wall", "105"), ("monotonic", "105\\n105")):
                for profile in (False, True):
                    counts = "echo 'profile 0 0 0 0 0 0 0 0 0 0 0 0' >&2" if profile else ""
                    program.write_text(f"#!/bin/sh\nprintf '{output}\\n'\n{counts}\n")
                    program.chmod(0o700)
                    with self.subTest(name=name, profile=profile), patch.object(
                        time, "clock_gettime_ns", side_effect=[100, 110, 120, 130]
                    ):
                        with self.assertRaisesRegex(ValueError, f"{name}.*120.*130"):
                            services.replay(program, name, profile)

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
        for name in ("stdin", "stdout", "stderr"):
            self.assertEqual(rows[name]["stream_descriptors"],
                             dict(acquired=1, released=1, peak=1, retained=0))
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
        for counts in [b"0 0 0 0 0 0 0 0 0 0 0 0", b"1 0 1 1 1 0 0 0 0 0 0 0"]:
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
