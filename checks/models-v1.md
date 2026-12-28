# Solver model replay, version 1

Run `python3 models.py` with gilt, Z3 and cvc5 on `PATH`, or set `GILT`,
`GILT_Z3` and `GILT_TEST_CVC5` to their executables. The command prints
JSON and exits with status 1 if any classification differs from the expected
result. Run `python3 -m unittest test_models` for the negative controls.

Both programs promise that `caller` returns zero. Only the admitted call
`caller(1, 255, Some(18446744073709551615), Err(65535))` reaches `leaf(1)`.
The contract of `leaf` allows either zero or one for that input. The faulty
implementation returns one. The weak contract case returns zero for every
input, so the caller needs a stronger guarantee to prove its claim.

Split uses `gilt prove --modular --emit` to obtain the queries. This step
requires Z3 even for a cvc5 comparison. Each solver then answers the same
abstract and concrete queries independently. A concrete `unsat` after an
abstract `sat` identifies an insufficient contract. For a concrete `sat`,
Split requests the four argument values from that solver on a fresh run of
the concrete query. Each solver invocation has a five-second wall limit.

The decoder reads two bytes, an `Option<u64>` and a `Result<u8,u16>`.
Zero represents `None`. `Some(n)` has index `n + 1`. The first 256 result
indices represent `Ok`, followed by 65536 `Err` values. The receipt keeps
the raw model and source arguments as strings to preserve large integers.
`gilt samples` checks admission and executes the call. Only a postcondition
failure at the caller's exact claim counts. Invalid models, rejected calls
and calls that satisfy the claim are unreplayable. An unresolved solver
answer or failed tool run leaves classification incomplete.
