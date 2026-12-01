import React, { useCallback, useEffect, useState } from 'react';
import { archiveAdminGoetheTest, generateAdminGoetheTest, getAdminGoetheOverview, getAdminGoetheTests, publishAdminGoetheTest, updateAdminGoetheTest } from '../services/api';
import LoadingState from '../components/LoadingState';

const LEVELS = ['A1', 'A2', 'B1'];

export default function AdminGoethePage() {
  const [tests, setTests] = useState([]);
  const [overview, setOverview] = useState(null);
  const [level, setLevel] = useState('');
  const [status, setStatus] = useState('');
  const [theme, setTheme] = useState('');
  const [selected, setSelected] = useState(null);
  const [editor, setEditor] = useState('');
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const params = {};
      if (level) params.level = level;
      if (status) params.status = status;
      const [rows, stats] = await Promise.all([getAdminGoetheTests(params), getAdminGoetheOverview()]);
      setTests(rows);
      setOverview(stats);
      if (selected) {
        const current = rows.find((item) => item.test_id === selected.test_id);
        if (current) { setSelected(current); setEditor(JSON.stringify(current.modules, null, 2)); }
      }
      setError('');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load Goethe test management.');
    } finally {
      setLoading(false);
    }
  }, [level, status, selected?.test_id]);

  useEffect(() => { refresh(); }, [refresh]);

  const generate = async (chosenLevel) => {
    setWorking(true); setError(''); setNotice('AI is drafting an original test. This can take a little while.');
    try {
      const created = await generateAdminGoetheTest(chosenLevel, theme || undefined);
      setNotice(`Draft created: ${created.title}. Review its modules and answer keys before publishing.`);
      setSelected(created); setEditor(JSON.stringify(created.modules, null, 2));
      await refresh();
    } catch (err) { setNotice(''); setError(err.response?.data?.detail || 'The existing AI provider could not generate this test.'); }
    finally { setWorking(false); }
  };

  const saveDraft = async () => {
    if (!selected) return;
    setWorking(true); setError('');
    try {
      const modules = JSON.parse(editor);
      const updated = await updateAdminGoetheTest(selected.test_id, { modules });
      setSelected(updated); setEditor(JSON.stringify(updated.modules, null, 2));
      setNotice('Draft saved. Review and publish it when the content and answer keys are ready.');
      await refresh();
    } catch (err) { setError(err instanceof SyntaxError ? 'The module JSON is not valid.' : err.response?.data?.detail || 'Could not save this draft.'); }
    finally { setWorking(false); }
  };

  const publish = async (test) => {
    if (!window.confirm(`Publish “${test.title}” for learners? Please confirm you have reviewed the answer keys and rubrics.`)) return;
    setWorking(true); setError('');
    try { await publishAdminGoetheTest(test.test_id); setNotice(`${test.title} is published.`); await refresh(); }
    catch (err) { setError(err.response?.data?.detail || 'Could not publish this test.'); }
    finally { setWorking(false); }
  };

  const archive = async (test) => {
    if (!window.confirm(`Archive “${test.title}”? Existing attempt reports will remain available.`)) return;
    setWorking(true); setError('');
    try { await archiveAdminGoetheTest(test.test_id); setNotice(`${test.title} is archived.`); if (selected?.test_id === test.test_id) setSelected(null); await refresh(); }
    catch (err) { setError(err.response?.data?.detail || 'Could not archive this test.'); }
    finally { setWorking(false); }
  };

  if (loading && !overview) return <LoadingState message="Loading Goethe test management…" />;
  return (
    <div className="admin-page container-fluid px-0">
      <div className="admin-page-heading d-flex flex-wrap justify-content-between gap-3 mb-4"><div><div className="admin-eyebrow"><i className="bi bi-journal-check me-2" />ASSESSMENT CONTENT</div><h1 className="h2 fw-bold mb-1">Goethe mock test management</h1><p className="text-muted mb-0">Generate original AI drafts, review every module and answer key, then publish for learners.</p></div><button className="btn btn-outline-secondary align-self-start" onClick={refresh} disabled={loading}><i className="bi bi-arrow-clockwise me-1" />Refresh</button></div>
      {error && <div className="alert alert-danger" role="alert">{error}</div>}{notice && <div className="alert alert-info" role="status">{notice}</div>}
      <div className="row g-3 mb-4">{[['Mock tests', overview?.tests?.length ?? 0], ['Submitted attempts', overview?.total_attempts ?? 0], ['Unique learners', overview?.unique_learners ?? 0], ['Average complete score', overview?.average_score == null ? '—' : `${overview.average_score}%`]].map(([label, value]) => <div className="col-6 col-xl-3" key={label}><div className="admin-metric-card"><span>{label}</span><strong>{value}</strong></div></div>)}</div>

      <section className="admin-panel mb-4"><h2 className="h5 fw-bold">Create an AI draft</h2><p className="small text-muted">Uses the configured app provider. Generated content remains a draft until reviewed and published.</p><div className="row g-2 align-items-end"><div className="col-12 col-md-3"><label className="form-label" htmlFor="goethe-theme">Theme (optional)</label><input id="goethe-theme" className="form-control" maxLength="120" value={theme} onChange={(event) => setTheme(event.target.value)} placeholder="e.g. travel, work, community" /></div>{LEVELS.map((item) => <div className="col-4 col-md-2" key={item}><button type="button" className="btn btn-primary w-100" onClick={() => generate(item)} disabled={working}><i className="bi bi-stars me-1" />Generate {item}</button></div>)}</div></section>

      <section className="admin-panel mb-4"><div className="d-flex flex-wrap justify-content-between gap-2 align-items-end mb-3"><div><h2 className="h5 fw-bold mb-1">Tests and learner performance</h2><p className="small text-muted mb-0">Average scores include attempts with complete AI feedback; every generated item stays under review until published.</p></div><div className="d-flex gap-2"><select className="form-select form-select-sm" aria-label="Filter level" value={level} onChange={(event) => setLevel(event.target.value)}><option value="">All levels</option>{LEVELS.map((item) => <option key={item}>{item}</option>)}</select><select className="form-select form-select-sm" aria-label="Filter status" value={status} onChange={(event) => setStatus(event.target.value)}><option value="">All statuses</option>{['draft','published','archived'].map((item) => <option key={item}>{item}</option>)}</select></div></div>
        <div className="table-responsive"><table className="table align-middle"><thead><tr><th>Test</th><th>Level</th><th>Status</th><th>Attempts</th><th>Learners</th><th>Completion</th><th>Average / module scores</th><th className="text-end">Actions</th></tr></thead><tbody>{tests.map((test) => { const stats = overview?.tests?.find((item) => item.test_id === test.test_id); return <tr key={test.test_id}><td><strong>{test.title}</strong><small className="d-block text-muted">{test.theme || '—'} · v{test.content_version || 1}</small></td><td>{test.level}</td><td><span className={`badge ${test.status === 'published' ? 'text-bg-success' : test.status === 'draft' ? 'text-bg-warning' : 'text-bg-secondary'}`}>{test.status}</span>{test.is_premium && <span className="badge text-bg-dark ms-1">Premium</span>}</td><td>{stats?.attempts ?? test.attempt_count ?? 0}<small className="d-block text-muted">{stats?.started_attempts ?? 0} started</small></td><td>{stats?.unique_learners ?? 0}</td><td>{stats?.completion_rate == null ? '—' : `${stats.completion_rate}%`}</td><td>{stats?.average_score == null ? '—' : <><span>{stats.average_score}% overall</span><small className="d-block text-muted">{stats.module_averages ? `H ${stats.module_averages.hoeren ?? '—'} · L ${stats.module_averages.lesen ?? '—'} · W ${stats.module_averages.schreiben ?? '—'} · S ${stats.module_averages.sprechen ?? '—'}` : ''}</small></>}</td><td className="text-end"><div className="d-inline-flex gap-1"><button className="btn btn-sm btn-outline-primary" onClick={() => { setSelected(test); setEditor(JSON.stringify(test.modules, null, 2)); }}>Review / edit</button>{test.status === 'draft' && <button className="btn btn-sm btn-success" onClick={() => publish(test)} disabled={working}>Publish</button>}{test.status !== 'archived' && <button className="btn btn-sm btn-outline-secondary" onClick={() => archive(test)} disabled={working}>Archive</button>}</div></td></tr>; })}{!tests.length && <tr><td colSpan="8" className="text-muted text-center py-4">No tests match these filters.</td></tr>}</tbody></table></div>
      </section>

      <section className="admin-panel mb-4"><h2 className="h5 fw-bold">Most difficult objective questions</h2><div className="table-responsive"><table className="table table-sm align-middle mb-0"><thead><tr><th>Level</th><th>Module</th><th>Question</th><th>Correct rate</th><th>Responses</th></tr></thead><tbody>{(overview?.hardest_questions || []).map((item) => <tr key={item.question_id}><td>{item.level}</td><td className="text-capitalize">{item.module}</td><td>{item.prompt}</td><td>{item.correct_rate}%</td><td>{item.attempts}</td></tr>)}{!overview?.hardest_questions?.length && <tr><td colSpan="5" className="text-muted text-center py-3">Question difficulty statistics will appear after learners submit tests.</td></tr>}</tbody></table></div></section>

      {selected && <section className="admin-panel"><div className="d-flex flex-wrap justify-content-between align-items-start gap-2"><div><h2 className="h5 fw-bold mb-1">Review: {selected.title}</h2><p className="small text-muted">{selected.status === 'published' ? 'Published tests are read-only here. Archive and create a new version to edit safely.' : 'Edit JSON content. All four modules and objective answer keys are validated before publish.'}</p></div><button className="btn-close" aria-label="Close test editor" onClick={() => setSelected(null)} /></div><details className="mb-3"><summary className="fw-semibold">Preview full content and answer keys</summary><pre className="goethe-admin-preview mt-2">{JSON.stringify(selected.modules, null, 2)}</pre></details>{selected.status !== 'published' && <><label htmlFor="goethe-module-editor" className="form-label fw-semibold">Module content JSON</label><textarea id="goethe-module-editor" className="form-control goethe-module-editor" spellCheck="false" value={editor} onChange={(event) => setEditor(event.target.value)} /><button className="btn btn-primary mt-3" onClick={saveDraft} disabled={working}>{working ? 'Saving…' : 'Save draft changes'}</button></>}</section>}
    </div>
  );
}
