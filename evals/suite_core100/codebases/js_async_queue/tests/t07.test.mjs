import test from 'node:test';
import assert from 'node:assert/strict';
import { createPool } from '../src/pool.mjs';

test('pre-aborted AbortSignal prevents task from executing', async () => {
  const pool = createPool(2);
  const controller = new AbortController();
  controller.abort();

  let ran = false;
  const p = pool.add(
    async () => {
      ran = true;
      return 'nope';
    },
    { signal: controller.signal },
  );

  await assert.rejects(p, { name: 'AbortError' });
  await pool.drain();
  assert.equal(ran, false, 'pre-aborted task must never invoke worker function');
});
