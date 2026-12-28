import { readFileSync } from "node:fs";
import { getHeapStatistics } from "node:v8";
import { pathToFileURL } from "node:url";

const [dir, target, mode, kind, use] = process.argv.slice(2);
const wasm = target === "wasm";
const api = wasm
  ? new WebAssembly.Instance(new WebAssembly.Module(readFileSync(`${dir}/program.wasm`))).exports
  : await import(pathToFileURL(`${dir}/program.mjs`));
if (mode === "startup") process.exit(0);

const name = use === "immediate" ? `${kind}_now` : kind === "result" ? "result_value" : kind;
const call = api[name];
const inputs = readFileSync(0, "utf8").trim().split("\n").map(BigInt);
const values = new Array(inputs.length);
function batch() {
  for (let i = 0; i < inputs.length; i++) values[i] = call(inputs[i]);
}
for (let i = 0; i < 5; i++) batch();
if (mode === "time") {
  const start = process.hrtime.bigint();
  batch();
  console.log(String(process.hrtime.bigint() - start));
} else if (mode === "profile") {
  const start = getHeapStatistics().total_allocated_bytes;
  batch();
  const end = getHeapStatistics().total_allocated_bytes;
  console.log(Number.isSafeInteger(start) && Number.isSafeInteger(end) ? end - start : "unavailable");
} else {
  batch();
}

function unsigned(x) {
  return wasm ? BigInt.asUintN(64, x) : x;
}
console.log(values.map(value => Array.isArray(value)
  ? `${value[0]} ${unsigned(value[1])}` : String(unsigned(value))).join("\n"));
