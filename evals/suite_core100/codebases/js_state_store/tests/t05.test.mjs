import test from 'node:test';
import assert from 'node:assert/strict';
import { createStore } from '../src/store.mjs';
import { applyMiddleware, compose } from '../src/middleware.mjs';

test('compose and applyMiddleware execute in right-to-left compose / onion order', () => {
  const add1 = (x) => x + 1;
  const double = (x) => x * 2;
  assert.equal(compose(double, add1)(3), 8);

  const trace = [];
  const mwA = () => (next) => (action) => {
    trace.push('A-before');
    const res = next(action);
    trace.push('A-after');
    return res;
  };
  const mwB = () => (next) => (action) => {
    trace.push('B-before');
    const res = next(action);
    trace.push('B-after');
    return res;
  };

  const store = createStore(
    (state, action) => {
      trace.push('reducer');
      return { count: state.count + (action.value ?? 0) };
    },
    { count: 0 },
    applyMiddleware(mwA, mwB),
  );

  store.dispatch({ type: 'ADD', value: 5 });
  assert.deepEqual(trace, ['A-before', 'B-before', 'reducer', 'B-after', 'A-after']);
  assert.equal(store.getState().count, 5);
});
