export const PAYMENT_STATUS_POLL_INTERVAL_MS = 2500;
export const PAYMENT_STATUS_TIMEOUT_MS = 30000;

const defaultSleep = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));

/** Poll one backend-confirmed payment/access snapshot; never starts another charge. */
export async function pollPaymentActivationStatus({
  fetchStatus,
  onStatus = () => {},
  intervalMs = PAYMENT_STATUS_POLL_INTERVAL_MS,
  timeoutMs = PAYMENT_STATUS_TIMEOUT_MS,
  now = () => Date.now(),
  sleep = defaultSleep,
}) {
  const deadline = now() + timeoutMs;
  let snapshot = null;
  let hadNetworkError = false;

  while (now() < deadline) {
    try {
      snapshot = await fetchStatus({ timeoutMs: Math.max(1, deadline - now()) });
      if (now() > deadline) break;
      hadNetworkError = false;
      onStatus(snapshot);
      if (snapshot?.confirmed === true) {
        return { confirmed: true, snapshot, timedOut: false, hadNetworkError: false };
      }
    } catch {
      hadNetworkError = true;
    }

    const remaining = deadline - now();
    if (remaining <= 0) break;
    await sleep(Math.min(intervalMs, remaining));
  }

  return { confirmed: false, snapshot, timedOut: true, hadNetworkError };
}
