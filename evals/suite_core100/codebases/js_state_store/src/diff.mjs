export function computeDiff(prev, next, basePath = '') {
  if (Object.is(prev, next)) {
    return [];
  }
  const diffs = [];

  if (Array.isArray(prev) && Array.isArray(next)) {
    const maxLen = Math.max(prev.length, next.length);
    for (let i = 0; i < maxLen; i += 1) {
      const path = `${basePath}[${i}]`;
      if (i >= prev.length) {
        diffs.push({ op: 'add', path, value: structuredClone(next[i]) });
      } else if (i >= next.length) {
        diffs.push({ op: 'remove', path, oldValue: structuredClone(prev[i]) });
      } else {
        diffs.push(...computeDiff(prev[i], next[i], path));
      }
    }
    return diffs;
  }

  if (
    typeof prev === 'object' &&
    prev !== null &&
    typeof next === 'object' &&
    next !== null &&
    !Array.isArray(prev) &&
    !Array.isArray(next)
  ) {
    const keys = new Set([...Object.keys(prev), ...Object.keys(next)]);
    for (const key of keys) {
      const path = basePath ? `${basePath}.${key}` : key;
      const inPrev = Object.prototype.hasOwnProperty.call(prev, key);
      const inNext = Object.prototype.hasOwnProperty.call(next, key);
      if (!inPrev && inNext) {
        diffs.push({ op: 'add', path, value: structuredClone(next[key]) });
      } else if (inPrev && !inNext) {
        diffs.push({ op: 'remove', path, oldValue: structuredClone(prev[key]) });
      } else {
        diffs.push(...computeDiff(prev[key], next[key], path));
      }
    }
    return diffs;
  }

  diffs.push({
    op: 'replace',
    path: basePath || '$',
    oldValue: structuredClone(prev),
    value: structuredClone(next),
  });
  return diffs;
}

export function applySnapshot(store, snapshot) {
  const cloned = structuredClone(snapshot);
  store.replaceState(cloned, { resetSubscribers: true });
  return store.getState();
}
