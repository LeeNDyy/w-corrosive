import assert from 'node:assert/strict';
import test from 'node:test';
import { wallAt, wallRangeAt } from '../src/scenario.js';

test('analogue thickness range uses the slowest and fastest rates, with a zero floor', () => {
  const data = {current: 6, rate: 3, referenceRates: [3, 7, 1]};
  assert.deepEqual(wallRangeAt(data, 0), [6, 6]);
  assert.deepEqual(wallRangeAt(data, 365), [0, 5]);
  assert.equal(wallAt(data, 365), 3);
});
