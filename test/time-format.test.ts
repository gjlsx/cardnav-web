/** Public timestamp inputs must not depend on the server's local timezone. */
import assert from 'node:assert/strict';
import test from 'node:test';
import { formatBeijingRefreshTime } from '../src/store.js';
import { formatBeijingTimeMs, parseUtcTimestampMs } from '../src/time-format.js';

test('milliseconds preserve epoch zero, truncate fractions and reject non-finite values', () => {
  assert.equal(parseUtcTimestampMs(0), 0);
  assert.equal(parseUtcTimestampMs(new Date(0)), 0);
  assert.equal(formatBeijingTimeMs(0), '1970-01-01 08:00:00');
  assert.equal(parseUtcTimestampMs('2024-02-29 00:00:00.123456'), Date.UTC(2024, 1, 29, 0, 0, 0, 123));
  assert.equal(parseUtcTimestampMs('1970-01-01T08:00:00.1+08:00'), 100);
  for (const value of [null, undefined, NaN, Infinity]) {
    assert.equal(parseUtcTimestampMs(value), null);
    assert.equal(formatBeijingTimeMs(value), '');
  }
});

test('UTC refresh times support fractions, explicit offsets and mysql2 Date strings', () => {
  const date = new Date('2026-12-29T19:19:51Z');
  for (const value of [' 2026-12-29 19:19:51 ', '2026-12-29T19:19:51.123456', '2026-12-29T19:19:51Z',
    '2026-12-30 03:19:51+08:00', '2026-12-29T14:19:51-05:00', date, String(date)]) {
    assert.equal(formatBeijingRefreshTime(value), '2026-12-30 03:19:51');
  }
});

test('invalid dates never roll over to a different public refresh date', () => {
  for (const value of [null, undefined, '', ' ', 'invalid', new Date(NaN), '2026-02-30 12:00:00',
    '2026-02-29T00:00:00Z', '2026-02-30T12:00:00+08:00', '2026-13-01 12:00:00', '2026-12-29 24:00:00',
    '2026-12-29T23:60:00Z', '2026-12-29T23:59:60Z', '2026-12-29T23:59:59+24:00']) {
    assert.equal(formatBeijingRefreshTime(value), '');
  }
});
