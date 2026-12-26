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
