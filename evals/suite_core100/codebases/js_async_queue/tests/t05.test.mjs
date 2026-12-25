import test from 'node:test';
import assert from 'node:assert/strict';
import { throttle } from '../src/timing.mjs';

test('throttle does not double-fire leading and trailing calls for a single invocation', async () => {
  const calls = [];
  const fn = throttle((v) => {
    calls.push(v);
  }, 40);

  fn('only');
  await new Promise((r) => setTimeout(r, 80));
  assert.deepEqual(calls, ['only']);

  calls.length = 0;
  fn('lead');
  fn('mid');
  fn('trail');
  await new Promise((r) => setTimeout(r, 80));
  assert.deepEqual(calls, ['lead', 'trail']);
});
