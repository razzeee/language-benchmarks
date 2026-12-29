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
