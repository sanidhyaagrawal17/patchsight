export function createHistory(maxEntries = 50) {
  let past = [];
  let present = undefined;
  let future = [];
  let initialized = false;

  function init(initialState) {
    past = [];
    present = structuredClone(initialState);
    future = [];
    initialized = true;
  }

  function record(nextState) {
    if (!initialized) {
      init(nextState);
      return;
    }
    past.push(present);
    if (past.length > maxEntries) {
      past.shift();
    }
    present = structuredClone(nextState);
    future = [];
  }

  function canUndo() {
    return past.length > 0;
  }

  function canRedo() {
    return future.length > 0;
  }

  function undo() {
    if (!canUndo()) return present;
    future.unshift(present);
    present = past.pop();
    return structuredClone(present);
  }

  function redo() {
    if (!canRedo()) return present;
    past.push(present);
    present = future.shift();
    return structuredClone(present);
  }

  function getSnapshot() {
    return {
      pastCount: past.length,
      present: structuredClone(present),
      futureCount: future.length,
    };
  }

  return {
    init,
    record,
    canUndo,
    canRedo,
    undo,
    redo,
    getSnapshot,
  };
}

export function bindHistory(store, history) {
  store.attachHistory(history);
  return {
    undo() {
      if (!history.canUndo()) return store.getState();
      const prev = history.undo();
      store.replaceState(prev);
      return store.getState();
    },
    redo() {
      if (!history.canRedo()) return store.getState();
      const next = history.redo();
      store.replaceState(next);
      return store.getState();
    },
    getSnapshot: history.getSnapshot,
  };
}
