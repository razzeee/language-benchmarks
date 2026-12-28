# Stale result repair v1

Repair the success and failure callbacks in a search controller. Starting
a request clears the display and supersedes earlier requests. Only the
latest request can publish a result or error, and only while active.
Publication and cancellation both end activity. An ignored callback must
leave the display and activity unchanged.

Run the controls from the Split root with Node 22 or later, gilt-web and Z3:

```sh
GILT_WEB=/absolute/path/to/gilt-web GILT_Z3=/absolute/path/to/z3 \
  python3 -m unittest -v test_stale_result
```

Give the candidate the task and edit rules above and below, the controller,
policy, contracts, replay driver and public traces. Each trace starts fresh.
Completion indices count starts from zero. Each pair checks activity and
display text after the preceding event.

Submit one map with optional `success` and `failure` keys. Both guards
default to `always`. Choose `always`, `never`, `active` for any active
request, `current` for a matching ticket, or `accepted` for the gilt
policy decision. Reject any other edit before compilation.

Keep the remaining rules, scorer, hidden traces and controls outside the
candidate inputs. Freeze all files together at this revision. Use a new
version for changes.

Build the policy against the trusted contracts once. Run the public traces
first. Then deliver an old success after a new success, deliver old results
and errors while the new request is pending, and deliver a cancelled success.
Stop at the first mismatch. Allow five seconds per command, at most five
commands and no retries. A timeout, missing tool, build failure or driver
error leaves the rehearsal incomplete. Award one point for `pass` and zero
for rejected edits or mismatches.

The original publishes a cancelled error. Fixing only the failure guard
passes public checks but overwrites the new result. Activity alone admits
older requests. Ticket equality alone admits cancelled requests. Using
the policy in both callbacks passes. These traces test the scorer on fixed
orders. They give no estimate of agent success. Each model or token study
requires separate approval.
