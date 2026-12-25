import test from "node:test";
import assert from "node:assert/strict";
import { SlidingWindowRateLimiter } from "../limiter.js";

test("rejects burst requests beyond quota within active window", () => {
  const limiter = new SlidingWindowRateLimiter({ maxRequests: 3, windowMs: 1000 });

  assert.equal(limiter.allow("client-a", 1000), true);
  assert.equal(limiter.allow("client-a", 1100), true);
  assert.equal(limiter.allow("client-a", 1200), true);
  assert.equal(limiter.allow("client-a", 1300), false);
});

test("prunes expired timestamps before counting quota", () => {
  const limiter = new SlidingWindowRateLimiter({ maxRequests: 2, windowMs: 500 });

  assert.equal(limiter.allow("client-b", 1000), true);
  assert.equal(limiter.allow("client-b", 1100), true);
  assert.equal(limiter.allow("client-b", 1200), false);

  // At t=1600 both earlier timestamps (1000, 1100) are outside the 500ms window.
  assert.equal(limiter.allow("client-b", 1600), true);
  assert.equal(limiter.allow("client-b", 1700), true);
  assert.equal(limiter.allow("client-b", 1800), false);
});

test("isolates quotas across keys", () => {
  const limiter = new SlidingWindowRateLimiter({ maxRequests: 1, windowMs: 1000 });

  assert.equal(limiter.allow("alpha", 1000), true);
  assert.equal(limiter.allow("alpha", 1050), false);
  assert.equal(limiter.allow("beta", 1050), true);
});
