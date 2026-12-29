# Integer spelling, version 1

Run `GILT_BIN=/path/to/gilt python3 integer_spelling.py` with a compiler
that accepts `uint8`, `byte` and `uint64`. The JSON contains one task, its
three starters, the planned orders and six fixed patch scores.

The short signature uses `u8` and `u64`. The descriptive signature uses
`uint8` and `uint64`. The byte variant keeps `uint64` to isolate the choice
between `byte` and `uint8`. All three use `bool`. The scorer replaces only
the zero body in a copy of the reviewed starter. It checks all 512 inputs
for a pass. A postcondition failure returns the offending arguments as
feedback. Other errors stop the rehearsal. The exclusive patch misses the
enabled fee at 127. `format_changed` records whether `gilt fmt` changed the
copy after scoring. Formatting never earns or loses credit.

The rehearsal scores each pair once. The six orders describe a future
study. Assign each order once per block of six matched runs so each variant
appears twice in each position. Start each task with a fresh context. Keep
the model, settings, task text, review and budget fixed. Accept only body
edits and allow the same aliases in every condition. After a failure,
return only the counterexample and allow one repair. Report first and final
correctness, repair requests, input and output tokens by attempt, and
format changes separately. Null repairs and tokens mean unmeasured.

For a separate human study, balance orders across readers. Ask readers to
identify the input range and the fee at the boundary. Report answer accuracy,
reading time and spelling preference separately from model results.
Human studies, model or token trials and changes to canonical spelling each
require explicit approval.
