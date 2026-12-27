# Native edit costs

On Linux x86-64, put a release build of gilt with native function caching,
GCC and Z3 on `PATH`. Run `python3 native_edit.py receipt.json --rounds 3`
with a new output path. Use `TMPDIR` to choose the scratch filesystem.

Both backends build the same verified source against one baseline. Each
round starts with empty native caches, rebuilds unchanged, then changes
one function body. The OS page cache stays warm. The C backend invokes
GCC on each build. The direct backend can reuse unchanged functions.
Before timing, Split runs one warm-up sequence per backend with a fresh
64 MiB cache. It checks both executables
against independent answers for every byte. It checks timed outputs too.

Each sample covers one build command. Execution checks and baseline
creation fall outside the timer. `solver_ns` is the compiler's
`proof.solve` wall time, including solver startup and communication.
Split collects this time and `functions_reused` in a separate profiled
sequence with the same inputs and an independent 64 MiB cache. It checks
the source and output digests against the unprofiled sequence. Do not
subtract `solver_ns` from `elapsed_ns`. CPU seconds include user and system time for
the compiler and waited-for children. Linux `wait4` reports the largest
individual peak RSS in KiB. Artifact and retained cache sizes count
logical file bytes. They exclude temporary files and filesystem overhead.

## Installed compiler comparison

Use a Linux x86-64 stage, a production binary and a checkout with the
reviewed transfer examples. Choose a new receipt path outside both repos.

```sh
python3 installed_edit.py "$HOME/installed.json" --rounds 3 \
  --stage "$STAGE/gilt" --production "$(command -v gilt)" \
  --gilt-root "$GILT_ROOT"
```

Split tries C and direct builds with each compiler. It checks the hashes of
the transfer source and JSON contracts before changing the debit body to
negate its condition twice. It samples 432 boundary cases across four
functions. The graph has 23 callers of one helper. The edit changes the
helper's answer from 1 to 7 under the same upper bound. Split checks every
byte input for all 24 functions.

Each route gets one checked warm-up. Split reverses the order each round.
Timed and profiled sequences start with separate empty cache directories
and the same 64 MiB native cache setting. The standalone stage ignores this
setting. Split removes inherited proof cache and profiling settings. A
failed check drops the sequence, records the failure and stops that route
for the workload. An unsupported direct signature during warm-up skips the
comparison. Other failures cause a nonzero exit after the receipt is saved.

`retained_bytes` counts one output directory and its current cache.
During profiling Split samples logical bytes under the build scratch
directory, excluding the published output, with a 1 ms pause between
scans. `temporary_peak_sampled_bytes` can miss short-lived files and
includes staged outputs. A null value means no bytes were observed.
Production reports `proof.solve`. For the standalone stage Split times
the Z3 subprocess through `GILT_Z3`. These timers cover different work.
Only production reports function reuse when the backend supports it.
