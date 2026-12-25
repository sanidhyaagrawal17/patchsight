import test from 'node:test';
import assert from 'node:assert/strict';
import { MinHeap } from '../src/heap.mjs';

test('MinHeap siftDown picks the right child when right child is smaller than left child', () => {
  const heap = new MinHeap();
  for (const n of [10, 5, 2, 8, 7, 1, 3, 9, 4, 6]) {
    heap.push(n);
  }

  const out = [];
  while (heap.size > 0) {
    out.push(heap.pop());
  }
  assert.deepEqual(out, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
});
