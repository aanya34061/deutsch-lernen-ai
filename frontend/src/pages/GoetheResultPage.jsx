import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { getGoetheResult } from '../services/api';
import LoadingState from '../components/LoadingState';

const MODULE_NAMES = { hoeren: 'Hören', lesen: 'Lesen', schreiben: 'Schreiben', sprechen: 'Sprechen' };

export default function GoetheResultPage() {
  const { attemptId } = useParams();
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    getGoetheResult(attemptId)
      .then((data) => { if (active) setResult(data); })
      .catch((err) => { if (active) setError(err.response?.data?.detail || err.message || 'Could not load this practice report.'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [attemptId]);

  if (loading) return <LoadingState message="Preparing your Goethe practice report…" />;
  if (error) return <div className="alert alert-warning">{error}<div className="mt-3"><Link to="/goethe-exam" className="btn btn-sm btn-outline-primary">Back to exam preparation</Link></div></div>;
  if (!result) return null;

  return (
    <div className="goethe-result-page">
      <header className="goethe-result-hero">
        <div><span className="goethe-kicker">{result.level || 'GOETHE'} · PRACTICE REPORT</span><h1>Mock test complete</h1><p className="mb-0">Use this report to decide what to practise next. This is not an official examination score.</p></div>
        <div className="goethe-score-ring"><strong>{result.score_percent == null ? `${result.total_score ?? 0}` : `${result.score_percent}%`}</strong><span>{result.score_percent == null ? 'objective points / 100' : 'practice score'}</span></div>
      </header>
      {result.grading_status !== 'complete' && <div className="alert alert-warning mt-3">Objective answers are scored. AI feedback for one or more writing or speaking tasks was unavailable, so a complete overall percentage is not shown.</div>}
      <div className="row g-3 mt-1">
        {Object.entries(result.module_scores || {}).map(([key, module]) => <div className="col-12 col-sm-6 col-xl-3" key={key}><section className="goethe-score-card"><span>{MODULE_NAMES[key] || key}</span><strong>{module.score == null ? 'Feedback pending' : `${module.score} / ${module.out_of}`}</strong><div className="progress"><div className="progress-bar" style={{ width: `${module.percentage ?? 0}%` }} /></div>{module.percentage != null && <small>{module.percentage}%</small>}</section></div>)}
      </div>

      <section className="goethe-info-panel mt-4">
        <h2 className="h5 fw-bold">Objective answer review</h2>
        <div className="table-responsive"><table className="table align-middle"><thead><tr><th>Module</th><th>Question</th><th>Your answer</th><th>Expected answer</th><th>Review</th></tr></thead><tbody>{(result.objective_results || []).map((item) => <tr key={item.question_id}><td>{MODULE_NAMES[item.module]}</td><td>{item.prompt}</td><td>{item.answer || <span className="text-muted">No answer</span>}</td><td>{item.correct_answer}</td><td><span className={`badge ${item.is_correct ? 'text-bg-success' : 'text-bg-danger'}`}>{item.is_correct ? 'Correct' : 'Review'}</span><div className="small text-muted mt-1">{item.explanation}</div></td></tr>)}</tbody></table></div>
      </section>

      {['schreiben', 'sprechen'].map((key) => <section className="goethe-info-panel mt-3" key={key}><h2 className="h5 fw-bold">{MODULE_NAMES[key]} practice feedback</h2>{(result[`${key === 'schreiben' ? 'writing' : 'speaking'}_feedback`] || []).map((item, index) => <article className="goethe-feedback-item" key={index}><div className="d-flex justify-content-between gap-2"><strong>Task {index + 1}</strong><span>{item.score == null ? 'AI feedback unavailable' : `${item.score} / 25`}</span></div><p className="mb-2 mt-2">{item.summary}</p>{item.strengths?.length > 0 && <div><strong className="small">What worked</strong><ul>{item.strengths.map((value, i) => <li key={i}>{value}</li>)}</ul></div>}{item.corrections?.length > 0 && <div className="table-responsive"><table className="table table-sm"><thead><tr><th>Your wording</th><th>Suggested correction</th><th>Why</th></tr></thead><tbody>{item.corrections.map((correction, i) => <tr key={i}><td>{correction.original}</td><td>{correction.correction}</td><td>{correction.explanation}</td></tr>)}</tbody></table></div>}{item.improved_version && <div className="goethe-improved-answer"><strong>Possible improved version</strong><p className="mb-0 mt-1">{item.improved_version}</p></div>}</article>)}</section>)}

      <footer className="d-flex flex-wrap gap-2 mt-4"><Link to="/goethe-exam" className="btn btn-primary">Back to exam preparation</Link><Link to="/lessons" className="btn btn-outline-secondary">Review German lessons</Link></footer>
      <p className="text-muted small mt-3">{result.practice_disclaimer}</p>
    </div>
  );
}
