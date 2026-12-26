// Experimental gilt-web output. Integer ABI: bigint, never number.
function f_visible(v_grouped, v_all, v_web, v_want_web) {
  if (!(typeof v_grouped === 'boolean')) throw new TypeError('invalid argument: grouped');
  if (!(typeof v_all === 'boolean')) throw new TypeError('invalid argument: all');
  if (!(typeof v_web === 'boolean')) throw new TypeError('invalid argument: web');
  if (!(typeof v_want_web === 'boolean')) throw new TypeError('invalid argument: want_web');
  const v_result = ((v_grouped && (!v_all)) ? (v_web === v_want_web) : true);
  if (!(typeof v_result === 'boolean')) throw new RangeError('invalid result');
  if (!((v_result === (((!v_grouped) || v_all) || (v_web === v_want_web))))) throw new Error('postcondition: visible');
  return v_result;
}
export { f_visible as visible };
function f_parity(v_checked, v_matched) {
  if (!(typeof v_checked === 'boolean')) throw new TypeError('invalid argument: checked');
  if (!(typeof v_matched === 'boolean')) throw new TypeError('invalid argument: matched');
  const v_result = ((!v_checked) ? 0n : (v_matched ? 1n : 2n));
  if (!(typeof v_result === 'bigint' && v_result >= 0n && v_result <= 255n)) throw new RangeError('invalid result');
  if (!(((v_result === 0n) === (!v_checked)))) throw new Error('postcondition: parity');
  if (!(((v_result === 1n) === (v_checked && v_matched)))) throw new Error('postcondition: parity');
  if (!(((v_result === 2n) === (v_checked && (!v_matched))))) throw new Error('postcondition: parity');
  return v_result;
}
export { f_parity as parity };
function f_next_sort(v_state) {
  if (!(typeof v_state === 'bigint' && v_state >= 0n && v_state <= 255n)) throw new TypeError('invalid argument: state');
  const v_result = ((v_state < 2n) ? (v_state + 1n) : 0n);
  if (!(typeof v_result === 'bigint' && v_result >= 0n && v_result <= 255n)) throw new RangeError('invalid result');
  if (!((v_result <= 2n))) throw new Error('postcondition: next_sort');
  if (!(((v_result === 1n) === (v_state === 0n)))) throw new Error('postcondition: next_sort');
  if (!(((v_result === 2n) === (v_state === 1n)))) throw new Error('postcondition: next_sort');
  return v_result;
}
export { f_next_sort as next_sort };
