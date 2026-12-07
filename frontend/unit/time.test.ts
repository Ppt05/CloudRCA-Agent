import { test } from 'node:test';
import assert from 'node:assert/strict';
import { liveWindows, toUtcMicros } from '../app/time.ts';

test('Asia/Ho_Chi_Minh wall clock converts to UTC microseconds', () => {
  assert.equal(toUtcMicros('2026-12-08T14:05'), 1796713500000000);
  assert.equal(toUtcMicros('2026-12-08T00:30'), 1796664600000000);
});

test('baseline is [start-20min, start-10min) and long windows are refused', () => {
  const { window, baseline } = liveWindows('2026-12-08T14:05', '2026-12-08T14:15');
  assert.deepEqual(window, [1796713500000000, 1796714100000000]);
  assert.deepEqual(baseline, [1796712300000000, 1796712900000000]);
  assert.throws(() => liveWindows('2026-12-08T14:05', '2026-12-08T17:05'));
  assert.throws(() => liveWindows('2026-12-08T14:05', '2026-12-08T14:05'));
});
