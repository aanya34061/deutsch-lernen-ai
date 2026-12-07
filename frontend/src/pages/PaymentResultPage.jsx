import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { cancelOwnPayment, capturePayPalOrder, getOwnPaymentStatus, getSubscriptionStatus } from '../services/api';
import { pollPaymentActivationStatus } from '../services/paymentStatus';

export default function PaymentResultPage({ state, onSubscriptionRefresh }) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const paymentId = params.get('payment_id') || sessionStorage.getItem('deutsch_pending_payment_id');
  const paypalOrderId = params.get('token');
  const [loading, setLoading] = useState(
    (Boolean(paymentId) && (state === 'success' || state === 'pending'))
    || (state === 'pending' && Boolean(paypalOrderId)),
  );
  const [payment, setPayment] = useState(null);
  const [subscription, setSubscription] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let live = true;
    async function resolve() {
      try {
        if (state === 'failed' && paymentId) await cancelOwnPayment(paymentId).catch(() => {});
        if (state === 'pending' && paypalOrderId) {
          const result = await capturePayPalOrder(paypalOrderId);
          if (result.status === 'active') {
            if (live) navigate(`/payment/success?payment_id=${encodeURIComponent(paymentId || '')}`, { replace: true });
            return;
          }
        }
        if (paymentId) {
          if (state === 'failed') {
            const snapshot = await getOwnPaymentStatus(paymentId);
            if (live) {
              setPayment(snapshot.payment);
              setSubscription(snapshot.subscription);
            }
          } else {
            const result = await pollPaymentActivationStatus({
              fetchStatus: ({ timeoutMs }) => getOwnPaymentStatus(paymentId, timeoutMs),
              onStatus: (snapshot) => {
                if (!live) return;
                setPayment(snapshot.payment);
                setSubscription(snapshot.subscription);
              },
            });
            if (result.confirmed) {
              sessionStorage.removeItem('deutsch_pending_payment_id');
              await onSubscriptionRefresh?.();
            } else if (live) {
              setError(result.hadNetworkError
                ? 'We could not reach the status service just now. Your payment is unchanged; check again shortly.'
                : 'Your payment is still being processed. Check its status again shortly; do not pay again while it is captured.');
            }
          }
        } else {
          const status = await getSubscriptionStatus();
          if (live) setSubscription(status);
          if (status.is_active && status.payment_verified) await onSubscriptionRefresh?.();
        }
      } catch (err) {
        if (live) setError(err.response?.data?.detail || 'Payment status is not confirmed yet.');
      } finally {
        if (live) setLoading(false);
      }
    }
    resolve();
    return () => { live = false; };
  }, [state, paymentId, paypalOrderId, navigate, onSubscriptionRefresh]);

  useEffect(() => {
    if (payment?.status === 'captured' && subscription?.is_active) {
      sessionStorage.removeItem('deutsch_pending_payment_id');
    }
  }, [payment, subscription]);

  const confirmed = payment
    ? payment.status === 'captured' && subscription?.is_active
    : subscription?.is_active && subscription?.payment_verified;
  const activationPending = payment?.status === 'captured' && !subscription?.is_active;
  const title = confirmed ? 'Premium is active' : activationPending ? 'Payment captured — activating Premium' : state === 'failed' ? 'Payment was not completed' : 'Payment status pending';
  const icon = confirmed ? 'bi-check-circle-fill text-success' : activationPending ? 'bi-hourglass-split text-warning' : state === 'failed' ? 'bi-x-circle-fill text-danger' : 'bi-hourglass-split text-warning';
  return (
    <main className="container py-5">
      <section className="payment-result-card text-center mx-auto">
        {loading && !payment ? <div className="spinner-border text-primary mb-3" role="status" /> : <i className={`bi ${icon} payment-result-icon`} />}
        <h1 className="h3 fw-bold">{loading && !activationPending ? 'Verifying payment…' : title}</h1>
        {loading && !activationPending ? <p className="text-muted">The payment provider is confirming your transaction with our server.</p> : confirmed ? <p className="text-muted">Your verified payment activated Premium through {new Date(subscription.expires_at).toLocaleDateString()}.</p> : activationPending ? <p className="text-muted">Payment received. Activating your Premium subscription... We are checking again automatically; please do not pay again.</p> : state === 'failed' ? <p className="text-muted">No Premium access was activated by this redirect. If a payment was captured, our backend or provider webhook will update the status after verification.</p> : <p className="text-muted">We have not received a verified capture yet. You can check again without making another payment.</p>}
        {error && <div className="alert alert-info text-start">{error}</div>}
        {payment && <div className="payment-reference small text-muted mb-3">Payment status: <strong className="text-capitalize">{payment.status}</strong></div>}
        <div className="d-flex justify-content-center flex-wrap gap-2 mt-4">
          {!confirmed && <button className="btn btn-primary" disabled={loading} onClick={() => window.location.reload()}>Check Status</button>}
          <Link className="btn btn-outline-primary" to="/subscription/status">Subscription status</Link>
          <Link className="btn btn-outline-secondary" to="/">Back to learning</Link>
          {!confirmed && payment && ['failed', 'cancelled'].includes(payment.status) && <Link className="btn btn-link" to="/subscription">Try checkout again</Link>}
        </div>
      </section>
    </main>
  );
}
