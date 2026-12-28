# Quantified fill obligations, version 1

Run `python3 quantified.py` with gilt and Z3 on `PATH`, or set `GILT` and
`GILT_Z3` to their executables. The command checks the frozen manifest and
prints it on success. `quantified.checked_cases()` also returns the source
and both standalone SMT-LIB queries. Spans use zero-based byte offsets with
an exclusive end in the generated ASCII source.

Each array has 4, 64, 1024 or 65536 slots. The bound changes at each step.
The number of quantifiers stays fixed.

* Array read: filling the first `n` slots with one covers every probe below
  `n`. Stopping at `n - 1` leaves the last slot at its initial zero.
* Loop invariant: if the first `i` slots hold one, writing one at `i`
  extends that prefix by one. Writing the value of `i < n - 1` instead
  breaks the invariant on the last iteration.
* Inadmissible cases require an unsigned probe or loop index below zero.
  No state reaches the selected check.

The capture command records the input to the solver during
`gilt runtime fill.gilt --verify` and returns no answer. The compiler must
report an incomplete response. Split removes the timeout and earlier scoped
checks. It keeps the declarations and assumptions before the selected check.
Admission asks whether the implication's premise can hold. Violation asks
whether the original implication can fail. An unsatisfiable admission query
makes the check vacuous.

Only the four-slot controls run through Z3 here. Split also enumerates every
admitted probe and every loop index with every binary suffix. A suffix cell
can represent one or any other value because the invariant tests only
equality to one. The expected answers for larger sizes follow the same
argument. The manifest contains no timing data or observed solver statuses.
