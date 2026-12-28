# Language benchmark results

## Native backend decision

Keep C as the default. Changing it needs separate approval. C handled all three small cases and had the shortest mean wall time for each block on a warm process. Direct built and started faster where supported. Production direct rejected the transfer signature. LLVM rejected the graph precondition and the installed compiler has no LLVM backend.

AMD Ryzen 5 3600XT, 6 cores, 12 threads. Linux-7.3.8-300.fc45.x86_64-x86_64-with-glibc2.44. gilt 0.1.0 at 871d064, Python 3.15.3, rustc 1.100.1, Z3 version 4.16.0 - 64 bit, gcc (GCC) 16.2.1 20261029 (Red Hat 16.2.1-3), Ubuntu clang version 21.1.8 (++20251221032842+2078da43e25a-1~exp1~20251221153008.77).

Mean times in ms on one shared host. After one warm-up, Split ran two rounds and reversed the order for the second. Build includes verification with fresh caches. Start measures empty input through exit. Requests per block: scalar 23,552, transfer 8,640, graph 20,700. Bytes measure the executable alone. Graph uses 10 functions in a fan-out, seed 7. Compare one workload, compiler and timing method at a time. Both methods include I/O.

## Production compiler, warm process

Split checked each inline proof and the executable output.

Split 0162b2b read 4,096 warm-up bytes before starting the timer. Block includes submitting the requests, the last warm-up reply, output and process exit.

| Workload | Backend | n | Build | Start | Block | Bytes |
| --- | --- | --- | --- | --- | --- | --- |
| scalar | C | 2 | 126.256 | 0.687 | 0.572 | 11168 |
| scalar | direct | 2 | 86.315 | 0.380 | 60.057 | 450 |
| scalar | LLVM | 2 | 204.962 | 0.749 | 2.156 | 12872 |
| transfer | C | 2 | 184.865 | 0.624 | 1.771 | 11168 |
| transfer | direct | 0 | unsupported |  |  |  |
| transfer | LLVM | 2 | 262.592 | 0.662 | 2.166 | 12872 |
| graph | C | 2 | 252.928 | 0.568 | 0.548 | 11168 |
| graph | direct | 2 | 202.252 | 0.323 | 46.918 | 1579 |
| graph | LLVM | 0 | unsupported |  |  |  |

## Installed compiler, warm process

Split checked standalone proof status and output. The stage reports less proof detail.

Split 0162b2b read 4,096 warm-up bytes before starting the timer. Block includes submitting the requests, the last warm-up reply, output and process exit.

| Workload | Backend | n | Build | Start | Block | Bytes |
| --- | --- | --- | --- | --- | --- | --- |
| scalar | C | 2 | 148.620 | 0.632 | 0.599 | 13048 |
| scalar | direct | 2 | 77.921 | 0.374 | 60.872 | 550 |
| scalar | LLVM | 0 | unsupported |  |  |  |
| transfer | C | 2 | 158.145 | 0.641 | 1.389 | 13168 |
| transfer | direct | 2 | 82.090 | 0.289 | 133.482 | 1029 |
| transfer | LLVM | 0 | unsupported |  |  |  |
| graph | C | 2 | 152.285 | 0.600 | 0.503 | 13560 |
| graph | direct | 2 | 79.580 | 0.354 | 44.577 | 1809 |
| graph | LLVM | 0 | unsupported |  |  |  |

## Production compiler, historical read

Split checked each inline proof and the executable output.

Split 0ab035a supplied all input up front. Read measures the parent reading the middle of three blocks. The child could already have buffered output.

| Workload | Backend | n | Build | Start | Read | Bytes |
| --- | --- | --- | --- | --- | --- | --- |
| scalar | C | 2 | 129.438 | 0.636 | 0.374 | 11168 |
| scalar | direct | 2 | 85.952 | 0.313 | 80.453 | 450 |
| scalar | LLVM | 2 | 167.981 | 0.741 | 1.714 | 12872 |
| transfer | C | 2 | 173.176 | 0.682 | 1.246 | 11168 |
| transfer | direct | 0 | unsupported |  |  |  |
| transfer | LLVM | 2 | 236.147 | 0.694 | 1.965 | 12872 |
| graph | C | 2 | 263.456 | 0.694 | 0.338 | 11168 |
| graph | direct | 2 | 208.312 | 0.328 | 57.055 | 1579 |
| graph | LLVM | 0 | unsupported |  |  |  |

## Installed compiler, historical read

Split checked standalone proof status and output. The stage reports less proof detail.

Split 0ab035a supplied all input up front. Read measures the parent reading the middle of three blocks. The child could already have buffered output.

| Workload | Backend | n | Build | Start | Read | Bytes |
| --- | --- | --- | --- | --- | --- | --- |
| scalar | C | 2 | 137.482 | 0.590 | 0.422 | 13048 |
| scalar | direct | 2 | 73.195 | 0.295 | 78.241 | 550 |
| scalar | LLVM | 0 | unsupported |  |  |  |
| transfer | C | 2 | 158.515 | 0.609 | 1.217 | 13168 |
| transfer | direct | 2 | 81.521 | 0.294 | 178.864 | 1029 |
| transfer | LLVM | 0 | unsupported |  |  |  |
| graph | C | 2 | 157.241 | 0.631 | 0.321 | 13560 |
| graph | direct | 2 | 77.915 | 0.303 | 56.576 | 1809 |
| graph | LLVM | 0 | unsupported |  |  |  |

## Clean builds and edits

100 functions, fan-out, seed 7. Mean wall ms over two rounds after one warm-up. Clean starts with empty caches. Later steps share 64 MiB per cache. Hits count reused proof queries in the C build. Project verify runs separately without code generation. Rejected steps measure time to report an error.

| Phase | Result | C build | Hits | Project verify |
| --- | --- | --- | --- | --- |
| clean | passed | 1,697.471 | 0 | 1,511.118 |
| unchanged | passed | 186.377 | 200 | 1,648.438 |
| leaf | passed | 204.284 | 198 | 1,584.592 |
| fan-out | passed | 1,696.835 | 0 | 1,605.535 |
| contract | rejected | 2.334 | 0 | 3.664 |
| unsafe | rejected | 86.684 | 198 | 1,572.273 |
| signature | rejected | 2.149 | 0 | 2.635 |
| restore | passed | 188.710 | 200 | 1,550.719 |

## Direct backend disk use

10 functions. Bytes across one clean build and two edit cycles per budget. Cache limits per kind were zero, 384 bytes and 64 MiB. Output and temporary files show maxima. Native and proof caches show final retention. The 1 ms scans can miss short writes. Zero means none observed. The graph produced no native cache entries to damage. Recovery matched clean builds after corruption and interrupted writes for graph proofs and both scalar caches. This sweep cannot rank backends by disk use.

| Budget | n | Output | Temporary | Native | Proof |
| --- | --- | --- | --- | --- | --- |
| disabled | 15 | 7987 | 0 | 0 | 0 |
| constrained | 15 | 7995 | 1579 | 0 | 384 |
| normal | 15 | 7987 | 64 | 0 | 1344 |

## Larger C builds

Each build had three seconds. Both chains exceeded the supported call depth of 64. The other builds timed out. These attempts give no completed build times.

| Functions | independent | chain | fan-out |
| --- | --- | --- | --- |
| 1000 | timeout | unsupported | timeout |
| 5000 | timeout | unsupported | timeout |

## Verification limits

One separate 100-function verify cycle peaked at 40.72 MiB of sampled tree RSS. The workspace retained 4.79 MiB after two cycles and 100 ms idle. Scans can miss peaks and count shared pages twice. Live allocations were unavailable. Other work overlapped the memory measurements, so the before and after peaks cannot establish a regression bound.

Two project verification rounds took 9.386 and 9.572 seconds before grouping Z3 queries and 4.954 and 4.848 seconds with grouping. We rejected the change. When the solver failed on f96, grouping hid the f99 counterexample x = 255. Restoring the original compiler restored the diagnostic. All tables use the original compiler.

## Local language comparisons

Exploratory run on AMD Ryzen 5 3600XT 6-Core Processor, Linux-7.3.8-300.fc45.x86_64-x86_64-with-glibc2.44. Started 2026-12-26T02:46:59Z. Times are in milliseconds. Blank cells mean no measurement.

## Search publication

Median of 10 rounds. Each round uses fresh directories. Execution includes startup and I/O.

The reference and equivalent edit each had to match 131,072 answers. Check commands differ in scope. Verus includes proof. gilt checks types with `samples` and no examples. Both compilers prove during builds. See the [commands](local.json).

| Language | Status | Check | No edit | Edit check | Separate proof | Build | Edit build | Run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gilt native | matched | 2.17 | 1.88 | 1.90 | 18.66 | 68.91 | 64.98 | 5.40 |
| gilt-wasm | matched | 2.19 | 1.81 | 1.82 | 19.79 | 19.56 | 19.75 | 127.07 |
| gilt-js | matched | 2.11 | 1.96 | 1.87 | 19.13 | 19.55 | 19.67 | 135.72 |
| blood | matched | 321.02 | 5.98 | 56.71 |  | 687.83 | 254.07 | 34.77 |
| blood-wasm | matched | 322.25 | 6.04 | 55.32 |  | 1,131.72 | 167.74 | 126.72 |
| rust | matched | 62.99 | 32.89 | 32.49 |  | 164.78 | 148.77 | 8.86 |
| verus | matched | 691.62 | 561.14 | 559.49 |  | 758.24 | 741.82 | 9.26 |
| c | matched | 12.10 | 11.60 | 11.78 |  | 40.07 | 38.86 | 32.66 |
| cpp | matched | 28.62 | 13.56 | 13.43 |  | 76.32 | 76.77 | 33.52 |
| go | matched | 76.06 | 54.11 | 67.23 |  | 150.56 | 148.00 | 104.49 |
| typescript | matched | 347.71 | 341.65 | 340.08 |  | 350.41 | 351.85 | 120.53 |
| elm | matched | 797.60 | 13.51 | 13.39 |  | 757.01 | 23.51 | 229.73 |
| roc | check-only | 17.65 | 6.63 | 6.62 |  |  |  |  |
| bend | check-only | 139.73 | 115.51 | 116.18 |  |  |  |  |
| mojo | check-only | 888.35 | 834.92 | 812.58 |  |  |  |  |
| valen | matched |  |  |  |  | 2,113.57 | 2,042.83 | 44.41 |
| lean | missing-tool |  |  |  |  |  |  |  |
| rattle | no-adapter |  |  |  |  |  |  |  |

Peak RSS is the median of each command's maximum RSS in KiB. File sizes are in KiB. The workspace includes the artifact.

| Language | Edit check p95 | Build p95 | Run p95 | Edit check RSS | Build RSS | Run RSS | Artifact | Workspace |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gilt native | 2.44 | 1,557.45 | 6.57 | 3,840.00 | 33,416.00 | 1,584.00 | 10.9 | 14.6 |
| gilt-wasm | 2.09 | 20.38 | 160.71 | 3,780.00 | 33,292.00 | 86,290.00 | 0.4 | 2.4 |
| gilt-js | 2.05 | 21.75 | 147.20 | 3,818.00 | 33,440.00 | 86,140.00 | 1.0 | 2.9 |
| blood | 62.81 | 1,324.98 | 40.46 | 40,058.00 | 159,728.00 | 1,908.00 | 76.6 | 77,995.2 |
| blood-wasm | 58.83 | 1,755.40 | 134.04 | 40,406.00 | 153,356.00 | 86,276.00 | 2.7 | 77,345.5 |
| rust | 34.75 | 848.61 | 9.21 | 89,966.00 | 119,744.00 | 3,890.00 | 4,402.3 | 4,402.8 |
| verus | 601.75 | 2,927.63 | 9.83 | 297,814.00 | 318,106.00 | 3,814.00 | 4,414.8 | 4,415.4 |
| c | 12.63 | 140.19 | 38.72 | 15,718.00 | 29,314.00 | 1,838.00 | 12.4 | 12.7 |
| cpp | 14.60 | 216.13 | 39.17 | 18,138.00 | 31,378.00 | 4,294.00 | 12.4 | 12.7 |
| go | 87.13 | 190.47 | 109.89 | 25,924.00 | 64,888.00 | 2,832.00 | 2,436.7 | 2,437.1 |
| typescript | 356.95 | 373.74 | 139.47 | 151,502.00 | 151,750.00 | 85,008.00 | 0.4 | 0.5 |
| elm | 13.51 | 842.59 | 243.32 | 12,798.00 | 170,150.00 | 127,810.00 | 62.3 | 254.1 |
| roc | 683.65 |  |  | 42,476.00 |  |  |  |  |
| bend | 129.66 |  |  | 75,300.00 |  |  |  |  |
| mojo | 949.67 |  |  | 154,616.00 |  |  |  |  |
| valen |  | 3,300.20 | 52.60 |  | 55,372.00 | 2,324.00 | 28.0 | 46.1 |

## Fannkuch redux, N = 10

Median of 10 rounds. Each round uses fresh directories. Execution includes startup and I/O.

Run started 2026-12-26T02:27:10Z. gilt uses runtime checks only. Implementations and compiler flags differ.

| Language | Status | Check | No edit | Edit check | Separate proof | Build | Edit build | Run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gilt native | matched |  |  |  |  | 84.12 |  | 183.51 |
| blood | matched |  |  |  |  | 617.92 |  | 195.50 |
| c | matched |  |  |  |  | 98.59 |  | 205.13 |

Peak RSS is the median of each command's maximum RSS in KiB. File sizes are in KiB. The workspace includes the artifact.

| Language | Edit check p95 | Build p95 | Run p95 | Edit check RSS | Build RSS | Run RSS | Artifact | Workspace |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gilt native |  | 90.41 | 213.87 |  | 32,814.00 | 1,776.00 | 10.9 | 18.5 |
| blood |  | 1,566.83 | 230.56 |  | 160,422.00 | 1,980.00 | 144.6 | 78,041.6 |
| c |  | 151.78 | 240.48 |  | 102,916.00 | 1,776.00 | 12.7 | 17.7 |

## gilt prefix reversal

Median of 10 rounds starting 2026-12-26T02:27:31Z. The verified build discharged 71 obligations. Both modes keep runtime checks and emit identical C. Execution includes startup and a reversal of 65,536 entries.

| Mode | Separate proof | Build | Build RSS KiB | Run | Artifact KiB |
| --- | --- | --- | --- | --- | --- |
| gilt-runtime |  | 56.80 | 31,648.00 | 1.69 | 10.9 |
| gilt-verified | 39.89 | 98.98 | 34,860.00 | 1.54 | 10.9 |

## Check time by source size

Median of 5 rounds per size. Each checker had to reject an undefined name in the last function. The edit reverses the equality in that function. These checks omit proof.

| Added functions | Language | Status | Source bytes | Check | Edit check | Check RSS KiB |
| --- | --- | --- | --- | --- | --- | --- |
| 100 | gilt | check-only | 8322 | 2.83 | 2.29 | 3,928.00 |
| 100 | blood | check-only | 8738 | 341.32 | 63.42 | 107,396.00 |
| 100 | rust | check-only | 9089 | 40.73 | 39.93 | 91,348.00 |
| 100 | c | check-only | 10802 | 12.50 | 13.02 | 16,076.00 |
| 100 | typescript | check-only | 11503 | 369.61 | 375.17 | 151,528.00 |
| 1000 | gilt | check-only | 83022 | 6.65 | 6.83 | 6,048.00 |
| 1000 | blood | check-only | 87038 | 388.27 | 97.67 | 137,380.00 |
| 1000 | rust | check-only | 87389 | 83.22 | 92.09 | 103,104.00 |
| 1000 | c | check-only | 106202 | 23.62 | 21.53 | 19,472.00 |
| 1000 | typescript | check-only | 115003 | 439.67 | 450.64 | 204,720.00 |
| 10000 | gilt | check-only | 839022 | 54.93 | 48.89 | 31,520.00 |
| 10000 | blood | check-only | 879038 | 1,003.91 | 356.27 | 285,908.00 |
| 10000 | rust | check-only | 879389 | 664.48 | 644.75 | 213,888.00 |
| 10000 | c | check-only | 1069202 | 127.72 | 122.86 | 52,044.00 |
| 10000 | typescript | check-only | 1159003 | 827.23 | 848.70 | 334,076.00 |

## Blood's 50 MB regex workload

Local times include draining 28,166 matching lines. Blood's published measurements used different hardware and tool versions. The gilt implementation specializes in this single pattern. The other tools accept arbitrary regexes.

| Tool | Status | Median | p95 | Peak RSS KiB |
| --- | --- | --- | --- | --- |
| bgrep | matched | 28.79 | 32.08 | 55,330.00 |
| rg | matched | 58.37 | 63.91 | 55,060.00 |
| grep | matched | 88.19 | 96.62 | 2,324.00 |
| gilt-fixed | matched | 27.51 | 29.80 | 1,708.00 |

## General search

gilt uses PCRE2 or literal search. In mt cases gilt requests eight workers and rivals choose their worker count. All tools use one worker in 1t cases. Compiler inputs use Blood 0.0.21.

Each ratio divides the target time by gilt time in the same round. Below 1 means faster. The interval covers the median ratio with at least 95% confidence under independent, identically distributed rounds. A range spanning 1 leaves the ordering uncertain. Intervals require six rounds and exclude self-comparisons. CPU time sums user and system time across workers.

| Task | Target | Median ms | p95 ms | Peak KiB, median | Median ratio | Interval | CPU ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| corpus_log_regex_1t_pipe | gilt-pcre2 | 24.78 | 27.99 | 2,814.00 | 1.000 |  | 23.0205 |
| corpus_log_regex_1t_pipe | bgrep | 26.83 | 28.05 | 55,472.00 | 1.081 | 1.006 to 1.093 | 23.9095 |
| corpus_log_regex_1t_pipe | rg | 52.15 | 52.84 | 55,198.00 | 2.103 | 1.944 to 2.127 | 50.0875 |
| corpus_tree_count_mt_nosort | gilt-pcre2 | 10.64 | 11.15 | 2,376.00 | 1.000 |  | 69.7450 |
| corpus_tree_count_mt_nosort | bgrep | 10.50 | 12.00 | 7,240.00 | 1.017 | 0.960 to 1.053 | 71.1005 |
| corpus_tree_count_mt_nosort | rg | 16.34 | 17.72 | 7,600.00 | 1.542 | 1.511 to 1.601 | 100.8205 |
| compiler_pub_fn_mt | gilt-pcre2 | 8.88 | 12.74 | 3,132.00 | 1.000 |  | 50.6925 |
| compiler_pub_fn_mt | bgrep | 10.31 | 14.62 | 11,454.00 | 1.162 | 1.112 to 1.295 | 54.3785 |
| compiler_pub_fn_mt | rg | 14.09 | 17.58 | 7,724.00 | 1.588 | 1.426 to 1.648 | 69.2780 |
| compiler_pub_fn_1t_pipe | gilt-pcre2 | 30.35 | 35.70 | 2,506.00 | 1.000 |  | 29.6990 |
| compiler_pub_fn_1t_pipe | bgrep | 27.63 | 29.95 | 6,400.00 | 0.912 | 0.884 to 0.951 | 26.1355 |
| compiler_pub_fn_1t_pipe | rg | 44.60 | 51.50 | 6,052.00 | 1.509 | 1.439 to 1.523 | 43.8865 |
| compiler_lineage_mt | gilt-pcre2 | 7.53 | 8.00 | 2,410.00 | 1.000 |  | 45.1345 |
| compiler_lineage_mt | bgrep | 9.45 | 10.87 | 10,854.00 | 1.270 | 1.233 to 1.306 | 52.3750 |
| compiler_lineage_mt | rg | 11.23 | 12.41 | 7,368.00 | 1.505 | 1.453 to 1.531 | 54.8385 |
| compiler_rare_mt | gilt-pcre2 | 7.01 | 8.11 | 2,418.00 | 1.000 |  | 41.7375 |
| compiler_rare_mt | bgrep | 8.73 | 9.92 | 10,814.00 | 1.238 | 1.144 to 1.308 | 52.4930 |
| compiler_rare_mt | rg | 10.83 | 11.55 | 7,354.00 | 1.524 | 1.471 to 1.577 | 53.5590 |

## JSON traversal

Each invocation traverses the document three times. The oracle checks counts, decoded string hashes and number bits.

Each ratio divides the target time by gilt time in the same round. Below 1 means faster. The interval covers the median ratio with at least 95% confidence under independent, identically distributed rounds. A range spanning 1 leaves the ordering uncertain. Intervals require six rounds and exclude self-comparisons. CPU time sums user and system time across workers.

| Task | Target | Median ms | p95 ms | Peak KiB, median | Median ratio | Interval | CPU ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| canada.json | gilt | 11.87 | 16.13 | 3,960.00 | 1.000 |  | 11.6055 |
| canada.json | blood | 12.38 | 14.48 | 4,530.00 | 1.037 | 1.005 to 1.091 | 12.1250 |
| canada.json | go | 62.96 | 71.65 | 6,496.00 | 5.278 | 4.895 to 5.676 | 62.2625 |
| canada.json | simdjson | 13.58 | 16.61 | 7,564.00 | 1.168 | 1.106 to 1.202 | 13.2350 |
| citm_catalog.json | gilt | 6.40 | 8.35 | 3,382.00 | 1.000 |  | 6.1495 |
| citm_catalog.json | blood | 5.63 | 6.29 | 4,044.00 | 0.894 | 0.841 to 0.933 | 5.4185 |
| citm_catalog.json | go | 25.31 | 31.61 | 6,624.00 | 4.006 | 3.856 to 4.144 | 25.1560 |
| citm_catalog.json | simdjson | 6.66 | 7.85 | 6,416.00 | 1.050 | 1.011 to 1.133 | 6.5100 |
| gsoc-2018.json | gilt | 13.78 | 14.61 | 4,984.00 | 1.000 |  | 13.5320 |
| gsoc-2018.json | blood | 14.82 | 15.73 | 5,604.00 | 1.085 | 1.058 to 1.111 | 14.5810 |
| gsoc-2018.json | go | 43.37 | 44.62 | 11,772.00 | 3.157 | 3.086 to 3.200 | 43.1350 |
| gsoc-2018.json | simdjson | 17.89 | 18.39 | 10,512.00 | 1.301 | 1.274 to 1.321 | 17.6265 |
| twitter.json | gilt | 3.94 | 4.14 | 2,296.00 | 1.000 |  | 3.7850 |
| twitter.json | blood | 3.96 | 4.28 | 2,894.00 | 1.013 | 0.975 to 1.026 | 3.8265 |
| twitter.json | go | 14.70 | 14.96 | 5,856.00 | 3.716 | 3.646 to 3.771 | 14.5610 |
| twitter.json | simdjson | 4.79 | 4.99 | 5,264.00 | 1.196 | 1.170 to 1.228 | 4.6250 |

## Verification of a byte policy

Both gilt commands rejected the same boundary mutation with the same witness. Timings cover valid inputs and include process startup. Each added boolean gate doubles the domain and increases expression size.

| Inputs | Method | Median ms | p95 ms | Median peak KiB |
| --- | --- | --- | --- | --- |
| 256 | Exhaustive before reuse | 2.12 | 221.71 | 4,332.00 |
| 256 | SMT | 18.53 | 20.77 | 33,494.00 |
| 256 | Exhaustive | 2.19 | 2.56 | 4,208.00 |
| 1024 | Exhaustive before reuse | 2.58 | 3.14 | 4,264.00 |
| 1024 | SMT | 19.25 | 22.02 | 33,336.00 |
| 1024 | Exhaustive | 2.35 | 2.53 | 4,216.00 |
| 4096 | Exhaustive before reuse | 4.84 | 5.26 | 4,330.00 |
| 4096 | SMT | 19.03 | 20.82 | 33,586.00 |
| 4096 | Exhaustive | 3.34 | 3.44 | 4,152.00 |
| 16384 | Exhaustive before reuse | 16.91 | 17.53 | 4,262.00 |
| 16384 | SMT | 19.48 | 19.88 | 33,490.00 |
| 16384 | Exhaustive | 8.16 | 8.71 | 4,128.00 |
| 32768 | Exhaustive before reuse | 36.60 | 43.29 | 4,280.00 |
| 32768 | SMT | 19.61 | 20.89 | 33,740.00 |
| 32768 | Exhaustive | 15.18 | 15.71 | 4,110.00 |
| 65536 | Exhaustive before reuse | 74.91 | 87.26 | 4,184.00 |
| 65536 | SMT | 20.12 | 21.27 | 33,580.00 |
| 65536 | Exhaustive | 30.86 | 32.35 | 4,116.00 |

## Incremental type checking

1,039,500 lines in 4,500 files. One cold run took 657.10 ms. Peak RSS was 25,200 KiB. Warm edits use explicit notifications. Proof and code generation are excluded.

| Edit | Median ms | p95 ms |
| --- | --- | --- |
| body | 0.1536 | 0.1747 |
| signature | 0.3122 | 0.3402 |
| restore | 6.8608 | 7.5302 |
| invalid | 0.1787 | 0.1863 |
| repair | 0.1801 | 0.1939 |

## Quantified solver limits v1

python3 quantified.py checks 24 cases. SHA-256 of checks/quantified-v1.json: 62ce46a6fc8cc0a0288dd0b26777911f6c877298921a37f71ba3eaad6c0b42af.

Each case has admission and violation queries. One observation per query and configuration gives no confidence interval. A lost session leaves the second query unanswered.

The default cvc5 configuration rejected constant arrays. See checks/solver-limits-v1.md for resource limits and individual query receipts.

python3 solver_limits.py --default-arrays: Z3 version 4.16.0 - 64 bit, cvc5 1.5.0 [git 2a078f0 on branch HEAD]

python3 solver_limits.py: Z3 version 4.16.0 - 64 bit, cvc5 1.5.0 [git 2a078f0 on branch HEAD]

| cvc5 arrays | Session | Solver | Queries | Expected answers | Other outcomes | First failing size |
| --- | --- | --- | --- | --- | --- | --- |
| default | fresh | z3 | 48 | 46 | timeout: 2 | 1024 |
| default | fresh | cvc5 | 48 | 0 | process_failure: 48 | 4 |
| default | paired | z3 | 48 | 28 | session_lost: 10, timeout: 10 | 4 |
| default | paired | cvc5 | 48 | 0 | process_failure: 24, session_lost: 24 | 4 |
| arrays-exp | fresh | z3 | 48 | 46 | timeout: 2 | 1024 |
| arrays-exp | fresh | cvc5 | 48 | 35 | timeout: 11, unknown: 2 | 1024 |
| arrays-exp | paired | z3 | 48 | 28 | session_lost: 10, timeout: 10 | 4 |
| arrays-exp | paired | cvc5 | 48 | 33 | session_lost: 6, timeout: 7, unknown: 2 | 1024 |

## Local CSV v1

Check every field and reject four malformed inputs.

python3 csv_comparison.py csv.json --copies 10000 --rounds 10

Input SHA-256: 19621f1925888a85e824282fc9050bb98bae87bca6184723bad39e5a1aa1d17c.

gilt: sha256:0c9d2d63645aba7809fad58b439b924ea8cf41f866b96937a6117fa99b600d67; python: 3.15.3 (3.15.3-1.fc45.x86_64, Dec  9 2026, 00:00:00) [GCC 16.2.1 20261029 (Red Hat 16.2.1-3)]

Times include startup and I/O. The interval for the median paired ratio assumes independent rounds. These inputs differ from Blood's.

| Rows | Rounds | gilt median ms | Python median ms | Python / gilt | 95% interval |
| --- | --- | --- | --- | --- | --- |
| 30000 | 10 | 3.147 | 37.641 | 12.166 | 11.184 to 12.846 |

## Local CSV replay v1

Each run has its own paired interval.

python3 csv_comparison.py csv-replay.json --copies 10000 --rounds 10

Input SHA-256: 19621f1925888a85e824282fc9050bb98bae87bca6184723bad39e5a1aa1d17c.

gilt: sha256:43ef6585ee6f03a00fb849709ba4fff61540e8236850e18e2ea0265aacd4cb46; python: 3.15.3 (3.15.3-1.fc45.x86_64, Dec  9 2026, 00:00:00) [GCC 16.2.1 20261029 (Red Hat 16.2.1-3)]

This repeat uses a different gilt binary.

Times include startup and I/O. The interval for the median paired ratio assumes independent rounds. These inputs differ from Blood's.

| Rows | Rounds | gilt median ms | Python median ms | Python / gilt | 95% interval |
| --- | --- | --- | --- | --- | --- |
| 30000 | 10 | 3.299 | 36.915 | 11.411 | 10.245 to 12.637 |

## Local 1BRC v1

Check each station on generated ASCII rows. The budget limits reduced runs to one million rows.

Requested size: full. This receipt covers only that size.

python3 station_comparison.py stations.json --rows 1000000000 --rounds 10

| Evidence | Reason |
| --- | --- |
| unavailable | skipped: row budget is 1000000 |

## Local 1BRC reduced v1

Check counts, extrema and rounded means for three stations on generated ASCII rows.

Requested size: reduced. This receipt covers only that size.

python3 station_comparison.py stations-reduced.json --rows 70000 --rounds 10

Input SHA-256: c45d67f254904d9cc96d6c3b5dafec678a81a4c92bc9fd685beb47a3c299000b.

gilt: sha256:2a9277c0cbb38e972a36305bbade5052b9109fb03356ec23884d289a503c3faa; python: 3.15.3 (3.15.3-1.fc45.x86_64, Dec  9 2026, 00:00:00) [GCC 16.2.1 20261029 (Red Hat 16.2.1-3)]

Times include startup and I/O. The interval for the median paired ratio assumes independent rounds. These inputs differ from Blood's.

| Rows | Rounds | gilt median ms | Python median ms | Python / gilt | 95% interval |
| --- | --- | --- | --- | --- | --- |
| 70000 | 10 | 2.928 | 74.537 | 25.109 | 22.905 to 26.729 |

## Tagged calls v1

Compare batches within one route and use. Startup covers a separate process. Each V8 allocation profile includes host overhead.

python3 tagged_calls.py tagged.json --repeats 128 --rounds 2

Input SHA-256: 816ccb6292905e500769d7e27f1e7ef5bbf16e0e15ff08ffac786d0d48a395ab.

gilt: sha256:2a9277c0cbb38e972a36305bbade5052b9109fb03356ec23884d289a503c3faa; gcc: gcc (GCC) 16.2.1 20261029 (Red Hat 16.2.1-3); node: v26.15.1

native: missing validation status.

web: missing validation status.

wasm: missing validation status.

| Evidence | Reason |
| --- | --- |
| unavailable | no validated calls |

## Tagged calls replay v1

Startup covers a separate process. Each V8 allocation profile includes host overhead.

python3 tagged_calls.py tagged-replay.json --repeats 128 --rounds 6

Input SHA-256: 816ccb6292905e500769d7e27f1e7ef5bbf16e0e15ff08ffac786d0d48a395ab.

gilt: sha256:2a9277c0cbb38e972a36305bbade5052b9109fb03356ec23884d289a503c3faa; gcc: gcc (GCC) 16.2.1 20261029 (Red Hat 16.2.1-3); node: v26.15.1

Ratios pair batches with the scalar call in the same round, route and use. Intervals for the median assume independent rounds.

| Route | Call | Calls | Rounds | Median batch ns | Batch / scalar | 95% interval | Median startup ns | Profile bytes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| native | scalar/immediate | 1152 | 6 | 1505.0 |  |  | 720271.5 | No native allocation counter |
| native | scalar/escaping | 1152 | 6 | 1455.0 |  |  | 720271.5 | No native allocation counter |
| native | option/immediate | 1152 | 6 | 1500.0 | 1.000 | 0.877 to 1.079 | 720271.5 | No native allocation counter |
| native | option/escaping | 1152 | 6 | 1500.0 | 1.007 | 0.807 to 1.095 | 720271.5 | No native allocation counter |
| native | result/immediate | 1152 | 6 | 1510.0 | 1.004 | 0.877 to 1.140 | 720271.5 | No native allocation counter |
| native | result/escaping | 1152 | 6 | 1710.0 | 1.225 | 1.066 to 1.299 | 720271.5 | No native allocation counter |
| web | scalar/immediate | 1152 | 6 | 114710.5 |  |  | 30516086.0 | 440560 |
| web | scalar/escaping | 1152 | 6 | 159235.5 |  |  | 30516086.0 | 440920 |
| web | option/immediate | 1152 | 6 | 235386.0 | 2.127 | 1.700 to 2.585 | 30516086.0 | 515176 |
| web | option/escaping | 1152 | 6 | 91765.0 | 0.541 | 0.486 to 1.558 | 30516086.0 | 346072 |
| web | result/immediate | 1152 | 6 | 232616.0 | 2.015 | 1.835 to 2.405 | 30516086.0 | 442512 |
| web | result/escaping | 1152 | 6 | 96720.0 | 0.587 | 0.517 to 1.447 | 30516086.0 | 338920 |
| wasm | scalar/immediate | 1152 | 6 | 41680.5 |  |  | 30871317.0 | 335000 |
| wasm | scalar/escaping | 1152 | 6 | 33295.0 |  |  | 30871317.0 | 334944 |
| wasm | option/immediate | 1152 | 6 | 39105.0 | 0.959 | 0.508 to 1.134 | 30871317.0 | 334872 |
| wasm | option/escaping | 1152 | 6 | 3754023.5 | 111.492 | 85.191 to 120.488 | 30871317.0 | 378848 |
| wasm | result/immediate | 1152 | 6 | 48225.5 | 1.091 | 0.805 to 1.331 | 30871317.0 | 334872 |
| wasm | result/escaping | 1152 | 6 | 3728098.0 | 113.514 | 86.483 to 118.416 | 30871317.0 | 359000 |

## Correctness checks v1

Model replay z3 SHA-256: e583c4186a45e72411fa2cb2048401eed03f0f8e5f24694676a8f6271a50b765.

Model replay cvc5 SHA-256: f8ddc08a292b0d21ff0ec68371c742c14abe09df3a118ba913ec7e47459b602c.

Model replay gilt SHA-256: 2a9277c0cbb38e972a36305bbade5052b9109fb03356ec23884d289a503c3faa.

Scanner installed SHA-256: b15042ca8d4b730c097f63fb0d518c8c0b51de7a50d3ac8b957c06aaacb0f483.

Scanner rust SHA-256: 76b6f0edf0a4d9297417a959c98e5b59e86fc96925b4a51c0f0db8fccdd16088.

The maintenance protocols specify deterministic scorer checks. They give no estimate of agent success. No rehearsal results are archived here.

Synthetic counters give no measured joules. Only search and JSON runs with package readings can report energy.

| Study | Evidence | Source SHA-256 or scope | Command |
| --- | --- | --- | --- |
| Model replay: z3 faulty | genuine-failure | 55c0a0a5090937a7e1ebcc451d460ab5b02907deae7d1e045d4b17e0d01488c6 | python3 models.py |
| Model replay: cvc5 faulty | genuine-failure | 55c0a0a5090937a7e1ebcc451d460ab5b02907deae7d1e045d4b17e0d01488c6 | python3 models.py |
| Model replay: z3 weak | insufficient-contract | fd35215b1382735a9efe4633e9b0bed6c28cec72ab0ced0a041dbdf63df485ea | python3 models.py |
| Model replay: cvc5 weak | insufficient-contract | fd35215b1382735a9efe4633e9b0bed6c28cec72ab0ced0a041dbdf63df485ea | python3 models.py |
| Scanner: pure comment | pass | 2eabeef1798d241c3e3494482f1e3c7e23a406b8009b508e12a584e7ad21f2ea | python3 scanner_comparison.py scanner.json --installed SCAN --rust RUST |
| Scanner: pure unicode | pass | 93a4631dd15ea6a6f19e00037be028412e9718db925abafe4dccbb68cfe765b1 | python3 scanner_comparison.py scanner.json --installed SCAN --rust RUST |
| Scanner: web conditional | pass | 9b2d9ad231bdc9dae73e43c5374aa9944ed727b857e6bf3b5749aa1e126dc345 | python3 scanner_comparison.py scanner.json --installed SCAN --rust RUST |
| Scanner: web suffix | pass | bfa9ab977fe8fcc0e84e5529debfb116484b9daf6296deb2ce4c3affab023f39 | python3 scanner_comparison.py scanner.json --installed SCAN --rust RUST |
| Scanner: runtime quoted | pass | b80e0066870cae94645ffaf0212bc947f4b705ce16ce344f82719fe67e4b46dd | python3 scanner_comparison.py scanner.json --installed SCAN --rust RUST |
| Scanner: runtime unterminated | pass | 36aea43e7f23643a19f23646f8a45a6a03cbc803d1cd50c8bd1ca52432bd08e1 | python3 scanner_comparison.py scanner.json --installed SCAN --rust RUST |
| Contract migration | controls only | Inclusive deadlines and partial repairs | python3 -m unittest test_contract_migration |
| Stale result | controls only | Old and cancelled callbacks | python3 -m unittest test_stale_result |
| Package energy | synthetic controls | Wrap, denied access and ambiguous intervals | python3 -m unittest test_suite.Benchmarks.test_energy_interval test_suite.Benchmarks.test_paired_energy |

## Imported Blood receipts

These [upstream measurements](catalog.json) ran on separate hardware. Each row below counts whole invocations across the version's timing documents.

| Version | Documents | Parity | Commands | Noisy |
| --- | --- | --- | --- | --- |
| v0.0.12 | 73 | 58 | 292 | 206 |
| v0.0.12-main-std | 0 | 0 | 0 | 0 |
| v0.0.13 | 128 | 115 | 428 | 366 |
| v0.0.14 | 183 | 153 | 720 | 568 |
| v0.0.15 | 216 | 186 | 749 | 480 |
| v0.0.16 | 199 | 199 | 797 | 467 |
| v0.0.17 | 235 | 233 | 887 | 564 |

## Blood suite coverage

Catalog revision `0e90979cd3e180ba52350dc0aea21c9154237f90`. Run `python3 report.py results` to rebuild this table offline. Runner means the suite has a top-level `run.sh`.

Local parity names only the subset where gilt and Blood matched the local oracle. None means no matching pair here. See the local sections above for inputs and tool differences.

Files include all published versions except the cross-suite post-merge verification record. CLI includes film-cli6. Files can contain no timing documents. Unchecked includes missing parity checks. Failed counts checked documents without confirmed parity. Noisy and disqualified count whole commands. The separate per-pass figures below never count as local checks.

| Suite | Runner | Local parity | Upstream files | Documents | Unchecked | Failed | Noisy | Disqualified | Difference or next step |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1brc | yes | none | 3 | 12 | 2 | 0 | 45 | 0 | The reduced fixture uses three stations. Match Blood's key distribution and row count. |
| blood-test | yes | none | 2 | 0 | 0 | 0 | 0 | 0 | Match test discovery, assertions and process startup. |
| bob-3d | no | none | 0 | 0 | 0 | 0 | 0 | 0 | Freeze the scene and compare rendered frames. |
| brotli | yes | none | 1 | 5 | 0 | 0 | 0 | 0 | Compare decoded bytes on the same compressed corpus. |
| bsqlite | yes | none | 4 | 129 | 0 | 0 | 219 | 0 | Replay the same transactions and compare query results. |
| bvr41 | yes | none | 2 | 90 | 0 | 0 | 256 | 0 | Map the 41 rival cases to independent expected outputs. |
| clbg-kernels | no | Fannkuch N=10 | 36 | 36 | 0 | 0 | 66 | 0 | Only Fannkuch N=10 has a local adapter. Check the other kernels. |
| cli-suite | yes | 6 searches | 4 | 34 | 2 | 0 | 59 | 0 | Search covers selected commands. The compiler snapshot differs. Match the remaining tools. |
| compile-scale | yes | none | 2 | 0 | 0 | 0 | 0 | 0 | Split uses different file chains and edits. Replay the upstream project sizes. |
| compile-time | yes | none | 2 | 0 | 0 | 0 | 0 | 0 | Match build steps and cache state across compilers. |
| csv | yes | none | 2 | 44 | 0 | 0 | 273 | 0 | The local fixture compares gilt and Python. Match Blood's quoting and rejection rules. |
| float-url | no | none | 9 | 29 | 0 | 0 | 93 | 0 | Compare float bits and parsed URL components. |
| grep | yes | none | 0 | 0 | 0 | 0 | 0 | 0 | The CLI subset omits the full Linux and OpenSubtitles search corpus. |
| http | yes | none | 3 | 2 | 0 | 0 | 6 | 0 | Match request payloads and validate response bodies. |
| http-c10k | yes | none | 2 | 0 | 0 | 0 | 0 | 0 | Reproduce the concurrency barrier and count completed requests. |
| image | yes | none | 3 | 27 | 0 | 0 | 24 | 0 | Check decoded pixels per codec. |
| json | yes | traversal | 5 | 76 | 0 | 0 | 333 | 0 | Local checks cover event traversal only. Check DOM and typed decoding separately. |
| lossless | yes | none | 1 | 30 | 0 | 0 | 38 | 0 | Compare decoded audio samples and video frames. |
| lz4 | yes | none | 3 | 15 | 0 | 0 | 5 | 0 | Check block and frame round trips separately. |
| markdown | yes | none | 3 | 28 | 21 | 0 | 140 | 0 | Compare rendered output under the same extension rules. |
| ninja | no | none | 3 | 6 | 3 | 0 | 18 | 0 | Match build graphs and verify rebuilt targets. |
| order-book | no | none | 1 | 0 | 0 | 0 | 0 | 0 | Replay orders and compare fills and remaining depth. |
| parquet | no | none | 3 | 18 | 0 | 0 | 88 | 0 | Verify projected values and nulls by column. |
| pdf-toolkit | no | none | 3 | 24 | 18 | 0 | 55 | 0 | Check page counts and extracted text. |
| proto | yes | none | 3 | 21 | 0 | 0 | 90 | 0 | Compare wire bytes and decoded messages. |
| ray-tracer | no | none | 2 | 0 | 0 | 0 | 0 | 0 | Render the same stairs scene and check pixels. |
| regex | yes | none | 5 | 220 | 0 | 0 | 261 | 0 | CLI search uses different tools. Compare engine match offsets. |
| related-post-gen | no | none | 6 | 6 | 6 | 0 | 58 | 0 | Match corpus size and tie breaking for related posts. |
| scheduler | yes | none | 1 | 0 | 0 | 0 | 0 | 0 | Match task limits and count completed tasks. |
| smhasher3-hash | no | none | 15 | 24 | 0 | 0 | 24 | 0 | Check hash vectors at each message size. |
| svg-render | no | none | 3 | 12 | 12 | 0 | 39 | 0 | Compare raster output at fixed dimensions. |
| temporal-mini | no | none | 3 | 18 | 3 | 0 | 39 | 0 | Replay workflow histories and check final states. |
| toml | yes | none | 3 | 26 | 0 | 0 | 153 | 0 | Check parsed values and comment preservation. |
| tree-sitter | yes | none | 6 | 30 | 0 | 0 | 121 | 0 | Compare fresh trees and trees after identical edits. |
| wasm | yes | none | 0 | 0 | 0 | 0 | 0 | 0 | Published sizes omit runtime checks. Validate both engines. |
| wasm-opt | no | none | 3 | 30 | 20 | 0 | 94 | 0 | Check module behavior before and after optimization. |
| wireguard | no | none | 3 | 3 | 0 | 0 | 3 | 0 | Verify packet round trips on matched payloads. |
| workflows-10k | yes | none | 2 | 0 | 0 | 0 | 0 | 0 | Check retries and committed results per workflow. |
| yaml | yes | none | 1 | 5 | 0 | 0 | 10 | 0 | Match parser schemas and compare decoded values. |
| zlib | yes | none | 4 | 15 | 0 | 0 | 3 | 0 | Match compression levels and check decompressed bytes. |
| zoekt | no | none | 3 | 15 | 3 | 0 | 35 | 0 | Build the same index and compare search hits. |
| zstd | yes | none | 1 | 4 | 0 | 0 | 3 | 0 | Match compression settings and verify round trips. |

## Clearing model selection

Default: gpt-6.3-astra. Each model tried the same task twice per language. A hidden failure passed the public checks. Only independent passes enter the mutation audit.

Require at least six public passes out of eight, at least one per language, and no missing responses, transport failures or timeouts. Prefer more languages with hidden failures, then more hidden failures, then more distinct missed mutations across successful audits, then fewer repairs, then fewer output tokens. Break exact ties in schedule order for the first language.

| Model | Eligible | Public passes | Independent passes | Hidden failures | Languages with hidden failures | Repairs | Missed mutations | Distinct misses | Output tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt-6-luna | No | 5 | 3 | 2 | 2 | 7 | 16/45 | 10 | 9005 |
| gpt-6.1-terra | Yes | 6 | 5 | 1 | 1 | 3 | 1/75 | 1 | 5222 |
| gpt-6.2-sol | Yes | 8 | 8 | 0 | 0 | 0 | 3/120 | 3 | 7408 |
| gpt-6.3-astra | Yes | 8 | 6 | 2 | 2 | 1 | 0/90 | 0 | 7969 |

## Recorded agent trials

Model 1: `{"id": "gpt-6-luna", "providerID": "openai", "variant": "medium"}`

Model 2: `{"id": "gpt-6.1-terra", "providerID": "openai", "variant": "medium"}`

Model 3: `{"id": "gpt-6.2-astra", "providerID": "openai", "variant": "medium"}`

Model 4: `{"id": "gpt-6.2-sol", "providerID": "openai", "variant": "medium"}`

Model 5: `{"id": "gpt-6.3-astra", "providerID": "openai", "variant": "medium"}`

Source: recorded trials. First and final passes use scheduled tasks as the denominator. Defect counts measure separate seeded regressions.

Total tokens include input, output, reasoning and cache reads and writes across all attempts. Tokens per pass divide that total, including failed attempts, by final passes after independent checks. Missing receipts leave affected totals blank. Zero passes leave the ratio blank.

| Study | Task | Language | Model | Planned | First | Final | Retries | Rejected | Hidden failures | Timeouts | No response | Unknown usage | Initial input | Repair input | Input | Output | Reasoning | Total tokens | Tokens per pass | Missed defects |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bend-author | search | bend+lean | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5063 | 0 | 5063 | 732 | 39 | 5834 | 2917.00 | 0/24 |
| blood-maintenance | overflow | blood-model | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4204 | 0 | 4204 | 62 | 18 | 4284 | 2142.00 |  |
| blood-maintenance | overflow | blood-plain | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4208 | 0 | 4208 | 61 | 26 | 4295 | 2147.50 |  |
| blood-maintenance | pending | blood-model | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4340 | 0 | 4340 | 38 | 22 | 4400 | 2200.00 |  |
| blood-maintenance | pending | blood-plain | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4342 | 0 | 4342 | 38 | 18 | 4398 | 2199.00 |  |
| blood-maintenance | publish | blood-model | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4314 | 0 | 4314 | 30 | 0 | 4344 | 2172.00 |  |
| blood-maintenance | publish | blood-plain | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4308 | 0 | 4308 | 34 | 19 | 4361 | 2180.50 |  |
| blood-maintenance | refactor | blood-model | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4286 | 0 | 4286 | 74 | 21 | 4381 | 2190.50 |  |
| blood-maintenance | refactor | blood-plain | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4284 | 0 | 4284 | 74 | 18 | 4376 | 2188.00 |  |
| clearing-author | clearing | blood | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5000 | 0 | 5000 | 2483 | 1460 | 8943 | 4471.50 | 0/30 |
| clearing-author | clearing | gilt | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4898 | 0 | 4898 | 1234 | 1547 | 7679 | 3839.50 | 0/30 |
| clearing-author | clearing | rust | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4996 | 0 | 4996 | 2484 | 1534 | 9014 | 4507.00 | 2/30 |
| clearing-author | clearing | verus | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4894 | 0 | 4894 | 1192 | 1370 | 7456 | 3728.00 | 0/30 |
| clearing-author | clearing | blood | 5 | 2 | 0 | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 4998 | 3810 | 8808 | 3648 | 466 | 12922 | 12922.00 | 0/15 |
| clearing-author | clearing | gilt | 5 | 2 | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 4894 | 0 | 4894 | 1161 | 322 | 6377 | 6377.00 | 0/15 |
| clearing-author | clearing | rust | 5 | 2 | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 5004 | 0 | 5004 | 2434 | 485 | 7923 | 7923.00 | 0/15 |
| clearing-author | clearing | verus | 5 | 2 | 1 | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 4900 | 3291 | 8191 | 1692 | 490 | 10373 | 5186.50 | 0/30 |
| clearing-calibration | clearing | blood | 1 | 2 | 0 | 1 | 2 | 3 | 0 | 0 | 0 | 0 | 5022 | 6369 | 11391 | 2196 | 2503 | 16090 | 16090.00 | 9/15 |
| clearing-calibration | clearing | gilt | 1 | 2 | 1 | 1 | 1 | 2 | 0 | 0 | 0 | 0 | 4912 | 2899 | 7811 | 1464 | 2913 | 12188 | 12188.00 | 0/15 |
| clearing-calibration | clearing | rust | 1 | 2 | 0 | 1 | 2 | 2 | 1 | 0 | 0 | 0 | 5012 | 6824 | 11836 | 3616 | 3198 | 18650 | 18650.00 | 7/15 |
| clearing-calibration | clearing | verus | 1 | 2 | 0 | 0 | 2 | 3 | 1 | 0 | 0 | 0 | 4910 | 5702 | 10612 | 1729 | 3333 | 15674 |  |  |
| clearing-calibration | clearing | blood | 2 | 2 | 1 | 1 | 1 | 2 | 0 | 0 | 0 | 0 | 5026 | 2554 | 7580 | 1134 | 795 | 9509 | 9509.00 | 0/15 |
| clearing-calibration | clearing | gilt | 2 | 2 | 1 | 1 | 1 | 2 | 0 | 0 | 0 | 0 | 4924 | 2530 | 7454 | 703 | 822 | 8979 | 8979.00 | 0/15 |
| clearing-calibration | clearing | rust | 2 | 2 | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 5024 | 0 | 5024 | 2101 | 743 | 7868 | 7868.00 | 1/15 |
| clearing-calibration | clearing | verus | 2 | 2 | 1 | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 4922 | 2506 | 7428 | 1284 | 969 | 9681 | 4840.50 | 0/30 |
| clearing-calibration | clearing | blood | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5020 | 0 | 5020 | 2604 | 1519 | 9143 | 4571.50 | 2/30 |
| clearing-calibration | clearing | gilt | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4928 | 0 | 4928 | 1167 | 1319 | 7414 | 3707.00 | 0/30 |
| clearing-calibration | clearing | rust | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5022 | 0 | 5022 | 2493 | 1354 | 8869 | 4434.50 | 1/30 |
| clearing-calibration | clearing | verus | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4918 | 0 | 4918 | 1144 | 1593 | 7655 | 3827.50 | 0/30 |
| clearing-calibration | clearing | blood | 5 | 2 | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 5022 | 0 | 5022 | 2462 | 389 | 7873 | 7873.00 | 0/15 |
| clearing-calibration | clearing | gilt | 5 | 2 | 1 | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 4914 | 3482 | 8396 | 1870 | 349 | 10615 | 5307.50 | 0/30 |
| clearing-calibration | clearing | rust | 5 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5020 | 0 | 5020 | 2502 | 343 | 7865 | 3932.50 | 0/30 |
| clearing-calibration | clearing | verus | 5 | 2 | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 4920 | 0 | 4920 | 1135 | 515 | 6570 | 6570.00 | 0/15 |
| escrow-author | escrow | blood | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5738 | 0 | 5738 | 3843 | 700 | 10281 | 5140.50 | 9/36 |
| escrow-author | escrow | gilt | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5632 | 0 | 5632 | 1683 | 578 | 7893 | 3946.50 | 0/36 |
| escrow-author | escrow | rust | 4 | 2 | 1 | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 5738 | 4733 | 10471 | 5595 | 791 | 16857 | 8428.50 | 5/36 |
| escrow-author | escrow | verus | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5636 | 0 | 5636 | 1584 | 694 | 7914 | 3957.00 | 0/36 |
| escrow-author | escrow | blood | 5 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5742 | 0 | 5742 | 3793 | 153 | 9688 | 4844.00 | 6/36 |
| escrow-author | escrow | gilt | 5 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5632 | 0 | 5632 | 1675 | 55 | 7362 | 3681.00 | 0/36 |
| escrow-author | escrow | rust | 5 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5738 | 0 | 5738 | 3702 | 80 | 9520 | 4760.00 | 6/36 |
| escrow-author | escrow | verus | 5 | 2 | 1 | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 5638 | 3589 | 9227 | 2296 | 123 | 11646 | 5823.00 | 0/36 |
| finance-author | ledger | blood | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5501 | 0 | 5501 | 1672 | 46 | 7219 | 3609.50 | 0/28 |
| finance-author | ledger | rust | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5608 | 0 | 5608 | 1880 | 46 | 7534 | 3767.00 | 2/28 |
| finance-author | ledger | verus | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4860 | 0 | 4860 | 507 | 63 | 5430 | 2715.00 | 0/28 |
| finance-author | transfer | blood | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4781 | 0 | 4781 | 586 | 36 | 5403 | 2701.50 | 2/16 |
| finance-author | transfer | gilt | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4551 | 0 | 4551 | 284 | 29 | 4864 | 2432.00 | 0/16 |
| finance-author | transfer | rust | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4786 | 0 | 4786 | 624 | 46 | 5456 | 2728.00 | 2/16 |
| finance-author | transfer | verus | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4555 | 0 | 4555 | 284 | 33 | 4872 | 2436.00 | 0/16 |
| frontend-search-matrix | pending | elm | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3442 | 0 | 3442 | 72 | 35 | 3549 | 1774.50 |  |
| frontend-search-matrix | pending | gilt-web | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3458 | 0 | 3458 | 36 | 8 | 3502 | 1751.00 |  |
| frontend-search-matrix | pending | mojo | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3440 | 0 | 3440 | 38 | 20 | 3498 | 1749.00 |  |
| frontend-search-matrix | pending | roc | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3468 | 0 | 3468 | 66 | 95 | 3629 | 1814.50 |  |
| frontend-search-matrix | pending | rust | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3442 | 0 | 3442 | 64 | 17 | 3523 | 1761.50 |  |
| frontend-search-matrix | pending | typescript | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3462 | 0 | 3462 | 52 | 16 | 3530 | 1765.00 |  |
| frontend-search-matrix | pending | valen | 3 | 2 | 0 | 0 | 2 | 4 | 0 | 0 | 0 | 0 | 3486 | 3680 | 7166 | 104 | 99 | 7369 |  |  |
| frontend-search-matrix | pending | verus | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3492 | 0 | 3492 | 36 | 7 | 3535 | 1767.50 |  |
| frontend-search-matrix | publish | elm | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3408 | 0 | 3408 | 68 | 36 | 3512 | 1756.00 |  |
| frontend-search-matrix | publish | gilt-web | 3 | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 1 | 1 |  | 0 |  |  |  |  |  |  |
| frontend-search-matrix | publish | mojo | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3408 | 0 | 3408 | 34 | 17 | 3459 | 1729.50 |  |
| frontend-search-matrix | publish | roc | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3434 | 0 | 3434 | 60 | 93 | 3587 | 1793.50 |  |
| frontend-search-matrix | publish | rust | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3412 | 0 | 3412 | 58 | 8 | 3478 | 1739.00 |  |
| frontend-search-matrix | publish | typescript | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3430 | 0 | 3430 | 44 | 16 | 3490 | 1745.00 |  |
| frontend-search-matrix | publish | valen | 3 | 2 | 1 | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 3450 | 1823 | 5273 | 57 | 67 | 5397 | 2698.50 |  |
| frontend-search-matrix | publish | verus | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 3452 | 0 | 3452 | 30 | 16 | 3498 | 1749.00 |  |
| ledger-author | batch | blood | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4768 | 0 | 4768 | 2158 | 250 | 7176 | 3588.00 | 2/28 |
| ledger-author | batch | gilt | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4662 | 0 | 4662 | 592 | 336 | 5590 | 2795.00 | 0/28 |
| ledger-author | batch | rust | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4766 | 0 | 4766 | 1938 | 224 | 6928 | 3464.00 | 2/28 |
| ledger-author | batch | verus | 4 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4666 | 0 | 4666 | 514 | 243 | 5423 | 2711.50 | 0/28 |
| ledger-author | batch | blood | 5 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4772 | 0 | 4772 | 2108 | 39 | 6919 | 3459.50 | 2/28 |
| ledger-author | batch | gilt | 5 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4662 | 0 | 4662 | 552 | 56 | 5270 | 2635.00 | 0/28 |
| ledger-author | batch | rust | 5 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4766 | 0 | 4766 | 2110 | 15 | 6891 | 3445.50 | 2/28 |
| ledger-author | batch | verus | 5 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4668 | 0 | 4668 | 514 | 67 | 5249 | 2624.50 | 0/28 |
| native-transfer-maintenance | overflow | gilt | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4200 | 0 | 4200 | 56 | 7 | 4263 | 2131.50 |  |
| native-transfer-maintenance | overflow | verus | 3 | 2 | 0 | 0 | 2 | 0 | 0 | 2 | 2 | 2 | 4194 |  |  |  |  |  |  |  |
| native-transfer-maintenance | refactor | gilt | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4288 | 0 | 4288 | 77 | 18 | 4383 | 2191.50 |  |
| native-transfer-maintenance | refactor | verus | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4262 | 0 | 4262 | 60 | 7 | 4329 | 2164.50 |  |
| search-author | search | blood | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4872 | 0 | 4872 | 645 | 26 | 5543 | 2771.50 | 2/24 |
| search-author | search | gilt-web | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4747 | 0 | 4747 | 555 | 27 | 5329 | 2664.50 | 0/24 |
| search-author | search | typescript | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 5028 | 0 | 5028 | 1258 | 24 | 6310 | 3155.00 | 2/24 |
| search-author | search | verus | 3 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4730 | 0 | 4730 | 575 | 22 | 5327 | 2663.50 | 0/24 |

## Published targets

Blood 0.0.17. The site reports time per pass. These figures come from the [pinned upstream results](https://github.com/anomalyco/blood-benchmarks/tree/a093f1b164ce82a11b5e2d418816631dace3a19e/results/v0.0.17).

| Workload | Blood ms | Rival | Rival ms | Site verdict |
| --- | --- | --- | --- | --- |
| corpus_log_regex_1t_pipe | 36.347 | rg | 86.211 | Blood faster |
| compiler_pub_fn_1t_pipe | 34.756 | rg | 72.735 | Blood faster |
| corpus_tree_count_mt_nosort | 14.119 | rg | 21.048 | Blood faster |
| compiler_pub_fn_mt | 13.508 | rg | 14.455 | tie |
| compiler_lineage_mt | 11.375 | rg | 12.619 | tie |
| compiler_rare_mt | 11.980 | rg | 12.677 | tie |
| bjq_array_select | 27.037 | jq-1.7 | 415.247 | Blood faster |
| bjq_array_select | 27.037 | jaq-3.2.0 | 497.948 | Blood faster |
| bawk_tsv_sum | 30.402 | gawk | 135.280 | Blood faster |
| bawk_tsv_sum | 30.402 | mawk | 93.728 | Blood faster |
| zlib_compress_l1 | 685.200 | libdeflate | 1205.998 | Blood faster |
| zlib_compress_l6 | 1826.361 | libdeflate | 2516.839 | Blood faster |
| zlib_compress_l9 | 3994.931 | libdeflate | 5375.084 | Blood faster |
| zlib_decompress | 315.263 | libdeflate | 401.397 | Blood faster |
| stream_gsoc | 0.884 | simdjson-od-reuse | 1.257 | Blood faster |
| stream_canada | 3.310 | simdjson-od-reuse | 3.960 | Blood faster |
| stream_citm | 0.982 | simdjson-od-reuse | 1.185 | Blood faster |
| stream_twitter | 0.358 | simdjson-od-reuse | 0.388 | tie |
| dec_photo_4k_jpg420 | 25.762 | libjpeg-turbo | 31.621 | Blood faster |
| dec_ui_4k_vp8l | 18.401 | libwebp | 24.592 | Blood faster |
| dec_photo_4k_vp8 | 79.584 | libwebp | 79.728 | tie |
| enc_photo_4k_jpg420 | 25.946 | libjpeg-turbo | 34.701 | tie |
| direct_canada_it20 | 1.458 | ff-memchr | 2.039 | Blood faster |
| direct_hard_it5 | 37.830 | ff-memchr | 60.237 | Blood faster |
| direct_mesh_it20 | 0.705 | ff-memchr | 0.862 | tie |

WebAssembly sizes in bytes after gzip. Blood 0.0.18.

| Build | Blood | Rust |
| --- | --- | --- |
| built for speed | 70195 | 95585 |
| built for size | 56040 | 74777 |
| then wasm-opt | 52093 | 71464 |
