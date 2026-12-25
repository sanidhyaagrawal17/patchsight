import test from 'node:test';
import assert from 'node:assert/strict';
import { createBatchCoalescer } from '../src/scheduler.mjs';

test('batch coalescer flushes immediately when exact batchSize boundary is reached', async () => {
  const batches = [];
  const coalescer = createBatchCoalescer({
    batchSize: 3,
    flushFn: (items) => {
      batches.push(items);
    },
  });

  coalescer.push('a');
  coalescer.push('b');
  assert.equal(coalescer.pendingCount(), 2);
  assert.equal(batches.length, 0);

  await coalescer.push('c');
  assert.equal(coalescer.pendingCount(), 0, 'buffer must flush at exact batchSize=3');
  assert.deepEqual(batches, [['a', 'b', 'c']]);

  coalescer.push('d');
  await coalescer.close();
  assert.deepEqual(batches, [['a', 'b', 'c'], ['d']]);
});
