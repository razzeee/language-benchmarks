import assert from "node:assert/strict";
import { visible, parity, next_sort, render_sort, render_receipt, render_effort } from "../dashboard.mjs";

const flags = [false, true];
for (const normalized of flags)
  for (const combined of flags) {
    const node = {};
    render_effort(node, normalized, combined);
    assert.match(node.textContent, normalized ? /independent passes/ : combined ? /reasoning/ : /first request/);
  }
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

const attrs = new Map();
const header = {
  setAttribute: (key, value) => attrs.set(key, value),
  removeAttribute: (key) => attrs.delete(key),
};
for (let state = 0n; state < 256n; state++) {
  render_sort(header, state);
  assert.equal(attrs.get("aria-sort"), ["ascending", "descending"][state]);
}
for (const checked of flags)
  for (const matched of flags) {
    const node = {};
    render_receipt(node, checked, matched);
    const label = !checked ? "unchecked" : matched ? "passed" : "failed";
    assert.equal(node.textContent, `Imported Blood receipt. Whole invocation. Output parity: ${label}.`);
  }
