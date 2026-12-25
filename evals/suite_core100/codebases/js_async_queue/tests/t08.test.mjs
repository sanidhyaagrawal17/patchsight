import test from 'node:test';
import assert from 'node:assert/strict';
import { retryWithBackoff } from '../src/scheduler.mjs';

test('retryWithBackoff stops immediately on non-retryable errors and retries retryable ones', async () => {
  let nonRetryCalls = 0;
  await assert.rejects(
    retryWithBackoff(
      async () => {
        nonRetryCalls += 1;
        const err = new Error('bad request');
        err.status = 400;
        throw err;
      },
      {
        retries: 3,
        baseDelayMs: 1,
        shouldRetry: (err) => err.status >= 500,
      },
    ),
    /bad request/,
  );
  assert.equal(nonRetryCalls, 1, 'non-retryable error must not be retried');

  let retryCalls = 0;
  const result = await retryWithBackoff(
    async () => {
      retryCalls += 1;
      if (retryCalls < 3) {
        const err = new Error('server error');
        err.status = 503;
        throw err;
      }
      return 'recovered';
    },
    {
      retries: 3,
      baseDelayMs: 1,
      shouldRetry: (err) => err.status >= 500,
    },
  );
  assert.equal(result, 'recovered');
  assert.equal(retryCalls, 3);
});
