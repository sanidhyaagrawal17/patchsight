import test from 'node:test';
import assert from 'node:assert/strict';
import { negotiateAccept } from '../src/negotiate.mjs';

test('negotiateAccept sorts media ranges by descending quality weight and specificity', () => {
  const header = 'text/html;q=0.7, application/json;q=0.9, */*;q=0.1';
  const picked = negotiateAccept(header, ['text/html', 'application/json']);
  assert.equal(picked, 'application/json');

  const tieHeader = '*/*;q=0.8, application/xml;q=0.8';
  assert.equal(negotiateAccept(tieHeader, ['text/plain', 'application/xml']), 'application/xml');

  const rejectedHeader = 'application/json;q=0, text/plain;q=0.5';
  assert.equal(negotiateAccept(rejectedHeader, ['application/json', 'text/plain']), 'text/plain');
});
