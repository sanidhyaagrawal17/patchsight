from __future__ import annotations

from evals.schema import EvalTask

TASKS_JS_30: list[EvalTask] = [
    # ------------------------------------------------------------------
    # js_state_store (10 tasks)
    # ------------------------------------------------------------------
    EvalTask(
        task_id="js-store-01",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_state_store",
        bug_mutations={
            "src/store.mjs": [
                (
                    "if (!Object.prototype.hasOwnProperty.call(b, key) || !Object.is(a[key], b[key])) {",
                    "if (!Object.prototype.hasOwnProperty.call(b, key) || a[key] !== b[key]) {",
                ),
            ],
            "src/selectors.mjs": [
                (
                    "if (!Object.is(prevArgs[i], nextArgs[i])) {",
                    "if (prevArgs[i] !== nextArgs[i]) {",
                ),
            ],
        },
        test_command="node --test tests/t01.test.mjs",
        problem_statement=(
            "State updates and selector memoization mishandle NaN and signed zero (+0 / -0) values. "
            "Dispatching NaN over NaN triggers redundant notifications, and switching between -0 and +0 "
            "is incorrectly treated as unchanged in both the store and memoized selectors."
        ),
        target_files=["src/store.mjs", "src/selectors.mjs"],
    ),
    EvalTask(
        task_id="js-store-02",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_state_store",
        bug_mutations={
            "src/selectors.mjs": [
                (
                    "for (let i = 0; i < prevArgs.length; i += 1) {",
                    "for (let i = 0; i < 1; i += 1) {",
                ),
            ],
        },
        test_command="node --test tests/t02.test.mjs",
        problem_statement=(
            "A memoized selector with multiple input selectors returns stale cached values when only "
            "a later input selector (not the first) changes."
        ),
        target_files=["src/selectors.mjs"],
    ),
    EvalTask(
        task_id="js-store-03",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_state_store",
        bug_mutations={
            "src/store.mjs": [
                (
                    "const snapshot = Array.from(currentListeners);\n    for (const listener of snapshot) {\n      if (currentListeners.has(listener)) {\n        listener();\n      }\n    }",
                    "for (const listener of currentListeners) {\n      currentListeners.clear();\n      listener();\n    }",
                ),
            ],
        },
        test_command="node --test tests/t03.test.mjs",
        problem_statement=(
            "When a subscriber unsubscribes itself during store notification, other active listeners "
            "registered after it are skipped or dropped unexpectedly."
        ),
        target_files=["src/store.mjs"],
    ),
    EvalTask(
        task_id="js-store-04",
        category="javascript_multifile",
        difficulty="hard",
        codebase_dir="js_state_store",
        bug_mutations={
            "src/history.mjs": [
                (
                    "present = structuredClone(nextState);\n    future = [];",
                    "present = structuredClone(nextState);\n    // preserve future",
                ),
            ],
            "src/store.mjs": [
                (
                    "history.record(currentState);",
                    "history.record(prevState);",
                ),
            ],
        },
        test_command="node --test tests/t04.test.mjs",
        problem_statement=(
            "After undoing one or more actions and then dispatching a brand-new action, the redo "
            "branch is not truncated and history snapshots fall out of sync with the store's current state."
        ),
        target_files=["src/history.mjs", "src/store.mjs"],
    ),
    EvalTask(
        task_id="js-store-05",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_state_store",
        bug_mutations={
            "src/middleware.mjs": [
                (
                    "return funcs.reduce((a, b) => (...args) => a(b(...args)));",
                    "return funcs.reduce((a, b) => (...args) => b(a(...args)));",
                ),
            ],
            "src/store.mjs": [
                (
                    "if (typeof enhancer === 'function') {\n    return enhancer(createStore)(reducer, initialState);\n  }",
                    "if (false && typeof enhancer === 'function') {\n    return enhancer(createStore)(reducer, initialState);\n  }",
                ),
            ],
        },
        test_command="node --test tests/t05.test.mjs",
        problem_statement=(
            "Middleware execution order is broken: composed functions run in the wrong order and "
            "middleware enhancers passed to createStore are not properly invoked around dispatch."
        ),
        target_files=["src/middleware.mjs", "src/store.mjs"],
    ),
    EvalTask(
        task_id="js-store-06",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_state_store",
        bug_mutations={
            "src/store.mjs": [
                (
                    "if (batchDepth === 0 && hasPendingNotify) {",
                    "if (batchDepth <= 1 && hasPendingNotify) {",
                ),
            ],
        },
        test_command="node --test tests/t06.test.mjs",
        problem_statement=(
            "Nested batch() calls fire subscriber notifications prematurely before the outermost batch "
            "has finished executing all dispatches."
        ),
        target_files=["src/store.mjs"],
    ),
    EvalTask(
        task_id="js-store-07",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_state_store",
        bug_mutations={
            "src/diff.mjs": [
                (
                    "diffs.push({ op: 'add', path, value: structuredClone(next[i]) });",
                    "diffs.push({ op: 'add', path, value: next[i] });",
                ),
                (
                    "diffs.push({ op: 'remove', path, oldValue: structuredClone(prev[i]) });",
                    "diffs.push({ op: 'remove', path, oldValue: prev[i] });",
                ),
            ],
        },
        test_command="node --test tests/t07.test.mjs",
        problem_statement=(
            "Mutating objects inside array add/remove entries returned by computeDiff leaks those "
            "mutations back into the original source arrays."
        ),
        target_files=["src/diff.mjs"],
    ),
    EvalTask(
        task_id="js-store-08",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_state_store",
        bug_mutations={
            "src/store.mjs": [
                (
                    "for (const key of Object.keys(value)) {\n    deepFreeze(value[key]);\n  }",
                    "return value;",
                ),
            ],
        },
        test_command="node --test tests/t08.test.mjs",
        problem_statement=(
            "Nested objects and arrays inside store state are mutable after initialization and dispatch, "
            "violating the store's deep immutability guarantee."
        ),
        target_files=["src/store.mjs"],
    ),
    EvalTask(
        task_id="js-store-09",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_state_store",
        bug_mutations={
            "src/selectors.mjs": [
                (
                    "const inputs = inputSelectors.map((sel) => sel(...args));",
                    "let inputs = [];\n    try {\n      inputs = inputSelectors.map((sel) => sel(...args));\n    } catch {\n      return undefined;\n    }",
                ),
            ],
        },
        test_command="node --test tests/t09.test.mjs",
        problem_statement=(
            "When an input selector throws an error, createSelector silently swallows the exception "
            "and returns undefined instead of propagating the error to the caller."
        ),
        target_files=["src/selectors.mjs"],
    ),
    EvalTask(
        task_id="js-store-10",
        category="javascript_multifile",
        difficulty="hard",
        codebase_dir="js_state_store",
        bug_mutations={
            "src/diff.mjs": [
                (
                    "store.replaceState(cloned, { resetSubscribers: true });",
                    "store.replaceState(cloned);",
                ),
            ],
            "src/store.mjs": [
                (
                    "if (resetSubscribers) {\n      currentListeners.clear();\n    }",
                    "if (resetSubscribers) {\n      // noop\n    }",
                ),
            ],
        },
        test_command="node --test tests/t10.test.mjs",
        problem_statement=(
            "Restoring a state snapshot via applySnapshot leaves stale subscribers attached to the store, "
            "causing old listeners to fire on subsequent dispatches."
        ),
        target_files=["src/diff.mjs", "src/store.mjs"],
    ),
    # ------------------------------------------------------------------
    # js_router_http (10 tasks)
    # ------------------------------------------------------------------
    EvalTask(
        task_id="js-router-01",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_router_http",
        bug_mutations={
            "src/router.mjs": [
                (
                    "if (scoreA !== scoreB) {\n      return scoreB - scoreA;\n    }",
                    "if (scoreA !== scoreB) {\n      return scoreA - scoreB;\n    }",
                ),
            ],
        },
        test_command="node --test tests/t01.test.mjs",
        problem_statement=(
            "Static routes such as /users/me are shadowed by parameterized routes like /users/:id "
            "when the parameterized route is registered first."
        ),
        target_files=["src/router.mjs"],
    ),
    EvalTask(
        task_id="js-router-02",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_router_http",
        bug_mutations={
            "src/router.mjs": [
                (
                    "params[key] = decodeURIComponent(reqSegs[u]);",
                    "params[key] = reqSegs[u];",
                ),
                (
                    "const remaining = reqSegs.slice(u).map((part) => decodeURIComponent(part));",
                    "const remaining = reqSegs.slice(u);",
                ),
            ],
        },
        test_command="node --test tests/t02.test.mjs",
        problem_statement=(
            "Percent-encoded route parameters and wildcard segments (such as %20 and %2F) are returned "
            "raw instead of URL-decoded."
        ),
        target_files=["src/router.mjs"],
    ),
    EvalTask(
        task_id="js-router-03",
        category="javascript_multifile",
        difficulty="hard",
        codebase_dir="js_router_http",
        bug_mutations={
            "src/query.mjs": [
                (
                    "while (end > 1 && path.charCodeAt(end - 1) === 47) {\n    end -= 1;\n  }",
                    "// trailing slashes left intact",
                ),
            ],
            "src/router.mjs": [
                (
                    "const normalized = stripTrailingSlash(rawPath);",
                    "const normalized = rawPath;",
                ),
            ],
        },
        test_command="node --test tests/t03.test.mjs",
        problem_statement=(
            "Trailing slash normalization is inconsistent between query path helpers and route matching, "
            "causing /users and /users/ to fail to match the same route."
        ),
        target_files=["src/query.mjs", "src/router.mjs"],
    ),
    EvalTask(
        task_id="js-router-04",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_router_http",
        bug_mutations={
            "src/query.mjs": [
                (
                    "return decodeURIComponent(value.replace(/\\+/g, ' '));",
                    "return decodeURIComponent(value);",
                ),
                (
                    "if (Array.isArray(result[key])) {\n        result[key].push(val);\n      } else {\n        result[key] = [result[key], val];\n      }",
                    "result[key] = val;",
                ),
            ],
            "src/router.mjs": [
                (
                    "const query = parseQuery(queryPart);",
                    "const query = {};",
                ),
            ],
        },
        test_command="node --test tests/t04.test.mjs",
        problem_statement=(
            "Query string parsing drops repeated keys instead of collecting them into arrays, fails to "
            "decode '+' as a space, and router match results return empty query objects."
        ),
        target_files=["src/query.mjs", "src/router.mjs"],
    ),
    EvalTask(
        task_id="js-router-05",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_router_http",
        bug_mutations={
            "src/cookies.mjs": [
                (
                    "if (options.maxAge !== undefined && options.maxAge !== null) {",
                    "if (options.maxAge) {",
                ),
                (
                    "parts.push(`SameSite=${map[normalized]}`);",
                    "parts.push(`SameSite=${options.sameSite}`);",
                ),
            ],
        },
        test_command="node --test tests/t05.test.mjs",
        problem_statement=(
            "serializeCookie omits Max-Age=0 when clearing a cookie and fails to normalize SameSite "
            "casing (e.g. 'lax' should serialize as 'SameSite=Lax')."
        ),
        target_files=["src/cookies.mjs"],
    ),
    EvalTask(
        task_id="js-router-06",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_router_http",
        bug_mutations={
            "src/cookies.mjs": [
                (
                    "const name = trimmed.slice(0, eqIndex).trim();\n    const rawValue = trimmed.slice(eqIndex + 1).trim();",
                    "const [namePart, valuePart = ''] = trimmed.split('=');\n    const name = namePart.trim();\n    const rawValue = valuePart.trim();",
                ),
            ],
        },
        test_command="node --test tests/t06.test.mjs",
        problem_statement=(
            "Cookie values containing '=' characters (such as base64 tokens) are silently truncated "
            "during parsing."
        ),
        target_files=["src/cookies.mjs"],
    ),
    EvalTask(
        task_id="js-router-07",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_router_http",
        bug_mutations={
            "src/etag.mjs": [
                (
                    "// RFC 9110 weak comparison for If-None-Match: opaque tag values match regardless of W/ prefix\n    if (candidate.value === current.value) {",
                    "if (!candidate.weak && !current.weak && candidate.value === current.value) {",
                ),
            ],
        },
        test_command="node --test tests/t07.test.mjs",
        problem_statement=(
            "If-None-Match ETag matching fails to apply RFC 9110 weak comparison when either the "
            "header tag or current ETag uses the weak W/ prefix."
        ),
        target_files=["src/etag.mjs"],
    ),
    EvalTask(
        task_id="js-router-08",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_router_http",
        bug_mutations={
            "src/negotiate.mjs": [
                (
                    "if (b.q !== a.q) return b.q - a.q;",
                    "if (a.q !== b.q) return a.q - b.q;",
                ),
            ],
        },
        test_command="node --test tests/t08.test.mjs",
        problem_statement=(
            "Accept header content negotiation picks the lowest-priority media type instead of the "
            "highest quality-weighted (q=) match."
        ),
        target_files=["src/negotiate.mjs"],
    ),
    EvalTask(
        task_id="js-router-09",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_router_http",
        bug_mutations={
            "src/router.mjs": [
                (
                    "if (seg === '*') return 0; // wildcard lowest priority",
                    "if (seg === '*') return 3; // wildcard priority bug",
                ),
            ],
        },
        test_command="node --test tests/t09.test.mjs",
        problem_statement=(
            "Wildcard routes like /api/* greedily match requests that should be handled by more "
            "specific static or parameterized routes such as /api/health or /api/v1/:resource."
        ),
        target_files=["src/router.mjs"],
    ),
    EvalTask(
        task_id="js-router-10",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_router_http",
        bug_mutations={
            "src/router.mjs": [
                (
                    "const candidateMethods = upperMethod === 'HEAD' ? ['HEAD', 'GET'] : [upperMethod];",
                    "const candidateMethods = [upperMethod];",
                ),
            ],
        },
        test_command="node --test tests/t10.test.mjs",
        problem_statement=(
            "HEAD requests return null when only a GET route is registered, instead of falling back "
            "to the matching GET handler."
        ),
        target_files=["src/router.mjs"],
    ),
    # ------------------------------------------------------------------
    # js_async_queue (10 tasks)
    # ------------------------------------------------------------------
    EvalTask(
        task_id="js-queue-01",
        category="javascript_multifile",
        difficulty="hard",
        codebase_dir="js_async_queue",
        bug_mutations={
            "src/pool.mjs": [
                (
                    ".then(entry.resolve, entry.reject)\n        .finally(() => {\n          active -= 1;\n          pump();\n          resolveIdleIfReady();\n        });",
                    ".then((val) => {\n          entry.resolve(val);\n          active -= 1;\n          pump();\n          resolveIdleIfReady();\n        }, entry.reject);",
                ),
            ],
            "src/scheduler.mjs": [
                (
                    "if (breaker) breaker.recordFailure();\n        throw err;",
                    "if (breaker) breaker.recordFailure();\n        return undefined;",
                ),
            ],
        },
        test_command="node --test tests/t01.test.mjs",
        problem_statement=(
            "When a queued worker rejects, the concurrency pool leaks the active slot and stops "
            "draining remaining tasks, while the scheduler swallows worker errors instead of rejecting."
        ),
        target_files=["src/pool.mjs", "src/scheduler.mjs"],
    ),
    EvalTask(
        task_id="js-queue-02",
        category="javascript_multifile",
        difficulty="hard",
        codebase_dir="js_async_queue",
        bug_mutations={
            "src/breaker.mjs": [
                (
                    "if (state === 'half-open') {\n      state = 'open';\n      openedAt = now();\n      failures = failureThreshold;\n      return;\n    }",
                    "if (state === 'half-open') {\n      return;\n    }",
                ),
            ],
            "src/scheduler.mjs": [
                (
                    "if (breaker) breaker.recordFailure();",
                    "if (false && breaker) breaker.recordFailure();",
                ),
            ],
        },
        test_command="node --test tests/t02.test.mjs",
        problem_statement=(
            "A circuit breaker does not immediately re-open when a half-open probe fails, and the "
            "scheduler fails to report task rejections to the breaker."
        ),
        target_files=["src/breaker.mjs", "src/scheduler.mjs"],
    ),
    EvalTask(
        task_id="js-queue-03",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_async_queue",
        bug_mutations={
            "src/heap.mjs": [
                (
                    "if (right < len && this.compare(this.items[right], this.items[smallest]) < 0) {\n        smallest = right;\n      }",
                    "if (right < len && this.compare(this.items[right], this.items[i]) < 0) {\n        smallest = right;\n      }",
                ),
            ],
        },
        test_command="node --test tests/t03.test.mjs",
        problem_statement=(
            "MinHeap.pop() produces elements out of sorted order when both children are smaller than "
            "the parent and the left child is smaller than the right child."
        ),
        target_files=["src/heap.mjs"],
    ),
    EvalTask(
        task_id="js-queue-04",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_async_queue",
        bug_mutations={
            "src/timing.mjs": [
                (
                    "lastArgs = args;\n    lastThis = this;",
                    "if (lastArgs === null) {\n      lastArgs = args;\n      lastThis = this;\n    }",
                ),
            ],
        },
        test_command="node --test tests/t04.test.mjs",
        problem_statement=(
            "debounce() invokes the wrapped function with the first call's stale arguments instead "
            "of the latest arguments when the trailing timer fires."
        ),
        target_files=["src/timing.mjs"],
    ),
    EvalTask(
        task_id="js-queue-05",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_async_queue",
        bug_mutations={
            "src/timing.mjs": [
                (
                    "if (remaining <= 0) {\n      if (timer !== null) {\n        clearTimeout(timer);\n        timer = null;\n      }\n      trailingArgs = null;\n      trailingThis = null;\n      lastCallTime = now;\n      fn.apply(this, args);\n    } else {",
                    "if (remaining <= 0) {\n      lastCallTime = now;\n      fn.apply(this, args);\n    }\n    {",
                ),
            ],
        },
        test_command="node --test tests/t05.test.mjs",
        problem_statement=(
            "throttle() double-fires both a leading and trailing invocation even when called only once "
            "within the throttle window."
        ),
        target_files=["src/timing.mjs"],
    ),
    EvalTask(
        task_id="js-queue-06",
        category="javascript_multifile",
        difficulty="hard",
        codebase_dir="js_async_queue",
        bug_mutations={
            "src/pool.mjs": [
                (
                    "if (timeoutMs !== undefined && timeoutMs !== null) {\n        timer = setTimeout(() => {\n          if (settled) return;\n          settled = true;\n          cleanup();\n          const err = new Error(`Task timed out after ${timeoutMs}ms`);\n          err.name = 'TimeoutError';\n          reject(err);\n        }, timeoutMs);\n      }",
                    "if (false && timeoutMs !== undefined) {\n        timer = null;\n      }",
                ),
            ],
            "src/scheduler.mjs": [
                (
                    "}, options);",
                    "});",
                ),
            ],
        },
        test_command="node --test tests/t06.test.mjs",
        problem_statement=(
            "Per-task timeout enforcement is broken: slow tasks never reject with TimeoutError in the "
            "pool, and scheduler.execute() fails to forward execution options down to the pool."
        ),
        target_files=["src/pool.mjs", "src/scheduler.mjs"],
    ),
    EvalTask(
        task_id="js-queue-07",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_async_queue",
        bug_mutations={
            "src/pool.mjs": [
                (
                    "if (options.signal?.aborted) {\n      return Promise.reject(createAbortError());\n    }",
                    "if (false && options.signal?.aborted) {\n      return Promise.reject(createAbortError());\n    }",
                ),
                (
                    "if (signal?.aborted) {\n      return Promise.reject(createAbortError());\n    }",
                    "if (false && signal?.aborted) {\n      return Promise.reject(createAbortError());\n    }",
                ),
                (
                    "if (entry.signal?.aborted) {\n        entry.reject(createAbortError());\n        continue;\n      }",
                    "if (false && entry.signal?.aborted) {\n        entry.reject(createAbortError());\n        continue;\n      }",
                ),
            ],
        },
        test_command="node --test tests/t07.test.mjs",
        problem_statement=(
            "Tasks submitted with an already-aborted AbortSignal still execute their worker function "
            "instead of immediately rejecting with AbortError."
        ),
        target_files=["src/pool.mjs"],
    ),
    EvalTask(
        task_id="js-queue-08",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_async_queue",
        bug_mutations={
            "src/scheduler.mjs": [
                (
                    "if (attempt === retries || !shouldRetry(err)) {",
                    "if (attempt === retries || shouldRetry(err)) {",
                ),
            ],
        },
        test_command="node --test tests/t08.test.mjs",
        problem_statement=(
            "retryWithBackoff has inverted retry filtering: it retries non-retryable errors and "
            "aborts immediately on retryable errors."
        ),
        target_files=["src/scheduler.mjs"],
    ),
    EvalTask(
        task_id="js-queue-09",
        category="javascript_multifile",
        difficulty="easy",
        codebase_dir="js_async_queue",
        bug_mutations={
            "src/scheduler.mjs": [
                (
                    "if (buffer.length >= batchSize) {",
                    "if (buffer.length > batchSize) {",
                ),
            ],
        },
        test_command="node --test tests/t09.test.mjs",
        problem_statement=(
            "createBatchCoalescer waits for one extra item beyond batchSize before flushing, leaving "
            "full batches stuck in the buffer on exact boundary hits."
        ),
        target_files=["src/scheduler.mjs"],
    ),
    EvalTask(
        task_id="js-queue-10",
        category="javascript_multifile",
        difficulty="medium",
        codebase_dir="js_async_queue",
        bug_mutations={
            "src/pool.mjs": [
                (
                    "async function shutdown() {\n    closing = true;\n    await drain();\n  }",
                    "async function shutdown() {\n    closing = true;\n  }",
                ),
            ],
        },
        test_command="node --test tests/t10.test.mjs",
        problem_statement=(
            "pool.shutdown() resolves immediately before in-flight and queued tasks finish settling."
        ),
        target_files=["src/pool.mjs"],
    ),
]
