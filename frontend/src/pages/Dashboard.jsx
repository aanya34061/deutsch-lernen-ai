import React from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import AlertMessage from '../components/AlertMessage';
import LoadingState from '../components/LoadingState';
import LevelSelector from '../components/LevelSelector';
import ThreeHeroScene from '../components/ui/LazyThreeHeroScene';
import { StaggerGrid, StaggerItem, Tilt3DCard, easeArchitectural } from '../components/ui/MotionPrimitives';

const skillLinks = [
  ['reading', 'Lesen', 'Reading', '/lesen'],
  ['listening', 'Hören', 'Listening', '/hoeren'],
  ['writing', 'Schreiben', 'Writing', '/schreiben'],
  ['speaking', 'Sprechen', 'Speaking', '/sprechen'],
];

export default function Dashboard({ summary, loading, error, mongoUnavailable, onRefresh, onLevelChange, subscriptionStatus }) {
  if (loading && !summary) return <LoadingState message="Loading your German learning workspace…" />;
  if (error && !summary) {
    return (
      <div className="container-fluid p-0">
        <AlertMessage type="danger" title="Dashboard unavailable" message={error} onRetry={onRefresh} />
      </div>
    );
  }

  const daily = summary?.daily_stats;
  const skills = summary?.skill_scores;
  const materials = summary?.recent_materials || [];
  const vocab = summary?.vocab_queue || [];
  const metric = (value) => (value == null ? '—' : `${value}%`);

  return (
    <div className="dashboard-container">
      {mongoUnavailable && (
        <AlertMessage
          type="danger"
          title="Database unavailable"
          message="The app cannot load or save your data until MongoDB is reachable."
          onRetry={onRefresh}
        />
      )}
      {error && (
        <AlertMessage
          type="warning"
          title="Could not load dashboard"
          message={error}
          onRetry={onRefresh}
        />
      )}

      {/* Executive 3D Hero Card */}
      <motion.div
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.42, ease: easeArchitectural }}
        className="card dashboard-welcome mb-4 border-0"
      >
        <ThreeHeroScene variant="dashboard" />
        <div className="card-body d-flex flex-column flex-md-row justify-content-between align-items-md-center gap-3">
          <div style={{ maxWidth: 540 }}>
            <span className="dashboard-level-badge">
              <i className="bi bi-layers-fill" /> CEFR LEVEL {summary?.current_level || 'A1'}
            </span>
            <h2 className="mt-2 mb-1">Guten Tag, {summary?.learner_name || 'Learner'}.</h2>
            <p className="mb-0">
              Your structured curriculum, skill analytics, and saved study materials are synchronized below.
            </p>
          </div>
          <div className="position-relative" style={{ zIndex: 3 }}>
            <LevelSelector currentLevel={summary?.current_level || 'A1'} onLevelChange={onLevelChange} />
          </div>
        </div>
      </motion.div>

      <SubscriptionCard status={subscriptionStatus} />

      {/* 3D Interactive KPI Grid */}
      <StaggerGrid className="row g-3 mb-4" delay={0.045}>
        <Metric label="Lessons completed" value={summary?.completed_lessons_count ?? 0} icon="bi-journal-check" />
        <Metric label="Exercises attempted" value={daily?.total_exercises ?? 0} icon="bi-check2-square" />
        <Metric label="Practice today" value={`${daily?.completed_today ?? 0}`} icon="bi-calendar-check" />
        <Metric label="Vocabulary saved / mastered" value={`${summary?.vocab_saved_count ?? 0} / ${summary?.vocab_mastered_count ?? 0}`} icon="bi-card-checklist" />
        <Metric label="Exercise time today" value={`${daily?.today_minutes ?? 0} min`} icon="bi-clock-history" />
        <Metric label="Vocabulary due" value={summary?.vocab_due_count ?? 0} icon="bi-arrow-repeat" />
      </StaggerGrid>

      {/* Competency Progress */}
      <section className="card stat-card mb-4">
        <div className="card-header py-3 d-flex justify-content-between align-items-center">
          <h5 className="mb-0 fw-bold">Progress by Competency</h5>
          <Link to="/progress" className="small text-decoration-none fw-semibold">
            Detailed analytics <i className="bi bi-arrow-right ms-1" />
          </Link>
        </div>
        <div className="card-body">
          <div className="row g-3">
            {skillLinks.map(([key, de, en, href]) => {
              const score = skills?.[key];
              return (
                <div className="col-sm-6 col-xl-3" key={key}>
                  <div className="skill-progress-tile d-flex flex-column">
                    <div className="d-flex justify-content-between align-items-baseline mb-2">
                      <strong>
                        {de} <span className="text-muted fw-normal small">({en})</span>
                      </strong>
                      <span className="fw-bold font-mono small">{metric(score)}</span>
                    </div>
                    {score != null ? (
                      <div className="progress mb-3" style={{ height: 7 }}>
                        <motion.div
                          className="progress-bar"
                          initial={{ width: 0 }}
                          animate={{ width: `${Math.max(0, Math.min(100, score))}%` }}
                          transition={{ duration: 0.7, ease: easeArchitectural }}
                        />
                      </div>
                    ) : (
                      <p className="small text-muted mb-3">No scored attempts yet.</p>
                    )}
                    <Link className="btn btn-sm btn-outline-secondary w-100 mt-auto" to={href}>
                      Open practice
                    </Link>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Review Queue & Recent Library */}
      <div className="row g-4 mb-4">
        <div className="col-lg-6">
          <section className="card stat-card h-100">
            <div className="card-header py-3 d-flex justify-content-between align-items-center">
              <h5 className="mb-0 fw-bold">Vocabulary due for review</h5>
              <Link to="/vocabulary" className="small text-decoration-none fw-semibold">Open Deck</Link>
            </div>
            <div className="card-body">
              {vocab.length ? (
                vocab.map((item) => (
                  <div className="border-bottom py-2 d-flex justify-content-between align-items-center" key={item.id || item._id}>
                    <strong>{item.word}</strong>
                    <span className="text-muted small">{item.meaning_en}</span>
                  </div>
                ))
              ) : (
                <p className="text-muted mb-0">
                  No saved vocabulary is due. <Link to="/vocabulary">Add a word</Link> or explore a lesson.
                </p>
              )}
            </div>
          </section>
        </div>

        <div className="col-lg-6">
          <section className="card stat-card h-100">
            <div className="card-header py-3 d-flex justify-content-between align-items-center">
              <h5 className="mb-0 fw-bold">Recent library materials</h5>
              <Link to="/library" className="small text-decoration-none fw-semibold">Open Library</Link>
            </div>
            <div className="card-body">
              {materials.length ? (
                materials.map((item) => (
                  <div className="border-bottom py-2" key={item.id || item._id}>
                    <strong>{item.title}</strong>
                    <div className="small text-muted">
                      {item.cefr_level || 'Level not set'} · {item.status || 'Status unavailable'}
                    </div>
                  </div>
                ))
              ) : (
                <p className="text-muted mb-0">
                  Your Library is empty. <Link to="/library">Upload your first notes</Link>.
                </p>
              )}
            </div>
          </section>
        </div>
      </div>

      {/* Next Study Action */}
      <Tilt3DCard maxTilt={2.5} lift={-2}>
        <section className="card stat-card">
          <div className="card-body d-flex flex-column flex-md-row justify-content-between align-items-md-center gap-3">
            <div>
              <h5 className="mb-1 fw-bold">Continue your structured curriculum</h5>
              <p className="text-muted mb-0">
                Browse the authored A1–B1 modules and track completion across grammar and practice drills.
              </p>
            </div>
            <Link className="btn btn-primary px-4 flex-shrink-0" to="/lessons">
              Browse lessons <i className="bi bi-arrow-right ms-1" />
            </Link>
          </div>
        </section>
      </Tilt3DCard>
    </div>
  );
}

function SubscriptionCard({ status }) {
  if (!status) return null;
  const active = status.is_active;
  const expired = status.status === 'expired';
  return (
    <motion.section
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: easeArchitectural }}
      className={`subscription-dashboard-card mb-4 ${active ? 'active' : ''}`}
    >
      <div className="d-flex flex-column flex-md-row justify-content-between align-items-md-center gap-3">
        <div className="d-flex align-items-start gap-3">
          <span className={`subscription-dashboard-icon ${active ? 'active' : ''}`}>
            <i className={`bi ${active ? 'bi-patch-check-fill' : expired ? 'bi-hourglass-bottom' : 'bi-gem'}`} />
          </span>
          <div>
            <div className="d-flex align-items-center gap-2 flex-wrap">
              <h2 className="h5 fw-bold mb-0">
                {active ? 'Pro Workspace Active' : expired ? 'Pro Access Expired' : 'Standard Plan'}
              </h2>
              {active && (
                <span className="badge bg-success-subtle text-success border border-success-subtle">
                  {status.days_remaining} days left
                </span>
              )}
            </div>
            <p className="text-muted small mb-0 mt-1">
              {active
                ? `Full access active through ${new Date(status.expires_at).toLocaleDateString()}.`
                : expired
                ? 'Your notes and learning progress remain saved. Renew to unlock AI Tutor, Notes, and Question Bank.'
                : 'Unlock AI Tutor, Study Notes, and Smart Question Bank with Pro Access.'}
            </p>
          </div>
        </div>
        <Link
          className={`btn ${active ? 'btn-outline-primary' : 'btn-primary'} flex-shrink-0`}
          to={active ? '/subscription/status' : '/subscription'}
        >
          {active ? 'Manage Plan' : expired ? 'Renew Pro' : 'Upgrade to Pro'}
        </Link>
      </div>
    </motion.section>
  );
}

function Metric({ label, value, icon }) {
  return (
    <StaggerItem className="col-sm-6 col-xl-4 col-xxl-2">
      <Tilt3DCard maxTilt={7} lift={-4} className="h-100">
        <div className="card dashboard-metric-card h-100">
          <div className="card-body d-flex justify-content-between align-items-center gap-2">
            <div className="min-width-0">
              <div className="metric-label text-truncate">{label}</div>
              <strong className="metric-value font-mono">{value}</strong>
            </div>
            <span className="dashboard-metric-icon">
              <i className={`bi ${icon}`} />
            </span>
          </div>
        </div>
      </Tilt3DCard>
    </StaggerItem>
  );
}
