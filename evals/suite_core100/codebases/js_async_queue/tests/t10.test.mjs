import test from 'node:test';
import assert from 'node:assert/strict';
import { createPool } from '../src/pool.mjs';

test('shutdown waits until all in-flight and queued tasks settle and rejects new tasks', async () => {
  const pool = createPool(1);
  const completed = [];

  pool.add(async () => {
    await new Promise((r) => setTimeout(r, 30));
    completed.push('first');
  });
  pool.add(async () => {
    await new Promise((r) => setTimeout(r, 20));
    completed.push('second');
  });

  const shutdownPromise = pool.shutdown();
  await assert.rejects(pool.add(async () => 'after-close'), /shutting down/i);

  await shutdownPromise;
  assert.deepEqual(completed, ['first', 'second']);
  assert.deepEqual(pool.stats(), { active: 0, queued: 0, closing: true });
});
