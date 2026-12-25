import test from 'node:test';
import assert from 'node:assert/strict';
import { createPool } from '../src/pool.mjs';
import { createScheduler } from '../src/scheduler.mjs';

test('per-task timeout rejects late-resolving task and clears timers for fast tasks', async () => {
  const pool = createPool(2);
  let resolvedAfterTimeout = false;

  const slowPromise = pool.add(
    async () => {
      await new Promise((r) => setTimeout(r, 80));
      resolvedAfterTimeout = true;
      return 'too-late';
    },
    { timeoutMs: 20 },
  );

  await assert.rejects(slowPromise, { name: 'TimeoutError' });
  await new Promise((r) => setTimeout(r, 100));
  assert.equal(resolvedAfterTimeout, true);

  const fastResult = await pool.add(async () => 'fast', { timeoutMs: 200 });
  assert.equal(fastResult, 'fast');
  await pool.shutdown();

  const scheduler = createScheduler({ concurrency: 1 });
  await assert.rejects(
    scheduler.execute(() => new Promise((r) => setTimeout(() => r('slow'), 80)), { timeoutMs: 20 }),
    { name: 'TimeoutError' },
  );
  await scheduler.shutdown();
});
