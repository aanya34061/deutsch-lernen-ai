import React from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Tilt3DCard } from './ui/MotionPrimitives';

const DETAILS = {
  tutor: {
    title: 'Learn German with your personal AI tutor',
    text: 'Get instant explanations for complex grammar, practice contextual German dialogues, and receive level-calibrated feedback grounded in your own uploaded study materials.',
    icon: 'bi-cpu-fill',
  },
  notes: {
    title: 'Organize your German study notes',
    text: 'Build a structured, searchable knowledge base of grammar rules, vocabulary insights, and AI-synthesized summaries across A1–B1.',
    icon: 'bi-journal-text',
  },
  questions: {
    title: 'Practice with your smart question bank',
    text: 'Generate targeted drills from your materials, isolate weak spots, and master exam patterns across reading, grammar, and vocabulary.',
    icon: 'bi-patch-question',
  },
};

export default function PremiumFeatureLock({ feature = 'tutor', subscriptionStatus = null }) {
  const detail = DETAILS[feature] || DETAILS.tutor;
  return (
    <div className="premium-lock-wrap">
      <Tilt3DCard maxTilt={5} lift={-2} className="w-100" style={{ maxWidth: 720 }}>
        <section className="premium-lock-card">
          <motion.div
            initial={{ scale: 0.9, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ duration: 0.35 }}
            className="premium-lock-icon"
          >
            <i className={`bi ${detail.icon}`} />
          </motion.div>
          <span className="badge rounded-pill bg-primary-subtle text-primary border border-primary-subtle mb-3 px-3 py-2">
            PRO WORKSPACE FEATURE
          </span>
          <h1 className="h3 fw-bold">{detail.title}</h1>
          <p className="text-muted mx-auto">{detail.text}</p>
          <div className="d-flex flex-wrap justify-content-center gap-2 mt-4">
            <Link className="btn btn-primary btn-lg px-4" to="/subscription">
              Upgrade to Pro <i className="bi bi-arrow-right ms-1" />
            </Link>
            <Link className="btn btn-outline-secondary btn-lg px-4" to="/">
              Back to dashboard
            </Link>
          </div>
          {subscriptionStatus?.status === 'expired' && subscriptionStatus.expires_at && (
            <p className="small text-muted mt-3 mb-0">
              Your previous Pro period ended {new Date(subscriptionStatus.expires_at).toLocaleDateString()}. Saved notes and progress remain in your account.
            </p>
          )}
        </section>
      </Tilt3DCard>
    </div>
  );
}
