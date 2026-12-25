import test from 'node:test';
import assert from 'node:assert/strict';
import { debounce } from '../src/timing.mjs';

test('debounce trailing execution invokes fn with the latest arguments', async () => {
  const calls = [];
  const fn = debounce((value) => {
    calls.push(value);
  }, 30);

  fn('first');
  await new Promise((r) => setTimeout(r, 10));
  fn('second');
  await new Promise((r) => setTimeout(r, 10));
  fn('third');

  await new Promise((r) => setTimeout(r, 60));
  assert.deepEqual(calls, ['third']);
});
