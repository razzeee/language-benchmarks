import {canPublish} from './policy.mjs';

export function createSearch(patch) {
  const guards = {success: 'always', failure: 'always', ...patch};
  let current = 0n;
  let active = false;
  let display = '';

  function start(request) {
    const ticket = ++current;
    active = true;
    display = '';
    function publish(kind, text) {
      const allowed = {
        always: true,
        never: false,
        active,
        current: current === ticket,
        accepted: canPublish(current, ticket, active),
      };
      if (allowed[guards[kind]]) {
        display = text;
        active = false;
      }
    }
    return request.then(
      value => publish('success', value),
      error => publish('failure', error.message),
    );
  }

  return {
    start,
    cancel() { active = false; },
    snapshot() { return [active, display]; },
  };
}
