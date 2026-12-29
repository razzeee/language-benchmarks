# Native runtime services

Run `GILT_BIN=/path/to/gilt python3 runtime_services.py` on Linux with
Python 3.11 or newer, GCC, glibc, readelf and libcurl development files.
The HTTP fixture uses IPv4 loopback. Run `python3 -m unittest
test_runtime_services` with the same `GILT_BIN` to include the native matrix.

[The historical v1 sample](results/runtime-services.json) records one successful input
per executable with a debug compiler identified by its SHA-256. It checked
only that wall time was positive and monotonic readings never decreased.
It predates the independent clock checks in `runtime-services-v2`.

[The v2 sample](results/runtime-services-v2.json) includes the clock
checks below. It measured budget reservations only. Its stream rows
exclude the descriptors duplicated at startup.

Version 3 also replays HTTP status 201 with the correct byte and status
200 with a wrong byte. Each executable must reject both responses.
`stream_descriptors` counts successful descriptor duplications and closes
in the instrumented executable. It records peak and retained copies
separately from reservations. `stream_cleanup` checks an early return
after two acquisitions and a failure during the second acquisition.

In the [v3 run](results/runtime-services-v3.json), stdin, stdout and stderr
each acquired and released one descriptor. The early return released both
copies. When the second acquisition failed, the program released the first.
All 11 cases ended with zero outstanding reservations and no retained copies.

Each program adds two to an argument and checks for 42. The service cases add
one operation or a pair of monotonic reads. HTTP also needs a clock for
its deadline. The transfer payload is one byte, `*`. File replacement
starts with `old`. Numeric, stdin and file reads also have a failing input.

In v2, each clock executable prints its readings. The runner reads the
matching Linux clock before and after each run and checks that the readings
fall within that interval in order. It runs each executable twice and
requires disjoint intervals so a fixed value cannot pass both runs.
Clock sizes and imports now include output. Compare them with the `output`
case when assessing the cost of the clock calls.

Both the native C executable and a separately instrumented copy must
pass before the comparison. `bytes` measures the stripped executable on
disk and `delta_bytes` uses the numeric executable as its reference.
`needed` lists direct ELF dependencies. `imports` lists undefined dynamic
symbols without symbol versions. The numeric check accepts only libc
and reviewed imports. These checks cover dynamic linking, excluding
library sizes, transitive dependencies and runtime loading.

`peak` records the maximum of each gilt I/O budget counter after successful
reservations. `retained` records the outstanding reservations when the
program returns. File and HTTP operations reserve handles, allocation
slots, pending bytes and transfers. HTTP reserves 512 header bytes plus
one body byte. Standard streams duplicate inherited descriptors outside these
budgets. The counters exclude process memory, stack buffers, OS descriptor
counts and libcurl internals.

Each service row includes the compiler's rejection for module and shared
library emission. The comparison covers native C only. It measures no
timings and makes no claims about other compilers, targets or inputs.

## Release build

Split `652016aeea7bcabe9f4a26cc438ef8b225d21f88` ran runtime services v3
and packet storage v2 under I/O contention. Both used the same release
compiler as the three-round, four-language smoke check:

- gilt revision `aa4eeacde66c7aff76c7bdabde4bfcb162ac9022`
- Binary SHA-256 `b426b853f9314c763f8b32e76b11d91c5c6282f4d0958145df7a11debab21c74`

Before and after the runs, the only tracked changes in gilt were edits
to self-hosted compiler ticket 32 and type system ticket 54.
