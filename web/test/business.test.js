import assert from 'node:assert/strict';
import test from 'node:test';
import { businessDefaults, calculateBusinessEffect, estimateOilRate, readBusinessInputs } from '../src/business.js';

const scenario = overrides => calculateBusinessEffect({ ...businessDefaults, ...overrides });
const roundedCosts = ({ costs }) => Object.fromEntries(
  Object.entries(costs).map(([name, value]) => [name, Math.round(value)]),
);

test('diagnosis has the lowest expected cost in the sample', () => {
  const result = scenario();
  assert.deepEqual(roundedCosts(result), { wait: 675000, diagnose: 617750, replace: 1435000 });
  assert.equal(result.best, 'diagnose');
  assert.equal(Math.round(result.saving), 57250);
  assert.equal(result.dailyMargin, 300000);
  assert.equal(result.failureLoss, 3000000);
  assert.equal(Math.round(result.threshold * 1000), 542);
  assert.equal(result.positive.action, 'replace');
  assert.equal(Math.round(result.positive.risk * 1000), 699);
  assert.equal(result.negative.action, 'wait');
  assert.equal(Math.round(result.negative.risk * 1000), 61);
});

test('direct replacement is cheaper when both diagnostic outcomes would lead to replacement', () => {
  const result = scenario({ failureRisk: 90 });
  assert.deepEqual(roundedCosts(result), { wait: 2700000, diagnose: 1880000, replace: 1840000 });
  assert.equal(result.best, 'replace');
  assert.equal(result.positive.action, 'replace');
  assert.equal(result.negative.action, 'replace');
});

test('zero risk favors waiting and an impossible diagnostic outcome has no posterior', () => {
  const result = scenario({ failureRisk: 0, specificity: 100 });
  assert.deepEqual(roundedCosts(result), { wait: 0, diagnose: 40000, replace: 1300000 });
  assert.equal(result.best, 'wait');
  assert.deepEqual(result.positive, { cost: 0, risk: null, action: null });
  assert.equal(result.negative.risk, 0);
});

test('diagnostic downtime costs margin and a zero-effect replacement cannot pay for itself', () => {
  const result = scenario({ diagnosticDays: 0.5 });
  assert.equal(Math.round(result.costs.diagnose), 767750);
  assert.equal(result.best, 'wait');
  assert.equal(scenario({ effectiveness: 0 }).threshold, null);
});

test('inputs accept decimal commas and digit grouping and reject invalid values', () => {
  const parsed = readBusinessInputs({ ...businessDefaults, failureRisk: '22,5', emergencyPrice: '1 200 000' });
  assert.deepEqual(parsed, businessDefaults);
  for (const failureRisk of ['', '101', '-1', 'Infinity', 'abc']) {
    assert.equal(readBusinessInputs({ ...businessDefaults, failureRisk }), null);
  }
});

test('oil mass rate uses the production values of the specific record and oil density', () => {
  const first = estimateOilRate({ liquidRate: 39.877, waterCut: 88 }, '0,85');
  const second = estimateOilRate({ liquidRate: 9, waterCut: 53 }, '0,85');
  assert.ok(Math.abs(first - 4.067454) < 1e-9);
  assert.ok(Math.abs(second - 3.5955) < 1e-9);
  assert.equal(estimateOilRate({ liquidRate: 20, waterCut: 100 }, '0,85'), 0);
  assert.equal(estimateOilRate({ liquidRate: 20, waterCut: 0 }, '0,9'), 18);
  assert.equal(estimateOilRate({ liquidRate: null, waterCut: 0 }, '0,85'), null);
  assert.equal(estimateOilRate({ liquidRate: 20, waterCut: 101 }, '0,85'), null);
  assert.equal(estimateOilRate({ liquidRate: 20, waterCut: 0 }, '0'), null);
});
