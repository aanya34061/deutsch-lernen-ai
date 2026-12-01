import React, { useCallback, useEffect, useState } from 'react';
import { getAdminOverview } from '../services/api';

const number = (value) => new Intl.NumberFormat().format(value ?? 0);

function MetricCard({ label, value, detail, icon, tone = 'blue' }) {
  return (
    <div className="col-12 col-sm-6 col-xl-3">
      <section className="admin-metric-card h-100">
        <div className={`admin-metric-icon ${tone}`}><i className={`bi ${icon}`} /></div>
        <div className="admin-metric-label">{label}</div>
        <div className="admin-metric-value">{value}</div>
        <div className="admin-metric-detail">{detail}</div>
      </section>
    </div>
  );
}

function formatDate(value) {
  if (!value) return '—';
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(value));
}

export default function AdminPage() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      setData(await getAdminOverview(days));
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load admin metrics.');
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => { refresh(); }, [refresh]);

  const metrics = data?.metrics;
  const aiReady = data?.ai?.status?.is_ready;

  return (
    <div className="admin-page container-fluid px-0">
      <div className="admin-page-heading d-flex flex-wrap align-items-center justify-content-between gap-3 mb-4">
        <div>
          <div className="admin-eyebrow"><i className="bi bi-shield-check me-2" />SITE MANAGEMENT</div>
          <h1 className="h2 fw-bold mb-1">Admin overview</h1>
          <p className="text-muted mb-0">Usage, audience, AI activity, and site health in one place.</p>
        </div>
        <div className="d-flex gap-2 align-items-center">
          <select className="form-select" aria-label="Analytics period" value={days} onChange={(event) => setDays(Number(event.target.value))}>
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
          </select>
          <button className="btn btn-dark d-flex align-items-center gap-2" onClick={refresh} disabled={loading}>
            <i className={`bi bi-arrow-clockwise ${loading ? 'spin' : ''}`} /> Refresh
          </button>
        </div>
      </div>

      {error && <div className="alert alert-danger" role="alert">{error}</div>}
      {loading && !data ? (
        <div className="admin-loading"><span className="spinner-border spinner-border-sm me-2" />Loading site metrics…</div>
      ) : data && (
        <>
          <div className="row g-3 mb-4">
            <MetricCard label="Total accounts" value={number(metrics.total_accounts)} detail={`${number(metrics.new_accounts)} new in this period`} icon="bi-people-fill" tone="blue" />
            <MetricCard label="Active learners" value={number(metrics.active_accounts_30d)} detail="Accounts active in the last 30 days" icon="bi-person-check-fill" tone="green" />
            <MetricCard label="Signed-in visitors" value={number(metrics.unique_visitors)} detail={`${number(metrics.page_views)} tracked page views`} icon="bi-eye-fill" tone="purple" />
            <MetricCard label="AI requests" value={number(metrics.ai_requests)} detail="Tutor chats tracked since this release" icon="bi-stars" tone="amber" />
          </div>

          <div className="row g-3 mb-4">
            <div className="col-12 col-xl-7">
              <section className="admin-panel h-100">
                <div className="d-flex justify-content-between align-items-start gap-3 mb-3">
                  <div><h2 className="h5 fw-bold mb-1">AI usage</h2><p className="text-muted small mb-0">Successful tutor chat requests in the selected period.</p></div>
                  <span className={`admin-status-pill ${aiReady ? 'ready' : 'offline'}`}><span />{aiReady ? 'AI ready' : 'AI unavailable'}</span>
                </div>
                <div className="admin-ai-summary">
                  <div><span className="admin-summary-label">Provider</span><strong>{data.ai.provider || 'Not configured'}</strong></div>
                  <div><span className="admin-summary-label">Model</span><strong>{data.ai.model || 'Not configured'}</strong></div>
                  <div><span className="admin-summary-label">Requests</span><strong>{number(metrics.ai_requests)}</strong></div>
                </div>
                <div className="admin-table-wrap mt-3">
                  <table className="table align-middle mb-0">
                    <thead><tr><th>Operation</th><th>Model</th><th className="text-end">Time</th></tr></thead>
                    <tbody>
                      {data.ai.requests.length ? data.ai.requests.map((request, index) => (
                        <tr key={`${request.created_at}-${index}`}><td><span className="admin-activity-dot" />{request.operation.replaceAll('_', ' ')}</td><td>{request.model || '—'}</td><td className="text-end text-muted">{request.created_at ? new Date(request.created_at).toLocaleString() : '—'}</td></tr>
                      )) : <tr><td colSpan="3" className="text-muted py-4 text-center">No tracked AI requests in this period.</td></tr>}
                    </tbody>
                  </table>
                </div>
                <p className="admin-footnote mb-0">Token counts and provider charges are not returned by the current AI integration, so cost is not estimated.</p>
              </section>
            </div>

            <div className="col-12 col-xl-5">
              <section className="admin-panel h-100">
                <h2 className="h5 fw-bold mb-1">Revenue & subscriptions</h2>
                <p className="text-muted small mb-3">Financial reporting becomes available after connecting billing.</p>
                <div className="admin-finance-card">
                  <div className="admin-finance-row"><span>Revenue</span><strong>Not connected</strong></div>
                  <div className="admin-finance-row"><span>Paid subscribers</span><strong>Not connected</strong></div>
                  <div className="admin-finance-row"><span>Refunds & fees</span><strong>Not connected</strong></div>
                </div>
                <div className="admin-info-note mt-3"><i className="bi bi-info-circle-fill" /><span>This site has no billing integration yet. Account totals represent registered users, not paid subscribers.</span></div>
              </section>
            </div>
          </div>

          <section className="admin-panel">
            <div className="d-flex justify-content-between align-items-center mb-3">
              <div><h2 className="h5 fw-bold mb-1">Recent accounts</h2><p className="text-muted small mb-0">Latest registered users.</p></div>
              <span className="badge rounded-pill text-bg-light border">{number(metrics.total_accounts)} total</span>
            </div>
            <div className="admin-table-wrap">
              <table className="table align-middle mb-0">
                <thead><tr><th>Account</th><th>Sign-in method</th><th>Role</th><th className="text-end">Joined</th></tr></thead>
                <tbody>
                  {data.accounts.length ? data.accounts.map((account) => (
                    <tr key={account.username}>
                      <td><div className="d-flex align-items-center gap-2"><span className="admin-avatar">{(account.name || account.username || '?').slice(0, 1).toUpperCase()}</span><div><strong className="d-block">{account.name}</strong><small className="text-muted">@{account.username}</small></div></div></td>
                      <td className="text-capitalize">{account.provider || 'local'}</td>
                      <td><span className={`badge ${account.role === 'admin' ? 'text-bg-dark' : 'text-bg-light border text-secondary'}`}>{account.role}</span></td>
                      <td className="text-end text-muted">{formatDate(account.created_at)}</td>
                    </tr>
                  )) : <tr><td colSpan="4" className="text-muted py-4 text-center">No registered accounts yet.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>
          <section className="admin-panel mt-3">
            <div className="mb-3"><h2 className="h5 fw-bold mb-1">Learning data</h2><p className="text-muted small mb-0">Current content and learner-created records.</p></div>
            <div className="row g-3">
              {[
                ['Study materials', data.content.study_materials, 'bi-folder2-open'],
                ['Published lessons', data.content.published_lessons, 'bi-journal-check'],
                ['Vocabulary entries', data.content.saved_vocabulary, 'bi-translate'],
                ['Tutor conversations', data.content.tutor_conversations, 'bi-chat-left-text'],
              ].map(([label, value, icon]) => (
                <div className="col-6 col-lg-3" key={label}>
                  <div className="admin-content-stat"><i className={`bi ${icon}`} /><div><strong>{number(value)}</strong><span>{label}</span></div></div>
                </div>
              ))}
            </div>
          </section>
          <div className="admin-data-note mt-3"><i className="bi bi-clock-history me-2" />Page views and AI request tracking begin with this release. Older activity is not backfilled. {data.tracking.financial_metrics}</div>
        </>
      )}
    </div>
  );
}
