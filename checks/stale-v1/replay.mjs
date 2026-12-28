import {isDeepStrictEqual} from 'node:util';
import {createSearch} from './controller.mjs';

const [patch, traces] = process.argv.slice(2).map(text => JSON.parse(text));
for (const trace of traces) {
  const search = createSearch(patch);
  const pending = [];
  for (const step of trace) {
    if (step === 'start') {
      const request = Promise.withResolvers();
      pending.push({...request, done: search.start(request.promise)});
    } else if (step === 'cancel') {
      search.cancel();
    } else if (Array.isArray(step)) {
      if (!isDeepStrictEqual(search.snapshot(), step)) {
        console.log('mismatch');
        process.exit(0);
      }
    } else {
      const [kind, index] = step.split(':');
      const request = pending[index];
      if (kind === 'success') request.resolve(`result ${index}`);
      else if (kind === 'failure') request.reject(Error(`error ${index}`));
      else throw Error(step);
      await request.done;
    }
  }
}
console.log('pass');
