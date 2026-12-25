import test from 'node:test';
import assert from 'node:assert/strict';
import { createStore } from '../src/store.mjs';
import { createHistory, bindHistory } from '../src/history.mjs';

test('new dispatch after undo truncates redo branch cleanly', () => {
  const reducer = (state, action) => {
    if (action.type === 'ADD') return { count: state.count + action.value };
    return state;
  };
  const store = createStore(reducer, { count: 0 });
  const history = createHistory(20);
  const controller = bindHistory(store, history);

  store.dispatch({ type: 'ADD', value: 1 });
  store.dispatch({ type: 'ADD', value: 2 });
  assert.deepEqual(store.getState(), { count: 3 });

  controller.undo();
  assert.deepEqual(store.getState(), { count: 1 });
  assert.equal(history.canRedo(), true);

  store.dispatch({ type: 'ADD', value: 10 });
  assert.deepEqual(store.getState(), { count: 11 });
  assert.equal(history.canRedo(), false, 'future branch must be cleared after new dispatch');

  // Redo should be a no-op
  controller.redo();
  assert.deepEqual(store.getState(), { count: 11 });

  const snap = controller.getSnapshot();
  assert.equal(snap.futureCount, 0);
  assert.equal(snap.pastCount, 2);
});
