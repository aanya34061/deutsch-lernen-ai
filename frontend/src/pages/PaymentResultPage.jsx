import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { cancelOwnPayment, capturePayPalOrder, getOwnPayment, getSubscriptionStatus } from '../services/api';

export default function PaymentResultPage({ state }) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const paymentId = params.get('payment_id') || sessionStorage.getItem('deutsch_pending_payment_id');
  const paypalOrderId = params.get('token');
  const [loading, setLoading] = useState(state === 'pending' && Boolean(paypalOrderId));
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
          const result = await getOwnPayment(paymentId);
          if (live) setPayment(result);
        }
        const status = await getSubscriptionStatus();
        if (live) setSubscription(status);
      } catch (err) {
        if (live) setError(err.response?.data?.detail || 'Payment status is not confirmed yet.');
      } finally {
        if (live) setLoading(false);
      }
    }
    resolve();
    return () => { live = false; };
  }, [state, paymentId, paypalOrderId, navigate]);

  useEffect(() => {
    if (payment?.status === 'captured' && subscription?.is_active) {
      sessionStorage.removeItem('deutsch_pending_payment_id');
    }
  }, [payment, subscription]);

  const confirmed = payment?.status === 'captured' && subscription?.is_active;
  const title = state === 'success' && confirmed ? 'Premium is active' : state === 'failed' ? 'Payment was not completed' : 'Payment status pending';
  const icon = state === 'success' && confirmed ? 'bi-check-circle-fill text-success' : state === 'failed' ? 'bi-x-circle-fill text-danger' : 'bi-hourglass-split text-warning';
  return (
    <main className="container py-5">
      <section className="payment-result-card text-center mx-auto">
        {loading ? <div className="spinner-border text-primary mb-3" role="status" /> : <i className={`bi ${icon} payment-result-icon`} />}
        <h1 className="h3 fw-bold">{loading ? 'Verifying payment…' : title}</h1>
        {loading ? <p className="text-muted">The payment provider is confirming your transaction with our server.</p> : state === 'failed' ? <p className="text-muted">No Premium access was activated by this redirect. If a payment was captured, our backend or provider webhook will update the status after verification.</p> : confirmed ? <p className="text-muted">Your verified payment activated Premium through {new Date(subscription.expires_at).toLocaleDateString()}.</p> : <p className="text-muted">We have not received a verified capture yet. You can check again without making another payment.</p>}
        {error && <div className="alert alert-info text-start">{error}</div>}
        {payment && <div className="payment-reference small text-muted mb-3">Payment status: <strong className="text-capitalize">{payment.status}</strong></div>}
        <div className="d-flex justify-content-center flex-wrap gap-2 mt-4">
          {!confirmed && state !== 'failed' && <button className="btn btn-primary" onClick={() => window.location.reload()}>Check payment status</button>}
          <Link className="btn btn-outline-primary" to="/subscription/status">Subscription status</Link>
          <Link className="btn btn-outline-secondary" to="/">Back to learning</Link>
          {!confirmed && <Link className="btn btn-link" to="/subscription">Try checkout again</Link>}
        </div>
      </section>
    </main>
  );
}
