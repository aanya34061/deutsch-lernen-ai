import React from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';

const LEVEL_LABELS = {
  A1: 'Foundational',
  A2: 'Elementary',
  B1: 'Intermediate',
  B2: 'Upper Inter.',
  C1: 'Advanced',
  C2: 'Mastery',
};

export default function Sidebar({ currentLevel, isOpen, onClose, currentUser, subscriptionStatus }) {
  const location = useLocation();
  const isPremium = subscriptionStatus?.is_active;

  const mainNav = [
    { label: 'Dashboard', path: '/', icon: 'bi-grid-1x2-fill' },
    { label: 'Lessons', path: '/lessons', icon: 'bi-journal-bookmark-fill', badge: 'A1–B1' },
    { label: 'Vocabulary', path: '/vocabulary', icon: 'bi-translate' },
    { label: 'My Library', path: '/library', icon: 'bi-folder2-open' },
    { label: 'My Notes', path: '/notes', icon: 'bi-journal-text', premium: true },
    { label: 'Question Bank', path: '/question-bank', icon: 'bi-patch-question', premium: true },
    { label: 'German Levels', path: '/levels', icon: 'bi-bar-chart-steps', badge: 'A1–C2' },
    { label: 'Goethe Exam Prep', path: '/goethe-exam', icon: 'bi-award-fill', badge: 'A1–B1' },
  ];

  const skillNav = [
    { label: 'Lesen · Reading', path: '/lesen', icon: 'bi-file-earmark-text' },
    { label: 'Hören · Listening', path: '/hoeren', icon: 'bi-headphones' },
    { label: 'Schreiben · Writing', path: '/schreiben', icon: 'bi-pencil-square' },
    { label: 'Sprechen · Speaking', path: '/sprechen', icon: 'bi-mic-fill' },
    { label: 'AI Tutor', path: '/tutor', icon: 'bi-cpu-fill', badge: 'RAG', premium: true },
  ];

  const systemNav = [
    { label: 'Premium Access', path: '/subscription', icon: 'bi-gem' },
    { label: 'Progress', path: '/progress', icon: 'bi-graph-up-arrow' },
    { label: 'Settings', path: '/settings', icon: 'bi-sliders' },
  ];

  if (currentUser?.role === 'admin') {
    systemNav.unshift({ label: 'Vocabulary Management', path: '/admin/vocabulary', icon: 'bi-translate' });
    systemNav.unshift({ label: 'Goethe Admin', path: '/admin/goethe', icon: 'bi-journal-check' });
    systemNav.unshift({ label: 'Subscriptions', path: '/admin/subscriptions', icon: 'bi-credit-card-2-front-fill' });
    systemNav.unshift({ label: 'Admin Console', path: '/admin', icon: 'bi-shield-lock-fill' });
  }

  const handleLinkClick = () => {
    if (onClose) onClose();
  };

  const renderNavItem = (item) => {
    const isExact = item.path === '/';
    const isActive = isExact
      ? location.pathname === '/'
      : location.pathname === item.path || location.pathname.startsWith(`${item.path}/`);

    return (
      <NavLink
        key={item.path}
        to={item.path}
        className={`nav-link ${isActive ? 'active' : ''}`}
        end={isExact}
        onClick={handleLinkClick}
      >
        {isActive && (
          <motion.span
            layoutId="sidebar-active-pill"
            className="nav-link-active-bg"
            transition={{ type: 'spring', stiffness: 380, damping: 32 }}
          />
        )}
        <i className={`bi ${item.icon}`} />
        <span className="flex-grow-1 text-truncate">{item.label}</span>
        {item.badge && <span className="sidebar-nav-badge">{item.badge}</span>}
        {item.premium && (
          <i
            className={`bi ${isPremium ? 'bi-patch-check-fill text-info' : 'bi-lock-fill'}`}
            style={{ fontSize: '0.78rem', opacity: isPremium ? 1 : 0.65 }}
            title={isPremium ? 'Premium active' : 'Premium feature'}
          />
        )}
      </NavLink>
    );
  };

  return (
    <>
      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="sidebar-backdrop d-lg-none"
            onClick={onClose}
            aria-hidden="true"
          />
        )}
      </AnimatePresence>

      <aside className={`sidebar ${isOpen ? 'sidebar-open' : ''}`}>
        <Link className="sidebar-brand d-none d-lg-flex" to="/" onClick={handleLinkClick} aria-label="DeutschLernen AI home">
          <span className="brand-cube-mark">DL</span>
          <span className="sidebar-brand-text">
            <strong>DeutschLernen</strong>
            <small>AI · LANGUAGE STUDIO</small>
          </span>
        </Link>

        {/* Mobile Header */}
        <div className="d-flex d-lg-none justify-content-between align-items-center mb-3 pb-2 border-bottom">
          <div className="d-flex align-items-center gap-2">
            <span className="brand-cube-mark" style={{ width: 30, height: 30, fontSize: '0.75rem' }}>DL</span>
            <span className="fw-bold">DeutschLernen AI</span>
          </div>
          <button className="btn btn-sm btn-outline-secondary" onClick={onClose} aria-label="Close sidebar">
            <i className="bi bi-x-lg" />
          </button>
        </div>

        {/* Active CEFR Level Card */}
        <div className="mb-3">
          <div className="level-glass-card">
            <div>
              <span className="level-kicker d-block">Target Level</span>
              <span className="level-value">{currentLevel || 'A1'}</span>
            </div>
            <span className="level-pill-badge">{LEVEL_LABELS[currentLevel || 'A1'] || 'CEFR'}</span>
          </div>
        </div>

        {/* Core Navigation */}
        <div className="nav flex-column mb-3">
          <span className="sidebar-section-label">Workspace</span>
          {mainNav.map(renderNavItem)}
        </div>

        {/* Language Skills Navigation */}
        <div className="nav flex-column mb-3">
          <span className="sidebar-section-label">Competencies</span>
          {skillNav.map(renderNavItem)}
        </div>

        {!isPremium && (
          <Link to="/subscription" className="sidebar-premium-card" onClick={handleLinkClick}>
            <span className="sidebar-premium-icon">
              <i className="bi bi-lightning-charge-fill" />
            </span>
            <span className="flex-grow-1 min-width-0">
              <strong>Upgrade to Pro</strong>
              <small>AI Tutor, Notes &amp; Exam Bank</small>
            </span>
            <i className="bi bi-arrow-up-right text-muted" style={{ fontSize: '0.75rem' }} />
          </Link>
        )}

        {/* System Navigation */}
        <div className="nav flex-column mt-auto pt-3 border-top">
          {systemNav.map(renderNavItem)}
        </div>
      </aside>
    </>
  );
}
