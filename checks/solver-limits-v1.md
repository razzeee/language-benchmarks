# Solver limits on quantified fill checks

Run on Linux with Python 3, util-linux `prlimit`, `/proc`, gilt, Z3 and cvc5.
Set `GILT`, `GILT_Z3` and `GILT_TEST_CVC5` if the executables are outside
`PATH`. Run these commands from the Split checkout:

```sh
timeout 65 prlimit --as=201326592 python3 solver_limits.py > limits.json
timeout 65 prlimit --as=201326592 python3 solver_limits.py --default-arrays > defaults.json
```

The [first run](solver-limits-v1-default-arrays.json) used cvc5's default
array settings. It rejected the constant array in every attempted query
with a `STORE_ALL` error. The [second run](solver-limits-v1.json) enabled
`--arrays-exp` and repeated both solvers. The table covers the second run.

| Session | Solver | Expected answers | Timeout | Unknown | Session lost |
| --- | --- | ---: | ---: | ---: | ---: |
| Fresh | Z3 | 46 | 2 | 0 | 0 |
| Fresh | cvc5 | 35 | 11 | 2 | 0 |
| Paired | Z3 | 28 | 10 | 0 | 10 |
| Paired | cvc5 | 33 | 7 | 2 | 6 |

Each row covers 48 scheduled queries. Every definite answer matched the
[frozen expectations](quantified-v1.md). Admission and violation count
separately. An unsatisfiable admission means the check is vacuous.
`first_failure` gives the smallest size with a missing, incomplete or
unexpected answer for each goal, case and query kind. Absent keys passed
all four sizes. `disagreements` lists opposing definite answers only.
Neither run ranks solvers or estimates uncertainty. Each query has one
sample per configuration on a host with little free memory and full swap.

The runner checks the frozen manifest before timing. Both solvers receive
the same SMT-LIB. They run serially and alternate which goes first per
case. Fresh processes read one standalone query. Paired processes share
the declarations and assumptions, with separate push/pop scopes for
admission and violation. An echo marks the end of admission. If admission
times out, fails or gives a malformed response, the runner records
`session_lost` with null measurements for violation. `unknown` keeps the
session open. Memory diagnostics count as `resource_failure`. Other
nonzero exits count as `process_failure`. Extra or missing answers on a
successful exit count as `malformed`.

Each process has a 192 MiB virtual address limit. Each timed query has a
250 ms wall deadline. `elapsed_ms` includes process startup on the first
query and shutdown on the last. Killing and reaping a process can take
the measurement past the deadline. `peak_kib` is the process high-water
RSS through that query, read from `VmHWM` at the echo and `wait4` on exit.
It can include launcher memory. A paired violation includes the earlier
admission's peak.
