# Scanner byte ranges

Set `GILT_ROOT` to the absolute path of a gilt checkout and `GILT_SCAN` to
the installed stage's `scan` executable. Record the checkout revision and
`rustc --version` with the receipt.

The [archived run](../results/scanner.json) used gilt revision
`0f94224bedb75aec48e11223e1b1a6d2d2098010` for the Rust probe and
`rustc 1.100.1 (20ddd0171 2026-11-25)`. The installed stage's `scan.gilt`
matched that checkout byte for byte.

```sh
export GILT_ROOT GILT_SCAN
mkdir -p run
export RUST_SCAN="$PWD/run/rust-scan"
rustc --edition 2024 checks/scanner.rs -o "$RUST_SCAN"
python3 scanner_comparison.py run/scanner.json --installed "$GILT_SCAN" --rust "$RUST_SCAN"
python3 -m unittest test_scanner_comparison
```

The probe runs the generated Rust loop that gilt includes in `syntax::scan`.
Both programs share the scanner rules. Each must match the hand-written
events in `scanner_comparison.py` independently. This checks lexical events
through the first error. It excludes parser recovery and diagnostic wording.

Each event is `[start, end, kind]` with zero-based UTF-8 byte offsets and
an exclusive end. Kinds are token (0), comment (1), missing BigInt suffix
(2), invalid quoted string (3) and unexpected character (4).

Both programs receive a file path and two flags, web and runtime. For a
stage with limited support, specify e.g. `--installed-dialects pure`.
Excluded dialects remain in the receipt as unsupported. Command failures,
unsupported cases and mismatches all give a nonzero exit.

For differing event streams, the runner repeats both commands and tries
single character deletions until none preserve the first differing event
kinds and byte offset differences. Each accepted deletion must reproduce
twice. `reduced` is null if replay disagrees with the initial run. Only
the original input has trusted expectations.
