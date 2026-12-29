# Integer cost controls, version 1

## Review budgets

Apply these limits separately to each workload and phase. Review an increase
above the larger of the percentage of the control and the absolute allowance.
Record the cause before accepting a regression.

| Metric | Relative allowance | Absolute allowance |
| --- | ---: | ---: |
| Build CPU, including children | 10% | 5 ms |
| Build elapsed | 15% | 10 ms |
| Build peak RSS | 10% | 2 MiB |
| Solver CPU | 10% | 5 ms |
| Solver elapsed | 15% | 10 ms |
| Solver peak RSS | 10% | 2 MiB |
| SMT input bytes per build | 5% | 512 B |
| Native executable bytes | 5% | 512 B |
| Execution elapsed per input batch | 15% | 1 ms |

Use the median of at least five complete paired rounds on an idle Linux host.
Alternate compiler order and hold the machine, solver, C toolchain, inputs,
contracts and cache limits fixed. Repeat a breach in a second session.
Contended runs are descriptive only. Leave missing metrics unavailable.
Reject the comparison if any proof, build or answer fails, including warmup
and profiling. Compare future widths on identical requests first. Report
proofs and enumerations over different domains separately.

## Controls

Use Split's installed edit workloads with the production C backend. The
graph checks all 256 inputs to each of 24 `u8` functions. Editing the shared
callee changes every answer from 1 to 7. Transfer checks 1,728 requests
against independent integer arithmetic over selected `u64` boundary values
and both authorization states. Double negation preserves the answers.

Start each sequence with an empty 64 MiB native cache. Rebuild unchanged
and then change only the body. Each build checks the same reviewed contracts
and writes a new output directory. Disable the persistent proof cache.
Measure application builds only. Run one untimed sequence before sampling.
Repeat each timed sequence in a fresh directory for profiling.

```sh
export GILT_COST_COMPILER="$GILT_ROOT/target/release/gilt"
python3 -m unittest test_integer_cost
python3 integer_cost.py --compiler "$GILT_COST_COMPILER" --gilt-root "$GILT_ROOT" \
  --rounds 1 > controls.json
```

Set `GILT_Z3` if Z3 is outside `PATH`. The runner aborts on a failure.
It checks each source proof against the source and contract hashes and
compares every executable's output with the workload answers. The timed
pass runs each executable again and checks the answers after timing.

## Control observations

The budgets in `b5a464e` preceded collection. One round on Linux x86-64
used GCC 16.2.1, Z3 4.16.0 and an existing gilt 0.1.0 release binary with
SHA-256 `0a538a78b74768925f3ad167dcf87aa46d1d4cbe46a3eedc179c51a73a3f95b4`.
Its source revision is unknown. All phases passed. A separate negative
test kept the old graph body and detected 1 instead of 7 during warmup.

Timing is unreliable. Linux reported 16% full I/O pressure over the
preceding minute after the run. No paired candidate or idle repetitions
ran, so these observations cannot establish a regression or a speedup.

| Workload | Phase | Build CPU ms | Build elapsed ms | Peak RSS KiB | Executable B | Execution ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Graph | Clean | 454.507 | 448.010 | 57676 | 11168 | 0.652 |
| Graph | Unchanged | 443.798 | 437.987 | 57676 | 11168 | 0.652 |
| Graph | Edit | 435.257 | 429.532 | 57676 | 11168 | 0.652 |
| Transfer | Clean | 144.503 | 141.912 | 57676 | 11168 | 1.103 |
| Transfer | Unchanged | 144.046 | 141.017 | 57676 | 11168 | 0.925 |
| Transfer | Edit | 145.173 | 143.567 | 57676 | 11168 | 1.012 |

Build CPU includes children. Linux `wait4` reports the largest process
RSS in the build tree. Compiler-only CPU and RSS are unavailable.
Execution includes startup, input, output and exit. The native cache
retained zero bytes. The compiler supplied no function reuse count.

| Workload | Phase | Z3 CPU ms | Z3 elapsed ms | Peak RSS KiB | Checks | SMT input B |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Graph | Clean | 374.974 | 396.066 | 33752 | 48 | 25693 |
| Graph | Unchanged | 376.391 | 387.882 | 33752 | 48 | 25693 |
| Graph | Edit | 382.281 | 395.273 | 33816 | 48 | 25693 |
| Transfer | Clean | 73.180 | 74.838 | 34832 | 8 | 63502 |
| Transfer | Unchanged | 79.149 | 81.996 | 34952 | 8 | 63502 |
| Transfer | Edit | 83.877 | 86.969 | 34892 | 8 | 64216 |

The profile pass sums Z3 child CPU, invocation elapsed time and bytes
sent to Z3, excluding version checks. It takes the highest child RSS.
Shared query prefixes count once per transmission. An incomplete check
count leaves all four metrics unavailable. The compiler's `solver_ns`
includes probe overhead. The table uses `solver.elapsed_ns` instead.
The transfer edit added 714 input bytes under the same contracts.
No new widths, hardware counters or compiler rebuilds were measured.
