import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { getGoetheProgress, getGoetheTests, startGoetheAttempt } from '../services/api';
import LoadingState from '../components/LoadingState';
import ThreeHeroScene from '../components/ui/LazyThreeHeroScene';
import { StaggerGrid, StaggerItem, Tilt3DCard, easeArchitectural } from '../components/ui/MotionPrimitives';

const LEVELS = [
  { id: 'A1', name: 'Start Deutsch 1', description: 'Build confidence with simple everyday German and familiar situations.', color: 'blue', duration: '65 min written + 15 min speaking' },
  { id: 'A2', name: 'Goethe-Zertifikat A2', description: 'Practise common conversations, short texts, messages, and everyday plans.', color: 'coral', duration: '90 min written + 15 min speaking' },
  { id: 'B1', name: 'Goethe-Zertifikat B1', description: 'Work with longer texts, opinions, practical writing, and collaborative speaking.', color: 'mint', duration: '165 min written + 15 min speaking' },
];

export default function GoetheExamPage({ subscriptionStatus }) {
  const navigate = useNavigate();
  const [progress, setProgress] = useState(null);
  const [tests, setTests] = useState([]);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState('');
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [progressData, testRows] = await Promise.all([getGoetheProgress(), getGoetheTests()]);
      setProgress(progressData.levels || {});
      setHistory(progressData.history || []);
      setTests(Array.isArray(testRows) ? testRows : []);
    } catch (err) {
      setError(err.response?.data?.detail?.message || err.response?.data?.detail || err.message || 'Could not load Goethe practice tests.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const begin = async (test) => {
    setStarting(test.test_id);
    setError('');
    try {
      const attempt = await startGoetheAttempt(test.test_id);
      navigate(`/goethe-exam/test/${encodeURIComponent(attempt.test_id)}`);
    } catch (err) {
      const details = err.response?.data?.detail;
      setError(details?.message || details || err.message || 'Could not start this mock test.');
      if (err.response?.status === 409 && details?.attempt_id) {
        navigate(`/goethe-exam/test/${encodeURIComponent(details.test_id || '')}`);
      }
    } finally {
      setStarting('');
    }
  };

  const isPremium = subscriptionStatus?.is_active;

  return (
    <div className="container-fluid px-0 goethe-page">
      <motion.section
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.42, ease: easeArchitectural }}
        className="goethe-hero mb-4"
      >
        <ThreeHeroScene variant="goethe" />
        <div className="goethe-hero-copy">
          <span className="goethe-kicker"><i className="bi bi-award-fill me-2" />EXAM PREPARATION · A1—B1</span>
          <h1>Get ready for your Goethe exam</h1>
          <p>Practise all four modules with original, level-based mock tests. Your answers and progress stay saved to your account.</p>
          <div className="d-flex flex-wrap gap-2 mt-3">
            <a className="btn btn-light fw-semibold" href="https://www.goethe.de/ins/de/en/prf/gzsd1.cfm" target="_blank" rel="noreferrer">
              Official exam information <i className="bi bi-box-arrow-up-right ms-1" />
            </a>
            {isPremium && (
              <span className="goethe-premium-pill">
                <i className="bi bi-patch-check-fill me-1" />Pro active
              </span>
            )}
          </div>
        </div>
      </motion.section>

      {error && (
        <div className="alert alert-warning d-flex justify-content-between align-items-center" role="alert">
          <span>{error}</span>
          <div className="d-flex gap-2">
            <Link to="/subscription" className="btn btn-sm btn-primary">Unlock Pro</Link>
            <button className="btn btn-sm btn-outline-secondary" onClick={refresh}>Retry</button>
          </div>
        </div>
      )}

      {loading ? <LoadingState message="Loading your exam practice and progress…" /> : (
        <>
          <div className="d-flex flex-wrap justify-content-between align-items-end gap-2 mb-3">
            <div>
              <h2 className="h4 fw-bold mb-1">Choose your level</h2>
              <p className="text-muted small mb-0">Each level starts with three complete free practice tests.</p>
            </div>
            <span className="text-muted small">
              <i className="bi bi-shield-check me-1 text-success" />Practice only · Not an official exam or certificate
            </span>
          </div>

          <StaggerGrid className="row g-3 mb-4" delay={0.06}>
            {LEVELS.map((level) => {
              const state = progress?.[level.id] || {};
              const remaining = state.free_attempts_remaining ?? 3;
              const levelTests = tests.filter((test) => test.level === level.id);
              const completed = state.completed_tests || 0;
              const percent = Math.min(100, Math.round((completed / 3) * 100));

              return (
                <StaggerItem className="col-12 col-xl-4" key={level.id}>
                  <Tilt3DCard maxTilt={4} lift={-4} className="h-100">
                    <div className={`goethe-level-card ${level.color}`}>
                      <div className="d-flex justify-content-between align-items-start gap-2">
                        <div>
                          <span className="goethe-level-tag">GOETHE-ZERTIFIKAT</span>
                          <h3>{level.id}</h3>
                          <h4>{level.name}</h4>
                        </div>
                        <span className="goethe-duration">
                          <i className="bi bi-clock me-1" />{level.duration}
                        </span>
                      </div>

                      <p className="text-muted small mt-2 mb-3">{level.description}</p>

                      <div className="d-flex justify-content-between small fw-semibold mb-1">
                        <span>Free attempts used</span>
                        <span className="font-mono">{Math.min(completed, 3)} / 3</span>
                      </div>
                      <div className="progress goethe-progress mb-2" role="progressbar" aria-label={`${level.id} free test progress`} aria-valuenow={percent} aria-valuemin="0" aria-valuemax="100">
                        <motion.div
                          className="progress-bar"
                          initial={{ width: 0 }}
                          animate={{ width: `${percent}%` }}
                          transition={{ duration: 0.65, ease: easeArchitectural }}
                        />
                      </div>

                      <div className="goethe-level-stats mb-3">
                        <span>{remaining} free {remaining === 1 ? 'attempt' : 'attempts'} left</span>
                        <span>{state.average_score == null ? 'Average score —' : `Average ${state.average_score}%`}</span>
                      </div>

                      {state.in_progress_attempt_id && (
                        <button
                          className="btn btn-sm btn-outline-primary mb-3"
                          onClick={() => navigate(`/goethe-exam/test/${encodeURIComponent(state.in_progress_test_id)}`)}
                        >
                          <i className="bi bi-play-circle me-1" />Resume in-progress test
                        </button>
                      )}

                      <div className="goethe-test-list">
                        {levelTests.map((test) => {
                          const locked = !isPremium && (test.is_premium || remaining === 0);
                          return (
                            <div className={`goethe-test-row ${locked ? 'locked' : ''}`} key={test.test_id}>
                              <div className="goethe-test-number">
                                {test.test_number > 3 ? <i className="bi bi-stars" /> : `0${test.test_number}`}
                              </div>
                              <div className="flex-grow-1 min-width-0">
                                <strong>{test.title.replace('Goethe-format ', '')}</strong>
                                <small>{test.theme} · {test.duration_minutes} min</small>
                                {test.completed_attempts > 0 && (
                                  <small className="text-success">
                                    <i className="bi bi-check-circle me-1" />
                                    Completed · latest {test.latest_score == null ? 'AI feedback pending' : `${test.latest_score}%`}
                                  </small>
                                )}
                              </div>
                              {locked ? (
                                <Link to="/subscription" className="btn btn-sm btn-outline-primary">Unlock</Link>
                              ) : (
                                <button
                                  className="btn btn-sm btn-primary"
                                  onClick={() => begin(test)}
                                  disabled={starting === test.test_id}
                                >
                                  {starting === test.test_id ? (
                                    <span className="spinner-border spinner-border-sm" />
                                  ) : (
                                    <>
                                      <i className={`bi ${state.in_progress_test_id === test.test_id ? 'bi-play-fill' : 'bi-arrow-right'}`} />{' '}
                                      {state.in_progress_test_id === test.test_id ? 'Resume' : 'Start'}
                                    </>
                                  )}
                                </button>
                              )}
                            </div>
                          );
                        })}
                        {levelTests.length === 0 && (
                          <p className="text-muted small mb-0">No published tests are available yet.</p>
                        )}
                      </div>
                    </div>
                  </Tilt3DCard>
                </StaggerItem>
              );
            })}
          </StaggerGrid>

          <section className="goethe-info-panel mb-4">
            <h2 className="h5 fw-bold mb-3">Four modules. One saved attempt.</h2>
            <div className="row g-3">
              {[
                ['Hören', 'bi-headphones', 'Listen to original German prompts and answer comprehension questions.'],
                ['Lesen', 'bi-book-half', 'Read everyday texts and select answers; keys stay hidden until submission.'],
                ['Schreiben', 'bi-pencil-square', 'Write to the prompt and receive AI practice feedback when available.'],
                ['Sprechen', 'bi-mic', 'Practise speaking prompts with optional microphone recording and AI feedback.'],
              ].map(([title, icon, text]) => (
                <div className="col-12 col-sm-6 col-xl-3" key={title}>
                  <div className="goethe-module-intro">
                    <i className={`bi ${icon}`} />
                    <strong>{title}</strong>
                    <span>{text}</span>
                  </div>
                </div>
              ))}
            </div>
            <p className="small text-muted mt-3 mb-0">
              These are independent practice tests designed to help learners prepare for Goethe-Zertifikat examinations. They are not official Goethe-Institut examination papers and are not affiliated with or endorsed by the Goethe-Institut.{' '}
              <a href="https://www.goethe.de/ins/de/en/prf/gzsd1.cfm" target="_blank" rel="noreferrer">View official exam information</a>.
            </p>
          </section>

          <section className="goethe-info-panel">
            <div className="d-flex justify-content-between align-items-center mb-3">
              <div>
                <h2 className="h5 fw-bold mb-1">Your completed tests</h2>
                <p className="small text-muted mb-0">Reports stay available after Pro access ends.</p>
              </div>
              <button className="btn btn-sm btn-outline-secondary" onClick={refresh}>
                <i className="bi bi-arrow-clockwise me-1" />Refresh
              </button>
            </div>
            {history.length ? (
              <div className="table-responsive">
                <table className="table align-middle mb-0">
                  <thead>
                    <tr>
                      <th>Mock test</th>
                      <th>Level</th>
                      <th>Result</th>
                      <th>Submitted</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {history.map((item) => (
                      <tr key={item.attempt_id}>
                        <td>{item.title}</td>
                        <td><span className="badge bg-primary-subtle text-primary">{item.level}</span></td>
                        <td className="font-mono">
                          {item.score_percent == null ? 'Practice feedback incomplete' : `${item.score_percent}%`}
                        </td>
                        <td>{item.submitted_at ? new Date(item.submitted_at).toLocaleDateString() : '—'}</td>
                        <td className="text-end">
                          <Link className="btn btn-sm btn-outline-primary" to={`/goethe-exam/result/${item.attempt_id}`}>
                            View report
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-muted small mb-0">Your submitted test reports will appear here.</p>
            )}
          </section>
        </>
      )}
    </div>
  );
}
