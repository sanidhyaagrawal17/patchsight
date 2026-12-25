import test from 'node:test';
import assert from 'node:assert/strict';
import { createPool } from '../src/pool.mjs';
import { createScheduler } from '../src/scheduler.mjs';

test('concurrency pool and scheduler drain subsequent tasks after a worker rejects', async () => {
  const pool = createPool(1);
  const executed = [];

  const p1 = pool.add(async () => {
    executed.push('t1');
    throw new Error('boom');
  });
  const p2 = pool.add(async () => {
    executed.push('t2');
    return 'ok-2';
  });
  const p3 = pool.add(async () => {
    executed.push('t3');
    return 'ok-3';
  });

  await assert.rejects(p1, /boom/);
  assert.equal(await p2, 'ok-2');
  assert.equal(await p3, 'ok-3');
  await pool.drain();
  assert.deepEqual(executed, ['t1', 't2', 't3']);
  assert.deepEqual(pool.stats(), { active: 0, queued: 0, closing: false });

  const scheduler = createScheduler({ concurrency: 1 });
  await assert.rejects(scheduler.execute(async () => { throw new Error('sched-fail'); }), /sched-fail/);
  assert.equal(await scheduler.execute(async () => 'sched-ok'), 'sched-ok');
  await scheduler.shutdown();
});
