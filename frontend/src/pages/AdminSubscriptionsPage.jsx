import React, { useCallback, useEffect, useState } from 'react';
import {
  extendAdminSubscription, getAdminPayments, getAdminSubscriber, getAdminSubscribers,
  getAdminSubscriptionOverview, getAdminSubscriptionReports, grantAdminSubscription,
  revokeAdminSubscription,
} from '../services/api';

const formatMoney = (amount, currency) => new Intl.NumberFormat(undefined, { style: 'currency', currency: currency || 'USD' }).format(amount || 0);
const formatDate = (value) => value ? new Date(value).toLocaleString() : '—';

function SummaryTile({ label, value, icon, color = 'blue' }) {
  return <div className="col-6 col-xl-3"><div className="subscription-admin-tile"><span className={`subscription-admin-tile-icon ${color}`}><i className={`bi ${icon}`} /></span><div><span>{label}</span><strong>{value}</strong></div></div></div>;
}

export default function AdminSubscriptionsPage() {
  const [tab, setTab] = useState('overview');
  const [overview, setOverview] = useState(null);
  const [reports, setReports] = useState(null);
  const [subscribers, setSubscribers] = useState([]);
  const [payments, setPayments] = useState([]);
  const [subscriberSearch, setSubscriberSearch] = useState('');
  const [subscriberStatus, setSubscriberStatus] = useState('all');
  const [provider, setProvider] = useState('all');
  const [paymentStatus, setPaymentStatus] = useState('all');
  const [selected, setSelected] = useState(null);
  const [action, setAction] = useState('grant');
  const [reason, setReason] = useState('');
  const [days, setDays] = useState(90);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  const loadOverview = useCallback(async () => {
    const [stats, report] = await Promise.all([getAdminSubscriptionOverview(), getAdminSubscriptionReports(90)]);
    setOverview(stats);
    setReports(report);
  }, []);
  const loadSubscribers = useCallback(async () => {
    const result = await getAdminSubscribers({ search: subscriberSearch || undefined, status: subscriberStatus, limit: 200 });
    setSubscribers(result.items || []);
  }, [subscriberSearch, subscriberStatus]);
  const loadPayments = useCallback(async () => {
    const result = await getAdminPayments({ provider, status: paymentStatus, limit: 300 });
    setPayments(result.items || []);
  }, [provider, paymentStatus]);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');
    try { await Promise.all([loadOverview(), loadSubscribers(), loadPayments()]); }
    catch (err) { setError(err.response?.data?.detail || 'Could not load subscription management data.'); }
    finally { setLoading(false); }
  }, [loadOverview, loadSubscribers, loadPayments]);

  useEffect(() => { refresh(); }, [refresh]);

  const inspectSubscriber = async (userId) => {
    setError('');
    try { setSelected(await getAdminSubscriber(userId)); setAction('grant'); setReason(''); }
    catch (err) { setError(err.response?.data?.detail || 'Could not load subscriber details.'); }
  };

  const performAction = async (event) => {
    event.preventDefault();
    if (!selected || reason.trim().length < 4) return;
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const body = { reason: reason.trim(), days: Number(days) };
      if (action === 'grant') await grantAdminSubscription(selected.account.id, body);
      else if (action === 'extend') await extendAdminSubscription(selected.account.id, body);
      else await revokeAdminSubscription(selected.account.id, body);
      setMessage(`Admin action recorded: ${action.replace('_', ' ')}.`);
      await Promise.all([inspectSubscriber(selected.account.id), refresh()]);
    } catch (err) { setError(err.response?.data?.detail || 'Could not update subscription access.'); }
    finally { setBusy(false); }
  };

  const subscriberTabs = [
    ['overview', 'Overview', 'bi-grid'], ['subscribers', 'Subscribers', 'bi-people'],
    ['payments', 'Payments', 'bi-receipt'], ['reports', 'Reports', 'bi-bar-chart-line'],
  ];

  return (
    <div className="subscription-admin-page container-fluid px-0">
      <header className="d-flex flex-wrap justify-content-between align-items-center gap-3 mb-4">
        <div><div className="admin-eyebrow">ADMINISTRATION</div><h1 className="h2 fw-bold mb-1">Subscription Management</h1><p className="text-muted mb-0">One-time Premium orders, subscriber access, and payment reporting.</p></div>
        <button className="btn btn-outline-secondary" onClick={refresh} disabled={loading}><i className={`bi bi-arrow-clockwise me-2 ${loading ? 'spin' : ''}`} />Refresh</button>
      </header>
      {error && <div className="alert alert-danger" role="alert">{error}</div>}
      {message && <div className="alert alert-success" role="status">{message}<button className="btn-close float-end" aria-label="Dismiss" onClick={() => setMessage('')} /></div>}
      <div className="subscription-admin-tabs nav nav-pills mb-4" role="tablist">
        {subscriberTabs.map(([id, label, icon]) => <button key={id} className={`nav-link ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}><i className={`bi ${icon} me-2`} />{label}</button>)}
      </div>
      {loading && !overview ? <div className="admin-loading">Loading payment and subscriber data…</div> : <>
        {tab === 'overview' && overview && <>
          <div className="row g-3 mb-4">
            <SummaryTile label="Registered users" value={overview.registered_users} icon="bi-people-fill" />
            <SummaryTile label="Paid Premium users" value={overview.premium_subscribers} icon="bi-patch-check-fill" color="green" />
            <SummaryTile label="Active subscribers" value={overview.active_subscribers} icon="bi-person-check-fill" color="green" />
            <SummaryTile label="Expired access" value={overview.expired_subscribers} icon="bi-hourglass-bottom" color="amber" />
            <SummaryTile label="Pending payments" value={overview.pending_payments} icon="bi-hourglass-split" color="amber" />
            <SummaryTile label="Failed payments" value={overview.failed_payments} icon="bi-x-circle" color="red" />
            <SummaryTile label="Refunded payments" value={overview.refunded_payments} icon="bi-arrow-counterclockwise" color="purple" />
            <SummaryTile label="Plan duration" value="90 days" icon="bi-calendar-check" />
          </div>
          <div className="row g-3">
            {Object.entries(overview.revenue_by_currency).map(([currency, data]) => <div className="col-md-6 col-xl-4" key={currency}><section className="subscription-admin-panel h-100"><h2 className="h5 fw-bold">Revenue · {currency}</h2><div className="subscription-admin-revenue">{formatMoney(data.amount, currency)}</div><p className="text-muted small mb-0">{data.purchases} verified captured payments, less full refunds.</p></section></div>)}
          </div>
          <section className="subscription-admin-panel mt-3"><h2 className="h6 fw-bold">Payment gateway distribution</h2><div className="d-flex flex-wrap gap-3">{[['Razorpay', overview.gateway_distribution.razorpay || 0], ['PayPal', overview.gateway_distribution.paypal || 0]].map(([label, count]) => <div className="admin-gateway-stat" key={label}><span>{label}</span><strong>{count}</strong><small>captured payments</small></div>)}</div></section>
        </>}

        {tab === 'subscribers' && <section className="subscription-admin-panel">
          <div className="d-flex flex-wrap justify-content-between align-items-end gap-3 mb-3"><div><h2 className="h5 fw-bold mb-1">Subscriber accounts</h2><p className="text-muted small mb-0">Manual access actions are audit logged and do not create payment or revenue records.</p></div>
            <div className="d-flex flex-wrap gap-2"><input className="form-control" placeholder="Search name or email" value={subscriberSearch} onChange={(event) => setSubscriberSearch(event.target.value)} onKeyDown={(event) => event.key === 'Enter' && loadSubscribers()} /><select className="form-select" value={subscriberStatus} onChange={(event) => setSubscriberStatus(event.target.value)}><option value="all">All states</option>{['active', 'expired', 'revoked', 'pending', 'free'].map((value) => <option key={value} value={value}>{value}</option>)}</select><button className="btn btn-primary" onClick={loadSubscribers}>Search</button></div>
          </div>
          <div className="table-responsive"><table className="table align-middle mb-0"><thead><tr><th>User</th><th>Country</th><th>Status</th><th>Provider</th><th>Paid</th><th>Purchased</th><th>Expires</th><th /></tr></thead><tbody>
            {subscribers.length ? subscribers.map((item) => <tr key={item.user_id}><td><strong>{item.name}</strong><small className="d-block text-muted">{item.email || `@${item.username}`}</small></td><td>{item.country_code || '—'}</td><td><span className={`badge ${item.status === 'active' ? 'text-bg-success' : item.status === 'expired' ? 'text-bg-secondary' : item.status === 'pending' ? 'text-bg-warning' : 'text-bg-light border text-secondary'}`}>{item.status}</span></td><td className="text-capitalize">{item.provider || '—'}</td><td>{item.amount_major != null ? formatMoney(item.amount_major, item.currency) : '—'}</td><td>{formatDate(item.purchase_date)}</td><td>{formatDate(item.expires_at)}</td><td><button className="btn btn-sm btn-outline-primary" onClick={() => inspectSubscriber(item.user_id)}>Details</button></td></tr>) : <tr><td colSpan="8" className="text-center text-muted py-4">No accounts match these filters.</td></tr>}
          </tbody></table></div>
        </section>}

        {tab === 'payments' && <section className="subscription-admin-panel">
          <div className="d-flex flex-wrap justify-content-between align-items-end gap-3 mb-3"><div><h2 className="h5 fw-bold mb-1">Payment history</h2><p className="text-muted small mb-0">Provider references and states. Refunds are shown only after a verified provider event.</p></div><div className="d-flex gap-2"><select className="form-select" value={provider} onChange={(event) => setProvider(event.target.value)}><option value="all">All providers</option><option value="razorpay">Razorpay</option><option value="paypal">PayPal</option></select><select className="form-select" value={paymentStatus} onChange={(event) => setPaymentStatus(event.target.value)}><option value="all">All statuses</option>{['pending', 'captured', 'failed', 'refunded'].map((value) => <option key={value}>{value}</option>)}</select></div></div>
          <div className="table-responsive"><table className="table align-middle mb-0"><thead><tr><th>Created</th><th>Provider</th><th>Status</th><th>Amount</th><th>Order reference</th><th>Payment reference</th><th>Refund</th></tr></thead><tbody>
            {payments.length ? payments.map((payment) => <tr key={payment.id}><td>{formatDate(payment.created_at)}</td><td className="text-capitalize">{payment.provider}</td><td><span className="badge text-bg-light border text-capitalize">{payment.status}</span></td><td>{formatMoney(payment.amount_major, payment.currency)}</td><td className="font-monospace small">{payment.provider_order_id || '—'}</td><td className="font-monospace small">{payment.provider_payment_id || '—'}</td><td>{payment.refund_status || '—'}</td></tr>) : <tr><td colSpan="7" className="text-center text-muted py-4">No transactions recorded yet.</td></tr>}
          </tbody></table></div>
        </section>}

        {tab === 'reports' && reports && <section className="subscription-admin-panel">
          <h2 className="h5 fw-bold">Purchases and expiration reports</h2><p className="text-muted small">Last {reports.period_days} days · provider event timestamps in UTC.</p>
          <div className="row g-4"><div className="col-12 col-xl-7"><h3 className="h6 fw-bold">Daily verified payment activity</h3><div className="table-responsive"><table className="table table-sm align-middle"><thead><tr><th>Date</th><th>Provider</th><th>Currency</th><th>Status</th><th>Purchases</th><th>Amount</th></tr></thead><tbody>{reports.daily_purchases.length ? reports.daily_purchases.map((row, index) => <tr key={`${row.day}-${row.provider}-${row.currency}-${row.status}-${index}`}><td>{row.day}</td><td className="text-capitalize">{row.provider}</td><td>{row.currency}</td><td className="text-capitalize">{row.status}</td><td>{row.count}</td><td>{formatMoney(row.amount, row.currency)}</td></tr>) : <tr><td colSpan="6" className="text-muted text-center py-3">No verified payments in this period.</td></tr>}</tbody></table></div>
              <h3 className="h6 fw-bold mt-4">Monthly purchase rollup</h3><div className="table-responsive"><table className="table table-sm"><thead><tr><th>Month</th><th>Provider</th><th>Currency</th><th>Payments</th><th>Amount</th></tr></thead><tbody>{reports.monthly_purchases.length ? reports.monthly_purchases.map((row, index) => <tr key={`${row.month}-${row.provider}-${row.currency}-${index}`}><td>{row.month}</td><td className="text-capitalize">{row.provider}</td><td>{row.currency}</td><td>{row.count}</td><td>{formatMoney(row.amount, row.currency)}</td></tr>) : <tr><td colSpan="5" className="text-muted text-center py-3">No monthly data.</td></tr>}</tbody></table></div></div>
            <div className="col-12 col-xl-5"><h3 className="h6 fw-bold">Active subscriber trend</h3><TrendBars rows={reports.active_subscription_trend || []} label="active subscribers" />
              <h3 className="h6 fw-bold mt-4">Upcoming expirations</h3><div className="table-responsive"><table className="table table-sm"><thead><tr><th>Date</th><th>Currency</th><th>Subscriptions</th></tr></thead><tbody>{reports.expirations.length ? reports.expirations.map((row, index) => <tr key={`${row.day}-${row.currency}-${index}`}><td>{row.day}</td><td>{row.currency || 'Admin grant'}</td><td>{row.count}</td></tr>) : <tr><td colSpan="3" className="text-muted text-center py-3">No expirations in this period.</td></tr>}</tbody></table></div></div></div>
          <p className="small text-muted mt-3 mb-0">Revenue stays separated by transaction currency. Converted checkout prices store the exchange-rate value and date used for each purchase.</p>
        </section>}
      </>}

      {selected && <div className="admin-subscription-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && setSelected(null)}>
        <section className="admin-subscription-drawer" role="dialog" aria-modal="true" aria-labelledby="subscriber-detail-title">
          <header className="d-flex justify-content-between align-items-start gap-2 border-bottom pb-3 mb-3"><div><h2 className="h5 fw-bold mb-1" id="subscriber-detail-title">{selected.account.name}</h2><div className="text-muted small">{selected.account.email || `@${selected.account.username}`}</div></div><button className="btn-close" onClick={() => setSelected(null)} aria-label="Close subscriber details" /></header>
          <div className="admin-subscriber-status mb-3"><strong className="text-capitalize">{selected.status.status}</strong><span>Expires: {formatDate(selected.status.expires_at)}</span></div>
          <h3 className="h6 fw-bold">Access history</h3><div className="admin-drawer-scroll mb-3">{selected.subscriptions.length ? selected.subscriptions.map((sub) => <div className="admin-drawer-row" key={sub.id}><strong className="text-capitalize">{sub.status}{sub.manual_grant ? ' · manual' : ''}</strong><span>{formatDate(sub.started_at)} → {formatDate(sub.expires_at)}</span></div>) : <p className="text-muted small">No subscription history.</p>}</div>
          <h3 className="h6 fw-bold">Payment history</h3><div className="admin-drawer-scroll mb-3">{selected.payments.length ? selected.payments.map((payment) => <div className="admin-drawer-row" key={payment.id}><strong>{payment.provider} · {payment.status} · {formatMoney(payment.amount_major, payment.currency)}</strong><span>{payment.provider_payment_id || payment.provider_order_id || 'No provider reference'} · {formatDate(payment.created_at)}</span></div>) : <p className="text-muted small">No payment records. Manual grants do not appear as payments.</p>}</div>
          <h3 className="h6 fw-bold">Admin access action</h3>
          <form onSubmit={performAction}>
            <label className="form-label small" htmlFor="admin-access-action">Action</label><select id="admin-access-action" className="form-select mb-2" value={action} onChange={(event) => setAction(event.target.value)}><option value="grant">Grant Premium</option><option value="extend">Extend existing access</option><option value="revoke">Revoke Premium</option></select>
            {action !== 'revoke' && <><label className="form-label small" htmlFor="admin-access-days">Days</label><input id="admin-access-days" className="form-control mb-2" type="number" min="1" max="3650" value={days} onChange={(event) => setDays(event.target.value)} /></>}
            <label className="form-label small" htmlFor="admin-access-reason">Reason (required for audit)</label><textarea id="admin-access-reason" className="form-control mb-3" rows="2" minLength="4" maxLength="500" value={reason} onChange={(event) => setReason(event.target.value)} required />
            <button className={`btn ${action === 'revoke' ? 'btn-outline-danger' : 'btn-primary'} w-100`} disabled={busy || reason.trim().length < 4}>{busy ? 'Saving…' : `${action[0].toUpperCase()}${action.slice(1)} access`}</button>
          </form>
          <div className="small text-muted mt-3">Manual actions are attributed to the current admin and excluded from paid revenue.</div>
        </section>
      </div>}
    </div>
  );
}

function TrendBars({ rows, label }) {
  if (!rows.length) return <div className="small text-muted">No trend data recorded yet.</div>;
  const max = Math.max(1, ...rows.map((row) => row.active_subscriptions || 0));
  return <div className="subscription-trend-chart" aria-label={label}>
    {rows.map((row) => <div className="subscription-trend-column" key={row.day} title={`${row.day}: ${row.active_subscriptions} ${label}`}>
      <span className="subscription-trend-value">{row.active_subscriptions}</span>
      <div className="subscription-trend-bar" style={{ height: `${Math.max(3, (row.active_subscriptions / max) * 100)}%` }} />
      <small>{row.day.slice(5)}</small>
    </div>)}
  </div>;
}
