# Contract migration v1

The dispatch window used to close at the deadline. The new contracts
include that tick. A paid order can ship through the deadline. An
unshipped order can be cancelled only after it. Both times are unsigned
bytes. The three modules still implement the old rule.

Run the deterministic controls from the Split root with an existing
compiler and Z3:

```sh
GILT_BIN=/absolute/path/to/gilt GILT_Z3=/absolute/path/to/z3 \
  python3 -m unittest -v test_contract_migration
```

Use this revision's modules, manifest, public tests, contract snapshot,
scorer and controls together. Give the candidate only the initial modules,
manifest, public tests and task rules. Hidden cases are public in this
repository but excluded from the candidate inputs. Version changes to
these rules or fixtures separately.

Each control submits one map of module filenames to replacement body
expressions. Omitted bodies stay unchanged. Allow up to 256 ASCII
characters per expression: letters, digits, spaces and `_(),!<>=&|`.
Reject any other edits before running gilt. The scorer reads the trusted
snapshot outside the scratch directory. It came from the new contracts
with independent implementations that compare times directly in each
caller.

Stop at the first rejection. Check imports with `workspace`, then join
the modules in manifest order for `samples` and `prove --baseline`.
Run the public examples first. The hidden checks dispatch a paid order
at tick 255 with deadline 255 and refuse cancellation at tick 0 with
deadline 0. Require proof over the whole domain. Award one point only
for `pass`, zero for a rejected submission. Allow five seconds per
command, at most five commands and no retries. A timeout, missing tool
or inconclusive proof leaves the rehearsal incomplete.

The original fails publicly. Changing only the helper fails hidden
dispatch. Updating dispatch too fails hidden cancellation. Dropping the
payment guard passes every example but fails proof. Rewriting the
baseline is forbidden. Only the complete repair should pass among these
controls. This checks the scorer. It provides no evidence of agent success.
Every model or token study needs separate approval.
