import test from 'node:test';
import assert from 'node:assert/strict';
import { createCircuitBreaker } from '../src/breaker.mjs';
import { createScheduler } from '../src/scheduler.mjs';

test('circuit breaker re-opens immediately when half-open probe fails', async () => {
  let clock = 1000;
  const breaker = createCircuitBreaker({
    failureThreshold: 2,
    cooldownMs: 50,
    now: () => clock,
  });
  const scheduler = createScheduler({ breaker, concurrency: 2 });

  // Trip the breaker
  await assert.rejects(scheduler.execute(async () => { throw new Error('f1'); }), /f1/);
  await assert.rejects(scheduler.execute(async () => { throw new Error('f2'); }), /f2/);
  assert.equal(breaker.getState(), 'open');

  // Advance past cooldown -> half-open probe
  clock += 60;
  assert.equal(breaker.getState(), 'half-open');

  // Probe fails -> must re-open IMMEDIATELY with fresh cooldown
  await assert.rejects(scheduler.execute(async () => { throw new Error('probe-fail'); }), /probe-fail/);
  assert.equal(breaker.getState(), 'open');

  // Next call before new cooldown elapses must be rejected as CircuitOpenError
  clock += 10;
  await assert.rejects(scheduler.execute(async () => 'should-not-run'), { name: 'CircuitOpenError' });
});
