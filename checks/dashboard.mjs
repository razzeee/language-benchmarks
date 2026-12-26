import assert from "node:assert/strict";
import { visible, parity, next_sort } from "../dashboard.mjs";

const flags = [false, true];
for (const grouped of flags)
  for (const all of flags)
    for (const web of flags)
      for (const wantWeb of flags) {
        const hidden = grouped && !all && web !== wantWeb;
        assert.equal(visible(grouped, all, web, wantWeb), !hidden);
      }

assert.equal(parity(false, false), 0n);
assert.equal(parity(false, true), 0n);
assert.equal(parity(true, true), 1n);
assert.equal(parity(true, false), 2n);
for (let state = 0n; state < 256n; state++)
  assert.equal(next_sort(state), [1n, 2n][state] ?? 0n);
