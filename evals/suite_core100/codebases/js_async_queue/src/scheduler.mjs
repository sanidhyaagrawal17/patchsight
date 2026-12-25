import { createPool } from './pool.mjs';

export function createScheduler({ breaker = null, concurrency = 2 } = {}) {
  const pool = createPool(concurrency);

  function execute(fn, options = {}) {
    return pool.add(async (signal) => {
      if (breaker && !breaker.canExecute()) {
        const err = new Error('Circuit breaker is open');
        err.name = 'CircuitOpenError';
        throw err;
      }
      try {
        const result = await fn(signal);
        if (breaker) breaker.recordSuccess();
        return result;
      } catch (err) {
        if (breaker) breaker.recordFailure();
        throw err;
      }
    }, options);
  }

  return {
    execute,
    drain: pool.drain,
    shutdown: pool.shutdown,
    stats: pool.stats,
  };
}

export async function retryWithBackoff(fn, options = {}) {
  const retries = options.retries ?? 3;
  const baseDelayMs = options.baseDelayMs ?? 1;
  const shouldRetry = options.shouldRetry ?? (() => true);
  let lastError;

  for (let attempt = 0; attempt <= retries; attempt += 1) {
    try {
      return await fn(attempt);
    } catch (err) {
      lastError = err;
      if (attempt === retries || !shouldRetry(err)) {
        throw err;
      }
      const delay = baseDelayMs * (2 ** attempt);
      await new Promise((resolve) => setTimeout(resolve, delay));
    }
  }
  throw lastError;
}

export function createBatchCoalescer({ batchSize = 3, flushFn }) {
  let buffer = [];
  const flushPromises = [];

  function flush() {
    if (buffer.length === 0) return Promise.resolve();
    const chunk = buffer;
    buffer = [];
    const p = Promise.resolve().then(() => flushFn(chunk));
    flushPromises.push(p);
    return p;
  }

  function push(item) {
    buffer.push(item);
    if (buffer.length >= batchSize) {
      return flush();
    }
    return null;
  }

  async function close() {
    await flush();
    await Promise.all(flushPromises);
  }

  return {
    push,
    flush,
    close,
    pendingCount: () => buffer.length,
  };
}
