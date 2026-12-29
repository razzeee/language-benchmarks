import os
import sys
import unittest
from unittest.mock import patch
from subprocess import CompletedProcess

import packet_storage


class PacketStorage(unittest.TestCase):
    def test_packet_diagnostic_is_versioned(self):
        old = b"gilt: index out of range\n"
        new = b"gilt: invalid byte 256 at offset 172\n"
        for protocol, error in [("packet-storage-v1", old), ("packet-storage-v2", new)]:
            with self.subTest(protocol=protocol), patch.object(packet_storage, "CASES", [
                ((0, 17, 42, 91, 256, 0, 0), None),
            ]), patch("subprocess.run") as run:
                run.return_value = CompletedProcess([], 2, b"", error + b"profile 1 2 3 4 5 6\n")
                self.assertEqual(packet_storage.replay(["reader"], profile=True, protocol=protocol), [
                    dict(allocations=1, copies=2, copied_bytes=3, peak_bytes=4,
                         live_at_output_bytes=5, retained_bytes=6)
                ])
                run.return_value = CompletedProcess([], 2, b"", new if error == old else old)
                with self.assertRaisesRegex(ValueError, "stderr"):
                    packet_storage.compare({"reader": ["reader"]}, {}, protocol=protocol)

    def test_bad_reply_stops_before_profiling_or_timing(self):
        for program, field in [
            ("import sys; sys.stdout.buffer.write(b'\\x08[\\x62')", "stdout"),
            ("import sys; sys.stdout.buffer.write(b'\\x08[\\x63'); sys.exit(2)", "status"),
        ]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                packet_storage.compare({"reuse": [sys.executable, "-c", program]}, {})

    @unittest.skipUnless(os.getenv("GILT_BIN") and os.getenv("GILT_ROOT"), "needs gilt")
    def test_packet_costs(self):
        report = packet_storage.run()
        copy, reuse = report["copy"], report["reuse"]
        self.assertEqual(copy["workload_sha256"], reuse["workload_sha256"])
        for reader in (copy, reuse):
            self.assertEqual(len(reader["elapsed_ns"]), 2)
            self.assertTrue(all(ns > 0 for ns in reader["elapsed_ns"]))
            self.assertEqual(len(reader["profile"]), 8)
            self.assertEqual([p["retained_bytes"] for p in reader["profile"]], [0] * 7 + [6])
        self.assertEqual(copy["profile"][0], dict(
            allocations=3, copies=1, copied_bytes=2, peak_bytes=9,
            live_at_output_bytes=3, retained_bytes=0,
        ))
        self.assertEqual(reuse["profile"][0], dict(
            allocations=2, copies=0, copied_bytes=0, peak_bytes=6,
            live_at_output_bytes=6, retained_bytes=0,
        ))
        self.assertEqual(reuse["profile"][2], dict(
            allocations=3, copies=1, copied_bytes=3, peak_bytes=11,
            live_at_output_bytes=8, retained_bytes=0,
        ))
