import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getSubscriptionStatus } from '../services/api';

export default function SubscriptionStatusPage() {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => { getSubscriptionStatus().then(setStatus).catch((err) => setError(err.response?.data?.detail || 'Could not load subscription status.')); }, []);
  if (error) return <main className="container py-5"><div className="alert alert-warning">{error}</div></main>;
  if (!status) return <main className="container py-5"><p className="text-muted">Loading subscription…</p></main>;
  const active = status.is_active;
  return (
    <main className="container py-5">
      <section className="subscription-status-card mx-auto">
        <span className={`badge rounded-pill ${active ? 'text-bg-success' : 'text-bg-light border text-secondary'} mb-3`}>{active ? 'PREMIUM ACTIVE' : status.status === 'expired' ? 'SUBSCRIPTION EXPIRED' : status.status === 'pending' ? 'PAYMENT PENDING' : 'FREE PLAN'}</span>
        <h1 className="h3 fw-bold">{active ? 'Your Premium access is active' : status.status === 'expired' ? 'Your Premium period has ended' : 'You are on the Free plan'}</h1>
        {active ? <><p className="text-muted">Access expires {new Date(status.expires_at).toLocaleString()} · {status.days_remaining} days remaining.</p><p className="small text-muted">Purchase date: {status.started_at ? new Date(status.started_at).toLocaleString() : '—'}</p></> : status.status === 'expired' ? <p className="text-muted">Expired {status.expires_at ? new Date(status.expires_at).toLocaleDateString() : 'recently'}. Your notes and learning history are retained.</p> : <p className="text-muted">Unlock the AI Tutor, My Notes, and Question Bank for 90 days with a one-time purchase.</p>}
        <div className="d-flex flex-wrap justify-content-center gap-2 mt-4">
          <Link className="btn btn-primary" to="/subscription">{active ? 'Purchase another 90 days' : 'Get Premium Access'}</Link>
          <Link className="btn btn-outline-secondary" to="/">Back to dashboard</Link>
        </div>
      </section>
    </main>
  );
}
