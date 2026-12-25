export function createAbortError(message = 'Task aborted') {
  const err = new Error(message);
  err.name = 'AbortError';
  return err;
}

export function createPool(concurrency = 2) {
  if (concurrency < 1) {
    throw new RangeError('Concurrency must be at least 1');
  }
  const queue = [];
  let active = 0;
  let closing = false;
  const idleWaiters = [];

  function resolveIdleIfReady() {
    if (active === 0 && queue.length === 0) {
      while (idleWaiters.length > 0) {
        const resolve = idleWaiters.shift();
        resolve();
      }
    }
  }

  function runWithTimeout(fn, { timeoutMs, signal }) {
    if (signal?.aborted) {
      return Promise.reject(createAbortError());
    }
    return new Promise((resolve, reject) => {
      let settled = false;
      let timer = null;

      const cleanup = () => {
        if (timer !== null) {
          clearTimeout(timer);
          timer = null;
        }
        if (signal && onAbort) {
          signal.removeEventListener('abort', onAbort);
        }
      };

      const onAbort = () => {
        if (settled) return;
        settled = true;
        cleanup();
        reject(createAbortError());
      };

      if (signal) {
        signal.addEventListener('abort', onAbort, { once: true });
      }

      if (timeoutMs !== undefined && timeoutMs !== null) {
        timer = setTimeout(() => {
          if (settled) return;
          settled = true;
          cleanup();
          const err = new Error(`Task timed out after ${timeoutMs}ms`);
          err.name = 'TimeoutError';
          reject(err);
        }, timeoutMs);
      }

      Promise.resolve()
        .then(() => fn(signal))
        .then(
          (val) => {
            if (settled) return;
            settled = true;
            cleanup();
            resolve(val);
          },
          (err) => {
            if (settled) return;
            settled = true;
            cleanup();
            reject(err);
          },
        );
    });
  }

  function pump() {
    while (active < concurrency && queue.length > 0) {
      const entry = queue.shift();
      if (entry.signal?.aborted) {
        entry.reject(createAbortError());
        continue;
      }
      active += 1;
      runWithTimeout(entry.fn, { timeoutMs: entry.timeoutMs, signal: entry.signal })
        .then(entry.resolve, entry.reject)
        .finally(() => {
          active -= 1;
          pump();
          resolveIdleIfReady();
        });
    }
    resolveIdleIfReady();
  }

  function add(fn, options = {}) {
    if (closing) {
      return Promise.reject(new Error('Pool is shutting down'));
    }
    if (options.signal?.aborted) {
      return Promise.reject(createAbortError());
    }
    return new Promise((resolve, reject) => {
      queue.push({ fn, resolve, reject, timeoutMs: options.timeoutMs, signal: options.signal });
      pump();
    });
  }

  function drain() {
    if (active === 0 && queue.length === 0) {
      return Promise.resolve();
    }
    return new Promise((resolve) => {
      idleWaiters.push(resolve);
    });
  }

  async function shutdown() {
    closing = true;
    await drain();
  }

  function stats() {
    return { active, queued: queue.length, closing };
  }

  return { add, drain, shutdown, stats };
}
