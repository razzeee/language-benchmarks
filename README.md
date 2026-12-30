# Language benchmarks

[Compare the latest results on Split](https://razzeee.github.io/language-benchmarks/).

Open [Split](results/index.html) in a browser to compare all measured targets for a workload. Scroll across the table for more measures. Choose Native or Web to narrow the publication policy results. Select a chart row to set the baseline. In Agent trials, open Compare two targets below the chart to choose a pair. The JSON download includes the current measure, filter and baseline. Split runs offline with embedded [Space Grotesk](SpaceGrotesk-OFL.txt), [Inter](Inter-OFL.txt) and [JetBrains Mono](JetBrainsMono-OFL.txt). The [tables](results/report.md) cover local compiler and runtime tests, archived agent trials and the targets published on [Blood's website](https://blood-lang.org/). The runner calls compiler executables and checks their output independently.

## Native backend decision

Open [Native builds](results/index.html#compiler) or the
[tables](results/report.md#native-backend-decision). Keep C as the default.
Direct reduced build time and program size on the supported cases.
C handled all three small workloads and had the shortest mean block time.
Changing the default requires separate approval.

Choose a compiler, timing method and workload in Native builds. The warm
process run reads 4,096 bytes of replies to repeated copies of the first
request before starting the timer. It then submits the block. The timer
includes the remaining warm-up output, pipe I/O and process exit. The
historical run supplied all three blocks before timing the middle read.
The child could have processed some requests already. Neither measure
isolates CPU time.

Regenerate both views offline from the saved [receipt](results/compiler.json):

```sh
python3 report.py results > results/report.md
python3 dashboard.py results
python3 -m unittest test_compiler_decision
git diff --exit-code -- results
```

The receipt retains the historical matrix in `backends` and the warm process
matrix in `fresh`. It includes paired edit rounds and separate profiles,
workspace notifications through restoration and idle, command RSS, cache
recovery and the solver failure reports. `candidate` holds the rejected
experiment separately. Its results never enter the backend comparison.
`original_sha256` identifies the original files. Split checks the paired
measurements against those hashes after removing the five added identity
fields from the baseline runs. The historical matrix has a separate digest
for its portable copy because a tool path was removed.

To collect independent measurements, use Linux x86-64, Split `0162b2b`
for the warm process matrix or `0ab035a` for the historical runs,
and gilt `871d064` with the tools listed in the receipt. Set `GILT_ROOT`
to the absolute compiler checkout and `GILT_Z3` to Z3 4.16.0. Use a new
executable scratch directory as `TMPDIR`. From Split, run:

```sh
mkdir run
(cd "$GILT_ROOT" && cargo build --release --locked --bin gilt &&
  bootstrap/gilt bootstrap "$TMPDIR/stage")
export PATH="$GILT_ROOT/target/release:$PATH"
python3 compiler_backends.py --root "$GILT_ROOT" --stage "$TMPDIR/stage/gilt" \
  --shape fan-out --size 10 --seed 7 --rounds 2 --timeout 60 > run/backends.json
python3 compiler_timing.py --shape fan-out --size 100 --seed 7 --timeout 15 \
  --backends c --rounds 2 --warmups 1 > run/timing.json
python3 compiler_memory.py --shape fan-out --size 100 --seed 7 --timeout 15 > run/memory.json
python3 compiler_disk.py --shape fan-out --size 10 --seed 7 --timeout 15 > run/disk.json
```

Run each command alone. Compare the compiler and stage digests before
pooling any observations. Keep new receipts separate. The 100-function
project measurements use different inputs and commands from the 10-function
backend comparison. Neither measures larger applications.

The separate `large` receipt records attempts with Split `6121794`:

```sh
timeout 35 prlimit --as=536870912 --fsize=16777216 -- \
  python3 compiler_corpus.py --sizes 1000 5000 --timeout 3 > run/scaling.jsonl
```

The run also checked scratch usage every 50 ms against a 64 MiB limit.
The command exits nonzero. Both chains exceeded the compiler's call depth
limit and the other four builds timed out. No smaller workload replaced them.

## Dashboard code

[gilt](dashboard.gilt) decides which targets to show, classifies output parity and advances the table sort order. The [views](views.gilt) write the receipt description and accessibility attributes. The [JavaScript host](dashboard.js) supplies the elements and draws the charts. The offline build embeds the [compiled module](dashboard.mjs), so viewing results needs no compiler or network.

After editing the gilt source, use a fresh output directory:

```sh
gilt build dashboard.gilt --baseline dashboard.contracts.json --target web --out run/web --view views.gilt
cp run/web/program.mjs dashboard.mjs
sha256sum dashboard.gilt views.gilt dashboard.contracts.json dashboard.mjs > checks/dashboard.sha256
python3 dashboard.py results
python3 -m unittest -v
```

The public CI job checks the recorded source, contract and module hashes. It tests all 280 inputs of the compiled module in Node and checks that the report and dashboard regenerate without changes. With gilt and Z3 available, the tests also rebuild the module against its trusted contracts and compare the emitted bytes.

## Reproduce a run

For the basic publication check, run `python3 smoke.py --gilt-root ../gilt`
with your compiler checkout. This builds the locked release, records its
Git revision, tracked change status and binary hash, then runs the existing
benchmark. All four languages must match every input in all three rounds.
Use `--output FILE` for a new receipt or read the temporary path it prints.

Use Linux x86-64 with Python 3.11 or newer and GNU time at `/usr/bin/time`. The C Fannkuch build requires x86-64-v3. Put the compilers you want to test on `PATH`. See [the recorded tools and commands](results/local.json) for versions and flags. The Python scripts use the standard library. The first run downloads pinned files from GitHub and verifies their SHA-256 digests before use. Review upstream sources before executing them. Temporary directories isolate builds but provide no sandbox.

```sh
python3 -m unittest -v
mkdir run
python3 bench.py run/local.json
python3 loops.py run/loops.json
python3 scale.py run/scale.json
python3 blood.py targets run/blood-targets.json
python3 blood.py grep run/grep.json --gilt
python3 agents.py --trials results/agents.json run/agents.json
python3 report.py run > run/report.md
python3 dashboard.py run
```

Use a new directory for each run. For a smaller comparison, run `python3 bench.py policy.json --tasks publish --languages gilt blood rust c --rounds 3`. Missing tools and absent adapters get separate rows. A failed build, timeout or wrong answer excludes that target's timings and causes a nonzero exit. The grep comparison stops on any mismatch.

* gilt needs the release compiler, Z3 on `PATH` or `GILT_Z3`, and a C compiler for native builds. Blood needs Clang and LLD with `wasm-ld`. Both web targets use Node. Blood native also uses GCC for its host.
* Other executable targets use Rust, Verus with its solver, GCC, G++, Go, TypeScript with Node, Elm with Node, or `valec`. Cache `elm/core` 1.0.5 and `elm/json` 1.1.3 first. The recorded Valen build includes container setup, Clang 21 and the compiler's builtins. The tool identifier is the container image digest. Valen has no separate check here.
* Roc, Bend, Lean and Mojo have check commands only. Mojo emits an object. Lean was unavailable for this run. Rattle has no adapter.
* The regex test needs at least two of `bgrep`, `rg`, GNU `grep` or an executable passed via `--candidate PATH` that accepts ripgrep's `-j1 PATTERN FILE`. To rebuild `bgrep`, use [Blood v0.0.21](https://github.com/anomalyco/blood/tree/v0.0.21) and its matching compiler. In that checkout, set `BLOOD_STD_STORE=0`, `BLOOD_OBJ_CACHE=0`, `BLOOD_CPU=x86-64-v3` and `BLOOD_JOBS=2`. Run `blood --db "$DB" load --stage-only .` then `blood --db "$DB" --frozen build --release bgrep.main -o "$BIN/bgrep"` with a fresh absolute database path and a directory on `PATH`.

## What the numbers mean

`publish` accepts a result only when the request is active and the ticket equals the current epoch. The runner enumerates both active states and all pairs of bytes. It checks exact stdout against 131,072 independent answers before and after reversing the equality operands. gilt's trusted contract stays fixed. Verus proves its postcondition. The tests cover the executable on this domain. They provide no proof of compiler correctness.

Each round shuffles targets with a recorded seed. Checks and builds start in separate fresh project directories. Global caches, including Go's build cache, and the OS page cache can stay warm. Checks run once, again without a change, then after the edit. gilt's `samples` with no examples checks parsing and types. The separate `prove` timing uses the edited source. gilt and Verus builds include proof. Other commands vary in scope, including `go vet`, C syntax checks and Rust metadata emission.

The runner measures the edited executable after validation. Startup, parsing, host calls and output can dominate the policy itself. Node runs JavaScript and WebAssembly outside a browser. Artifact bytes include listed hosts and libraries, excluding installed runtimes. Workspace bytes sum regular file lengths after the initial build, including local databases. Neither measure covers global caches or installed tools.

Wall time includes GNU time and process startup. A multistep build sums wall times and takes the largest reported peak RSS. This can undercount concurrent processes. The timeout is 120 seconds per command. With ten rounds the nearest-rank p95 is the slowest sample. Inspect the raw samples for outliers. This shared host lacked hardware counters and locked clocks, so local ratios cannot establish a win under Blood's publication criteria.

`scale.py` adds independent functions to one policy file. It measures clean checks and an edit to the final function, then requires a diagnostic naming an undefined identifier there. The recorded sizes use five shuffled rounds. This measures repeated declarations. It cannot predict whole-application compilation or proof time.

Fannkuch uses [the pinned Blood and C programs](https://github.com/anomalyco/blood-benchmarks/tree/0e90979cd3e180ba52350dc0aea21c9154237f90/benches/clbg-kernels/fannkuch-redux) and [gilt](kernels/fannkuch.gilt). For N = 10 the checksum is 73196 and the maximum is 38 flips. The regex test regenerates Blood's 500,000-line log and derives matches from numeric fields. It verifies both SHA-256 digests and compares every output byte over three warmups and ten alternating rounds. The reference output also matched the published BLAKE3 digest.

Both gilt kernels need `gilt runtime` and GCC on Linux. They use checked arithmetic and indexing without proof. The [log scanner](kernels/log.gilt) recognizes only the exact benchmark pattern and rejects other patterns. The runtime reads blocks and scans for newlines. Where SSE2 is available, it checks the first and last bytes of 16 candidate positions at once for short literals, then compares each candidate in full. Use `--gilt` to include it. Its one build observation appears in the receipt separately from execution.

`loops.py` compares the same [prefix reversal](kernels/reverse.gilt) with and without `gilt runtime --verify`. Each round shuffles the two builds. The runner checks the source hash, proof status, generated C and nine boundary cases before timing a tenth input. The verified build includes Z3. The separate proof measurement excludes GCC. Both executables retain runtime checks. The receipt records the set of executable hashes. The measured execution includes process startup.

The program initializes the selected prefix with ascending indices, reverses it and checks one arbitrary position. The proof covers all valid pairs of u64 arguments. It establishes both loop invariants and termination, including the empty and odd-length cases. This isolates an operation used in Fannkuch. The complete permutation algorithm still runs with runtime checks alone. Omit `loops.py` when gilt or Z3 is unavailable.

The report and dashboard prefer `kernels.json` for Fannkuch and `log.json` for log search when present. Each includes fresh competitor measurements. The earlier `grep.json` predates gilt's runtime mode. The gilt compiler uses GCC with `-O1` for the policy runner and `-O2` for runtime programs. Both use `-pipe -s`. The resulting binaries omit symbol tables. Other compilers use their recorded flags, so artifact sizes reflect those choices too.

`blood.py targets` extracts 25 runtime comparisons from [Blood's pinned receipts](https://github.com/anomalyco/blood-benchmarks/tree/a093f1b164ce82a11b5e2d418816631dace3a19e/results/v0.0.17) and three gzip sizes from [the site's WebAssembly data](https://github.com/anomalyco/blood/blob/v0.0.21/site/wasm-sizes.json). Those timings are per pass. The [full catalog](results/catalog.json) records whole commands, including noisy and disqualified rows. An unchecked result has no confirmed output parity.

## Additional local runs and upstream receipts

Use an unmodified [benchmark checkout](https://github.com/anomalyco/blood-benchmarks/tree/0e90979cd3e180ba52350dc0aea21c9154237f90) at `UPSTREAM` and Blood 0.0.21 sources at `BLOOD_SRC`. Run these before generating the report and dashboard:

```sh
python3 catalog.py "$UPSTREAM" run/catalog.json
python3 search.py "$BLOOD_SRC" run/search.json
python3 million.py run/million.json
python3 verification.py run/verification.json
python3 json_stream.py "$JSON_DIR" run/stream.json
```

### Rebuild the comparative studies

Choose [Studies](results/index.html#studies) to filter solver sessions by
array configuration, tagged calls by route or Blood suites by local parity.
Unchecked, failed and disqualified commands remain under exclusions.
The CSV and station fixtures compare gilt with Python. Neither establishes
local Blood parity.

The offline builds read the [quantified cases](checks/quantified-v1.md)
and both [solver runs](checks/solver-limits-v1.md) from `checks/`.
They read `csv.json`, `csv-replay.json`, `stations.json`, `tagged.json`,
`models.json` and `scanner.json` from the directory passed to `report.py`
and `dashboard.py`. Use a fresh directory for new runs. Save the output of
`python3 models.py` as `models.json` and follow the
[scanner instructions](checks/scanner-v1.md) for `scanner.json`.
The archived CSV runs used different gilt binaries. Compare each pair
within its own run. `stations.json` records a skipped full request.
`stations-reduced.json` covers 70,000 rows. `tagged.json` lacks validation
records, so the tables omit its timings. `tagged-replay.json` records six
rounds with 128 blocks and pairs each tagged batch with the scalar batch
for the same route and use.

### Check local CSV decoding

Run `python3 csv_comparison.py run/csv.json --rounds 10 --copies 10000`
with gilt on `PATH`. Each copy has three ASCII records with three fields.
The fixture uses commas, double quotes, doubled quotes, LF and CRLF.
Both parsers must preserve embedded line endings and empty fields. Split
checks the exact bytes with NUL after each field and byte 30 after each row.
For each malformed input, the parser must emit no complete row and end
its output with byte 31.
The checks cover unclosed quotes, text after a closing quote and wrong
field counts.

Only the valid input runs in timed rounds. Split alternates command order
and checks every output again. Times include startup, file reads and output.
This fixture compares gilt with Python's strict CSV reader. It does not
reproduce the upstream Blood workload.

### Check local station aggregates

Run `python3 station_comparison.py run/stations.json --rounds 10 --rows 70000`
with gilt, `prlimit` and GNU time installed. This reduced 1BRC comparison
repeats seven valid ASCII records across three two-letter station names.
It covers neither malformed rows nor the upstream distribution of keys.

Split computes each station's count, minimum, maximum and mean from a
separate list of integer tenths. Halfway cases round toward positive
infinity. Both gilt and Python must match every station before timing
starts and in each alternating round. Times include process startup,
file reads and sorted output.

Each command gets 64 MiB of address space, 10 CPU seconds and 120 seconds
of wall time. Requests above one million rows, including `--rows 1000000000`,
produce a skipped receipt before compilation or input generation.

### Compare retained inventory storage

Set `GILT_ROOT` to a gilt checkout and `GILT_BIN` to its Cargo compiler.
Run `python3 inventory_storage.py` with GCC available. Split checks the
result, capacity and sorted contents after each of 18 requests against
two fixed arrays. A mismatch stops the run before it reports byte counts.

The map retained 0 bytes at first, 9 after the first add, 18 after the
second and 27 after the third. It kept all 27 bytes after the last removal.
The fixed arrays reserved 27 bytes throughout. These counts cover entry
storage only: each map slot holds an eight-byte SKU and a one-byte count.
They exclude metadata, allocator overhead and temporary copies during growth.

### Compare packet storage

On Linux with GCC and GNU ld, set `GILT_ROOT` and `GILT_BIN` as above and
run `python3 packet_storage.py`. The C reader copies the selected header
into a new reply. The gilt example reuses its buffer. Both start with two
three-byte buffers and an eleven-byte budget. Choosing the left header
releases the right buffer before growth. Each reader must match fixed
reply bytes, diagnostics and exit codes before profiling or timing.

The default `packet-storage-v2` checks that the invalid packet reports
byte value `256` at source offset `172`, the assignment to `right[1]`.
Use `python3 packet_storage.py --protocol packet-storage-v1` with the
older compiler to check the original `index out of range` diagnostic.
Both versions use the same eight packets.

Each row covers one fresh process in packet order. Split hashes the compact
JSON array of argument lists. Separate builds wrap `calloc`, `free`,
`memcpy` and `fputc` with GCC builtins disabled. Counts cover successful
buffer allocations and explicit copies, including growth. Peak bytes count
overlapping capacities. Live bytes measure capacity at the first output
byte, or zero if there is no output. Retained bytes measure capacity still
allocated at process exit before OS cleanup. The invalid byte traps with
both inputs allocated. These counts exclude allocator overhead and I/O.

`results/packet-storage.json` records a local v1 run under contention. The
example came from gilt revision `e69681c1`. The existing compiler's source
revision was unknown, so the report identifies the binary by SHA-256.
Each elapsed sample includes process startup, pipe I/O and checks for all
eight packets with profiling disabled. The second round reverses reader
order. These two samples cannot establish a speed difference.

In the [v2 run](results/packet-storage-v2.json), reuse avoided a two-byte
copy on each of the first two packets. On the next five, growth copied
three bytes each time. Both readers retained six bytes on the invalid
packet and zero on the other seven. I/O contention limits what the two
timing samples can tell us. See the [shared release build](runtime_services.md#release-build)
for the compiler revision and digest.

### Compare two-source search modes

Set `GILT_BIN` to the native gilt compiler and run `python3 search_modes.py`
on Linux with GCC. Each source supplies a one-byte success flag and a
one-byte station ID. The sequential program checks the replies inline.
The task program moves each reply to a child that checks the flag and
yields before returning the ID. It runs with one cooperative worker or
at most two native workers. The parent joins in source order.

Before timing, every executable must return `7, 3` and `17, 29` in order
on separate inputs. Cancellation must keep the previous result `42`.
The cancelled children trap if dispatched. Split checks stdout, stderr
and exit status again on the measured cases.

`results/search-modes.json` records one local sample per mode under
contention with GCC 16.2.1 at `-O0`. The SHA-256 identifies the debug
compiler. Its exact source revision was unavailable. The samples cannot
establish a performance difference.

* Throughput is one successful search divided by wall time, including
  process startup, pipe I/O and exit. It excludes compilation and profiling.
* Cancellation latency uses the monotonic clock in a separate build.
  It starts before skipping sequential work or cancelling both pending
  children and ends after buffer cleanup. No host request is in flight.
* Queue depth counts pending children before dispatch or cancellation.
  The sequential program has no queue.
* Admitted and retained bytes count buffer capacity charged to the gilt
  budget at admission and after cleanup. They exclude thread stacks,
  allocator overhead and other process memory.

The probes depend on the generated C declarations for `admitted` and
`drained`. Split refuses a changed layout. These observations cover
scripted replies only. They do not measure browser or HTTP latency.

### Compare inventory lookup specializations

On Linux x86-64 with GCC, set `GILT_ROOT` and `GILT_BIN` as above and run
`python3 inventory_specialization.py`. The `samples` comparison checks
four lookups with two payload types. It expects six distinct instances
for the generic source and zero for the concrete functions. The elapsed
time includes parsing, type checking and running the examples.

gilt cannot export generic functions. The native comparison builds two
concrete functions in each library. One uses four record and enum
specializations. The control declares each type separately. Split checks
the tags and payloads for all four calls and reports `libprogram.so`
bytes alone. The fixed arrays above measure retained storage separately.

Split checks counts in a separate run before timing one fresh process
with profiling disabled. Native build
time includes GCC and publication. File caches and machine load can vary.
These checks do not measure native generic function size or establish
a speed difference. No timings or artifact sizes have been recorded yet.

### Compare scalar and tagged calls

Run `python3 tagged_calls.py run/tagged.json --rounds 5 --repeats 4096`
with gilt, Z3, GCC and Node. Each block has nine inputs. The scalar function
maps 1 to 255 and preserves other values. The `Option<u64>` and
`Result<u64, u8>` functions return `None` and `Err(255)` at 1. Immediate
matches recover the scalar answer. Escaping calls retain each raw result
until the batch ends. Split checks every output against Python integers
before timing any route and after each timed or profiled batch. The checks
distinguish `Ok(255)` from `Err(255)` and cover payloads through `2^64 - 1`.
The five warmup batches reuse the output buffer and go unchecked.

Startup covers a fresh process through exit, including module loading.
Steady samples time one batch of calls and stores after five warmup batches.
Split reverses the order each round. The native client compiles the emitted
C with `gcc -O2`. Node calls the JavaScript and Wasm exports. Compare within
each route because the host conversions and runtime checks differ.

Separate Node processes measure the change in V8 `total_allocated_bytes`
over one batch. This includes host allocations and counter overhead. It
cannot identify which objects the optimizer removed. Native rows and Node
versions without the counter report unavailable bytes as `null`.

### Compare the cost of a completed run

The search and JSON tables pair each tool's elapsed time with gilt's in the
same randomized round. The report takes the median of those ratios.
For the confidence interval, discard the same number of observations from
each end of the sorted ratios. Choose the largest count that leaves at most
2.5% in each tail of a fair binomial distribution. With ten independent
rounds, the second and ninth observations give 97.85% coverage for a
continuous population median. Shared machine load can correlate rounds.
The intervals describe individual comparisons, without correction for
multiple comparisons. Repeat close calls on a quiet machine.

New search and JSON runs record child user and system CPU time together in
milliseconds, including the timing wrapper. Workers can consume more CPU
time than the elapsed time. Only enable `SPLIT_ENERGY=1` with authorization
to read package counters. Set `SPLIT_PACKAGE_MAX_WATTS` to a documented
upper bound in whole watts for any one package, including short bursts.
Leave collection disabled if you cannot establish that bound. Both commands
require readable
[Linux powercap](https://docs.kernel.org/power/powercap/powercap.html)
package counters. The runner sums package joules per invocation and skips
nested domains to avoid counting the same energy twice. If a counter stalls,
disappears or refuses access, the report gives the reason and omits joules
for every tool in that task. It keeps timings for validated runs.

The default reader opens each counter directly. On a dedicated host where
an administrator has independently authorized passwordless `/usr/bin/cat`
for the exact package `energy_uj` paths, set `SPLIT_ENERGY_READER=sudo-cat`
alongside `SPLIT_ENERGY=1`. The reader uses noninteractive sudo only for
those files. Keep the runner unprivileged. Avoid wildcard permissions or
general access to `cat`. The reader stops on denial. Check access first:

```sh
SPLIT_ENERGY=1 SPLIT_ENERGY_READER=sudo-cat python3 -c 'from efficiency import counters, packages; print(counters(packages()))'
```

Receipts identify the reader. Its child CPU time and elapsed time are
excluded from the command measurements. Package energy includes overhead
between counter reads. Compare runs using the same reader and avoid the
subprocess reader for short samples.

Measure on an idle, dedicated host. Package readings include other processes
and exclude some system components. Receipts record the initial one-minute
load average, validated run count and counter interval including both reads.
Split rejects intervals where the power bound allows a full counter range
of energy, even if the reading increased. A decrease within a shorter
interval counts as one wrap. Split also rejects changes above the bound.
For JSON, keep the same `--iterations` for all tools
and divide joules by that count for energy per traversal. Watts measure
the rate of energy use. A lower wattage can still cost more joules.

The catalog imports published observations. Local general search needs `bgrep`, `rg`, GCC with OpenMP and PCRE2 development files. It checks every output line and ignores traversal order for directories. On `mt` workloads gilt requests eight workers and rivals choose their worker count. All tools use one worker on `1t` workloads. The compiler source snapshot differs from the original 0.0.17 run.

For JSON, follow the [upstream setup](https://github.com/anomalyco/blood-benchmarks/blob/0e90979cd3e180ba52350dc0aea21c9154237f90/benches/json/run.sh). Put the four pinned corpora and the `blood-json-rel` executable renamed to `blood-json`, `go-json` and `simdjson-bench` in `JSON_DIR`. The runner checks corpus hashes and compares three traversals against a Python oracle. It measures event traversal only. gilt loads the whole input, then parses events in C. The results exclude DOM construction and typed decoding.

The workspace test creates 90 chains of 50 files each. It measures one cold type check, then times notifications through receipt of each response. File writes, proofs and builds are outside those edit timings. Breaking a signature blocks 49 dependents. Restoration checks the entire chain. This is a separate workload from Blood's compile-scale suite.

`verification.py` compares exhaustive evaluation and Z3 on the same byte predicate with up to eight boolean gates. Both must identify the unique input that violates a mutated upper bound. Each timed command starts a new process and verifies the valid implementation. Domain size and expression size grow together. The results apply to this predicate and solver setup. The [earlier run](results/verification-before.json) used a compiler that copied the input map for every case. The [later run](results/verification.json) reused the map. The two compiler versions ran separately on a shared machine.

## Agent evidence

### Choosing one model

Split uses GPT-6.3 Astra at medium reasoning for new clearing runs. The
[selection report](results/report.md#clearing-model-selection) covers 32
fresh trials and 11 repair requests. The [frozen protocol](results/calibration-protocol.json)
keeps the previous clearing prompts, evaluator and retry limit. Each language
started with a different model and reversed the order for the second round.

The goal was to find errors that survive the author's own checks. A model
needed at least six public passes out of eight, including one per language.
Astra passed all eight public checks. Its Blood and Verus solutions each
failed the half-cycle case on replay. Sol passed all eight independent
checks. Terra had one hidden failure. Luna had two hidden failures and its
successful checks missed 16 of 45 seeded mutations. Three other Luna trials
still failed the public format check after a repair.

Only independently successful solutions enter the mutation audit. The
denominators differ because the models reached that stage at different
rates. Two attempts per language on one task support a choice for this
workload. They cannot establish a general model ranking.

Use the [gilt evaluator](https://github.com/razzeee/gilt/tree/5d30cc4cf7dc0f8918a1718abc53d1fcf6efd96d/scripts)
with its isolated Blood, Rust, Verus and gilt environments. Set
`AUTHOR_WORK` to the sandbox directory, `AUTHOR_GILT` to the compiler
executable and `TMPDIR` to writable scratch space. The runner needs
authenticated model access. Use a fresh private evidence directory.

```sh
python3 calibrate.py "$GILT_REPO" "$EVIDENCE"
```

This schedules only the selected model. Add `--compare-models` to repeat
the four-model comparison. Reusing the directory resumes saved trials.
`python3 agents.py --default-run "$EVIDENCE" run/agents.json` imports
the single-model run alongside the archive. Use `--calibration` instead
for the four-model comparison. Each import replaces the corresponding
study in the output file. Keep raw answers outside Git.

Fresh clearing trials save `timing.json` alongside the responses. Split
reports median seconds per model request, total grading seconds per assessed
trial and elapsed seconds per successful trial. The latter starts at the
first request and ends after the independent and reference checks. It
includes repairs and excludes the seeded defects. Provider load, network
latency and local contention can change these times. Timing does not affect
model selection. Resuming an interrupted trial leaves its timing unavailable.

For a separate repair experiment, use `calibrate.py --compact` and import
with `agents.py --compact`. The first request stays the same. A public
rejection sends a short diagnostic, including the counterexample when
available. The model can replace individual expressions by index. The
runner applies those edits to the original answer before grading and
auditing the entire solution. A format error requests a complete answer
without repeating malformed output. Hidden failures never trigger a retry.
Use a current gilt release that prints counterexamples before source excerpts.

The test suite uses [gilt](checks/sequence.gilt) to check sequence ordering in the clearing replay when `gilt` and Z3 are available. Python supplies the expected result with modular arithmetic and checks 36 boundary combinations plus the recorded input. The test also requires a faulty implementation to fail on the recorded input. This check runs outside the timing and grading commands.

The [clearing study](results/clearing-protocol.json) asks for simultaneous settlement with fees, frozen accounts and a sequence number that wraps. Each model had two trials per language. Each submission faced 736 hidden transitions after it passed its own checks. The grader also ran those checks against a correct reference. Only solutions passing both gates enter the 15-defect audit.

All 16 submissions eventually passed their own checks. Two needed a public repair. Three Astra submissions, one each in gilt, Blood and Rust, failed both independent gates. Each accepted a sequence exactly half a cycle away. The gilt proof succeeded because the implementation and its contract shared that error. The initial benchmark reference also made this mistake. The independent Python oracle caught it during controls, before model requests. The corrected protocol retains the error as the `antipode` mutation.

The [single-case replay](results/clearing-replay.json) ran the final submissions on that one input after grading. It reproduced exactly the three failures. It used a case already in the hidden set and adds no independent trials. Sol passed all eight trials. Its Rust checks missed two seeded changes across the two submissions. These small samples cannot establish a model or language ranking.

The [escrow protocol](results/escrow-protocol.json) adds 16 trials. Each model supplied three expressions and checks in one response. The grader replayed 737 hidden transitions and substituted 18 defects per passing solution. Two responses needed a scope or format repair. All 16 eventually passed. The two repetitions per model and language give little evidence about failure rates on unrestricted code changes.

`python3 agents.py --evidence PATH agents.json` reads the six archived study directories and the optional `ledger-author`, `escrow-author` and `clearing-author` studies. `--trials FILE` accepts normalized observations like this:

```json
{"trials":[{"study":"maintenance","task":"publish","model":"model and settings","language":"rust","id":"1","turns":[{"outcome":"public-fail","tokens":null},{"outcome":"pass","tokens":{"input":630,"output":40,"reasoning":12,"cache":{"read":0,"write":0}}}],"faults":{"inactive":"caught","stale":"missed"}}]}
```

Record every scheduled trial, including failed requests. Outcomes are `pass`, `public-fail`, `hidden-fail`, `timeout`, `transport` or `missing`. Use `null` for incomplete token usage. Every turn after the first counts as a requested repair. No response combines transport and missing outcomes. Timeouts stay separate. A missed defect means the agent's checks accepted a seeded regression. Use an empty faults object when no mutation audit ran.

The original archive contains 80 trials and 85 requests. Two Verus grading timeouts preceded failed repair requests. The unchanged proposals passed later rechecks. One gilt web request received no response. The original outcomes remain in the data. Compare only matched tasks and protocols. For new trials, freeze the model, settings, task text, allowed context, grading rules, repair budget and defect set before collecting responses. The importer does not call a model.

### Batch ledger

The [protocol](results/ledger-protocol.json) schedules two fresh trials per language for GPT-6.3 Astra and GPT-6.2 Sol at medium reasoning. Each session has no tools and a 180 second deadline. A public rejection allows one repair. Hidden checks never supply feedback.

Each model writes five expressions and their checks. A supplied batch sum feeds a transfer with a fee, sequence number, revocation and freeze flags. The implementation must reject empty batches, allow funded nonempty batches of zeros and preserve all four fields on rejection. The independent oracle checks 1,648 transitions drawn from 106 traces. The runner supplies each starting state.

gilt and Verus prove the submitted checks over scalar inputs. Rust tests and Blood's finite model use up to 24 cases chosen by the author. Those cases cost output tokens. After checking the reference, the runner substitutes 14 faulty implementations per solution. A miss means the submitted checks accepted that substitution. A clean audit cannot establish that the checks cover every requirement. The protocol measures constrained expression writing and excludes the supplied batch fold, scaffolding and verifier setup.
