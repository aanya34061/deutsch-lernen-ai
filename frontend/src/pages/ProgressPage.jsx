import React from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import LoadingState from '../components/LoadingState';
import AlertMessage from '../components/AlertMessage';
import { StaggerGrid, StaggerItem, Tilt3DCard, easeArchitectural } from '../components/ui/MotionPrimitives';

const SKILLS = [
  ['reading', 'Reading comprehension'],
  ['listening', 'Listening comprehension'],
  ['writing', 'Writing'],
  ['speaking', 'Speaking'],
];

export default function ProgressPage({ summary, currentLevel, loading, error, onRefresh }) {
  if (loading) return <LoadingState message="Loading saved progress…" />;
  if (error && !summary) {
    return (
      <div className="container-fluid p-0">
        <AlertMessage type="danger" title="Progress unavailable" message={error} onRetry={onRefresh} />
      </div>
    );
  }

  const scores = summary?.skill_scores || {};
  const daily = summary?.daily_stats || {};
  const hasActivity = Boolean(
    daily.total_exercises ||
      summary?.completed_lessons_count ||
      summary?.vocab_saved_count ||
      summary?.speaking_sessions_count ||
      summary?.listening_resources_completed
  );

  return (
    <div className="container-fluid p-0">
      <div className="learning-page-heading d-flex justify-content-between align-items-center mb-4">
        <div>
          <h3 className="fw-bold mb-1">Progress &amp; Analytics</h3>
          <p className="text-muted mb-0">
            Totals and accuracy are based on saved learner activity across {currentLevel || 'A1'} and all modules.
          </p>
        </div>
        <Link to="/" className="btn btn-outline-secondary btn-sm">
          <i className="bi bi-arrow-left me-1" />Dashboard
        </Link>
      </div>

      <div className="alert alert-light border small mb-4">
        Scores reflect practice accuracy in this app; they are not official CEFR certification results.
      </div>

      {!hasActivity && (
        <div className="alert alert-info mb-4">
          No saved learning activity yet. Complete a lesson, submit a practice activity, or save vocabulary to begin tracking progress.
        </div>
      )}

      <StaggerGrid className="row g-3 mb-4" aria-label="Progress by CEFR level" delay={0.05}>
        {Object.entries(summary?.level_progress || {}).map(([level, value]) => {
          const percent = value.total ? Math.round((value.completed / value.total) * 100) : 0;
          return (
            <StaggerItem className="col-12 col-md-4" key={level}>
              <Tilt3DCard maxTilt={5} lift={-3} className="h-100">
                <div className="card stat-card h-100">
                  <div className="card-body">
                    <div className="d-flex justify-content-between align-items-baseline mb-2">
                      <strong>{level} curriculum</strong>
                      <span className="font-mono small text-muted">{value.completed} / {value.total}</span>
                    </div>
                    <div
                      className="progress"
                      role="progressbar"
                      aria-label={`${level} lesson completion`}
                      aria-valuenow={percent}
                      aria-valuemin="0"
                      aria-valuemax="100"
                      style={{ height: 8 }}
                    >
                      <motion.div
                        className="progress-bar"
                        initial={{ width: 0 }}
                        animate={{ width: `${percent}%` }}
                        transition={{ duration: 0.65, ease: easeArchitectural }}
                      />
                    </div>
                  </div>
                </div>
              </Tilt3DCard>
            </StaggerItem>
          );
        })}
      </StaggerGrid>

      <div className="row g-4">
        <div className="col-lg-7">
          <div className="card stat-card h-100">
            <div className="card-header py-3">
              <h5 className="mb-0 fw-bold">Scored attempts by skill (all levels)</h5>
            </div>
            <div className="card-body">
              {SKILLS.map(([key, label]) => {
                const score = scores[key];
                return (
                  <div className="mb-4" key={key}>
                    <div className="d-flex justify-content-between small fw-bold mb-2">
                      <span>{label}</span>
                      <span className="font-mono">{score == null ? 'No scored attempts' : `${score}%`}</span>
                    </div>
                    {score != null && (
                      <div className="progress" style={{ height: 10 }}>
                        <motion.div
                          className="progress-bar"
                          initial={{ width: 0 }}
                          animate={{ width: `${Math.max(0, Math.min(100, score))}%` }}
                          transition={{ duration: 0.7, ease: easeArchitectural }}
                        />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        <div className="col-lg-5">
          <div className="card stat-card h-100">
            <div className="card-header py-3">
              <h5 className="mb-0 fw-bold">Saved activity</h5>
            </div>
            <div className="card-body">
              <ul className="list-group list-group-flush">
                <li className="list-group-item d-flex justify-content-between">
                  <span>Exercises attempted</span>
                  <strong className="font-mono">{daily.total_exercises ?? 0}</strong>
                </li>
                <li className="list-group-item d-flex justify-content-between">
                  <span>Speaking sessions with response</span>
                  <strong className="font-mono">{summary?.speaking_sessions_count ?? 0}</strong>
                </li>
                <li className="list-group-item d-flex justify-content-between">
                  <span>External listening completed</span>
                  <strong className="font-mono">{summary?.listening_resources_completed ?? 0}</strong>
                </li>
                <li className="list-group-item d-flex justify-content-between">
                  <span>Lessons completed</span>
                  <strong className="font-mono">{summary?.completed_lessons_count ?? 0}</strong>
                </li>
                <li className="list-group-item d-flex justify-content-between">
                  <span>Vocabulary saved / mastered</span>
                  <strong className="font-mono">{summary?.vocab_saved_count ?? 0} / {summary?.vocab_mastered_count ?? 0}</strong>
                </li>
                <li className="list-group-item d-flex justify-content-between">
                  <span>Attempts today</span>
                  <strong className="font-mono">{daily.completed_today ?? 0}</strong>
                </li>
                <li className="list-group-item d-flex justify-content-between">
                  <span>Time recorded today</span>
                  <strong className="font-mono">{daily.today_minutes ?? 0} min</strong>
                </li>
                <li className="list-group-item d-flex justify-content-between">
                  <span>Practice day streak</span>
                  <strong className="font-mono">{daily.streak_days ?? 0} days</strong>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
