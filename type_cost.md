# Type costs, version 1

## Review budgets

Use the [integer control budgets](integer_cost.md#review-budgets) for each
shared variant against `shared-u8`. Compare medians within each phase. A
breach requires an increase above both allowances and at least five complete
pairs. Repeat a breach in a second idle session before calling it a regression.
Record the metric, phase, medians, limit and cause. Discard performance
conclusions from contended sessions. A null breach means the sample count
or counters were insufficient.

The string caller must retain zero requested bytes after release. Review
peak requested allocation above 36 bytes on Linux x86-64: eight bytes of
kept input, an eight-byte link, a ten-byte join and a ten-byte owned copy.
An observed leak or failed assertion invalidates the run.

## What the samples cover

The shared graph uses the 24 functions from the integer control. Only the
input type varies. The runner checks both source revisions against the graph
for that width before sampling. Each contract restricts `x` to 0 through 127.
The runner checks all 3,072 calls for each signed and unsigned width. Every answer must
be 1 before the shared callee edit and 7 afterwards. Only these workloads
enter `comparisons`.

The `full-` workloads prove contracts over the declared domains without
the shared graph restriction. Their execution samples have different sizes:

* The original `u8` graph and its `i8` variant each run all 6,144 calls.
  Wider types run the endpoints, their nearest interior values, zero and
  127, with duplicates removed.
* Each float policy adds one at its precision's rounding boundary. The
  four requests cover the tie, its successor, positive infinity and NaN.
  Double negation of the finite guard must preserve all four answers.
* The string library prepends `x` before slicing. The edit changes `x` to `y`.
  Split checks all six bytes of the three-scalar prefix, including the NUL
  and the four-byte emoji, in both builds. The pinned gilt native caller
  checks ownership after releasing the input, malformed text, allocation
  limits and 1,000 cycles of joins, owned emoji slices, empty terminal
  slices and releases. Its timed batch includes setup and error checks.
  A separate build of the generated C with
  wrapped `malloc` and `free` checks forced allocation failures and reports
  peak live bytes during the loop and retained bytes after final release.
  These counts exclude allocator overhead. They do not measure process RSS.

## Collection

Use an idle Linux x86-64 host with GCC, Z3 and a rebuilt release compiler.
Set `GILT_ROOT` to the matching checkout and `GILT_TYPE_COMPILER` to the
absolute binary path. Set `GILT_Z3` to the solver path if needed.

```sh
export GILT_COST_COMPILER="$GILT_TYPE_COMPILER"
python3 -m unittest -v test_integer_cost test_type_cost
python3 type_cost.py --compiler "$GILT_TYPE_COMPILER" --gilt-root "$GILT_ROOT" \
  --rounds 1 > type-check.json
python3 type_cost.py --compiler "$GILT_TYPE_COMPILER" --gilt-root "$GILT_ROOT" \
  --rounds 5 > type-idle-1.json
```

Use a fresh output name for every session. Verify exit status zero, empty
`failures`, seven comparisons and 114 sample rows per round. Each workload
gets a validation pass before timing. The runner reverses workload order
each round. Each timed or profile sequence starts with an empty 64 MiB
native cache and no persistent proof cache. The three phases are clean,
unchanged and body edit. Every phase checks tool identity, source proof,
reviewed contracts, artifact hashes and executable answers. A failed or
inconclusive build or wrong answer stops collection and cancels comparisons.

Timed rows record build CPU including children, elapsed time, largest
process RSS, binary size and elapsed execution including startup and I/O.
`retained_disk_bytes` counts files. Profile rows record Z3 CPU, elapsed
time, peak RSS and SMT bytes under `solver`. A missing or mismatched query
count leaves those metrics null. The compiler's `solver_ns` includes probe
overhead. Compiler-only CPU and RSS and hardware counters are unavailable.

## Rebuilt compiler preflight

The [preflight receipt](results/type-cost-v1-preflight.json) covers one
warmup and one round under contention. The gilt checkout at `9d1507d9` had
tracked ticket changes. The same binary matched the smoke workload in all
three rounds alongside Blood, Rust and C.

All 19 workloads completed both passes without failures. The source and
output hashes matched the expected revision in all 114 rows. Each string
profile peaked at 36 requested bytes and retained zero after 1,000 cycles.
All seven shared comparisons had one pair per metric. All 189 breach fields
were null. This run supports no performance or budget conclusion.

All 57 profiles reported solver metrics, but `functions_reused` was null
throughout. The three timed string rows omit `cache_bytes` and
`retained_disk_bytes`.

The receipt identifies the original `workloads`, `samples` and `comparisons`
by the SHA-256 of each field encoded with
`json.dumps(value, sort_keys=True, separators=(",", ":")).encode()`.

## Five paired rounds under contention

The [five-round receipt](results/type-cost-v1-contended.json) covers a separate
release build at `6d217210` with tracked ticket changes. Its binary matched
the three-round smoke run. The workload hash matches the preflight. The
compiler hash differs, so the two sessions remain separate.

After one warmup, all 19 workloads completed five rounds with no failures.
All 285 timed rows and 285 profile rows matched the expected compiler,
source and answer hashes. The receipt gives five-sample medians for each
workload and phase. Each array follows the column list for its pass.

For `shared-u8`, the timed medians were:

| Phase | Build CPU (ms) | Build elapsed (ms) | Peak RSS (KiB) | Binary (bytes) | 3,072 calls (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clean | 446.961 | 440.534 | 67,856 | 11,168 | 0.739 |
| No-op | 432.602 | 425.765 | 67,856 | 11,168 | 0.665 |
| Edit | 428.498 | 421.508 | 67,856 | 11,168 | 0.650 |

Separate `shared-u8` profiles recorded median Z3 elapsed times of 379.415,
369.265 and 367.639 ms in phase order. Each phase had medians of 48 queries,
55,957 SMT bytes and 33,880 KiB peak Z3 RSS. All 285 profiles reported
solver metrics. None reported `functions_reused`. The 15 timed string rows
lacked cache and retained disk sizes. All 15 string profiles peaked at 36
requested bytes and retained zero after 1,000 cycles.

Only the seven shared variants entered comparisons. All 189 metrics had
five pairs and no arithmetic flags. Contention rules out a performance
claim or budget decision. Collect five fresh pairs on an idle host and
confirm any breach in a second idle session.
