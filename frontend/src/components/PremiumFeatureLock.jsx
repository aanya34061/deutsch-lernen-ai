import React from 'react';
import { Link } from 'react-router-dom';

const DETAILS = {
  tutor: {
    title: 'Learn German with your personal AI tutor',
    text: 'Learn German with your personal AI-powered language tutor. Get instant answers to your grammar questions, understand difficult concepts, practise German conversations, and receive personalised explanations based on your learning level.',
    icon: 'bi-robot',
  },
  notes: {
    title: 'Keep your German study notes together',
    text: 'Build your personal German-learning library. Save important grammar rules, vocabulary, explanations, and study notes in one organised place. Keep your learning material accessible whenever you need to revise.',
    icon: 'bi-journal-text',
  },
  questions: {
    title: 'Practise with your question bank',
    text: 'Strengthen your German skills with a dedicated question bank. Practise different types of questions, test your understanding, identify weak areas, and revise important concepts across A1, A2, and B1.',
    icon: 'bi-patch-question',
  },
};

export default function PremiumFeatureLock({ feature = 'tutor', subscriptionStatus = null }) {
  const detail = DETAILS[feature] || DETAILS.tutor;
  return (
    <div className="premium-lock-wrap">
      <section className="premium-lock-card">
        <div className="premium-lock-icon"><i className={`bi ${detail.icon}`} /></div>
        <span className="badge rounded-pill text-bg-warning-subtle border border-warning-subtle text-warning-emphasis mb-3">PREMIUM FEATURE</span>
        <h1 className="h3 fw-bold">{detail.title}</h1>
        <p className="text-muted mx-auto">{detail.text}</p>
        <div className="d-flex flex-wrap justify-content-center gap-2 mt-4">
          <Link className="btn btn-primary btn-lg" to="/subscription">Upgrade to Premium <i className="bi bi-arrow-right ms-1" /></Link>
          <Link className="btn btn-outline-secondary btn-lg" to="/">Back to learning</Link>
        </div>
        {subscriptionStatus?.status === 'expired' && subscriptionStatus.expires_at && <p className="small text-muted mt-3 mb-0">Your previous Premium period ended {new Date(subscriptionStatus.expires_at).toLocaleDateString()}. Saved notes and progress remain in your account.</p>}
      </section>
    </div>
  );
}
