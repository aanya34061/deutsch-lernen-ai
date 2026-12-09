import assert from 'node:assert/strict';
import test from 'node:test';
import { pollPaymentActivationStatus } from '../src/services/paymentStatus.js';

function clock() {
  let time = 0;
  return {
    now: () => time,
    sleep: async (ms) => { time += ms; },
  };
}

test('polls delayed activation and stops immediately after backend confirmation', async () => {
  const timer = clock();
  let calls = 0;
  const result = await pollPaymentActivationStatus({
    fetchStatus: async () => {
      calls += 1;
      return { payment: { status: 'captured' }, subscription: { is_active: calls >= 3 }, confirmed: calls >= 3 };
    },
    now: timer.now,
    sleep: timer.sleep,
  });
  assert.equal(result.confirmed, true);
  assert.equal(calls, 3);
  assert.equal(timer.now(), 5000);
});

test('does not accept inconsistent captured/inactive response as confirmation', async () => {
  const timer = clock();
  let calls = 0;
  const result = await pollPaymentActivationStatus({
    fetchStatus: async () => {
      calls += 1;
      return calls === 1
        ? { payment: { status: 'captured' }, subscription: { is_active: false }, confirmed: false }
        : { payment: { status: 'captured' }, subscription: { is_active: true }, confirmed: true };
    },
    now: timer.now,
    sleep: timer.sleep,
  });
  assert.equal(result.confirmed, true);
  assert.equal(calls, 2);
});

test('recovers from a transient network failure without offering another charge', async () => {
  const timer = clock();
  let calls = 0;
  const result = await pollPaymentActivationStatus({
    fetchStatus: async () => {
      if (++calls === 1) throw new Error('temporary network failure');
      return { payment: { status: 'captured' }, subscription: { is_active: true }, confirmed: true };
    },
    now: timer.now,
    sleep: timer.sleep,
  });
  assert.equal(result.confirmed, true);
  assert.equal(calls, 2);
});

test('stops polling after 30 seconds while a captured payment activates', async () => {
  const timer = clock();
  let calls = 0;
  const result = await pollPaymentActivationStatus({
    fetchStatus: async () => {
      calls += 1;
      return { payment: { status: 'captured' }, subscription: { is_active: false }, confirmed: false };
    },
    now: timer.now,
    sleep: timer.sleep,
  });
  assert.equal(result.confirmed, false);
  assert.equal(result.timedOut, true);
  assert.equal(result.snapshot.payment.status, 'captured');
  assert.equal(timer.now(), 30000);
  assert.equal(calls, 12);
});
