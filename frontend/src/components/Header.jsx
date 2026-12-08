import React from 'react';
import { motion } from 'framer-motion';
import LevelSelector from './LevelSelector';
import ThemeToggle from './ui/ThemeToggle';

export default function Header({
  currentLevel,
  onLevelChange,
  healthStatus,
  onRefresh,
  loading,
  onToggleMobileSidebar,
  onLogout,
}) {
  const isMongoConnected = healthStatus?.database?.status === 'connected';

  return (
    <header className="navbar navbar-expand app-header">
      <div className="container-fluid p-0 d-flex align-items-center gap-2">
        {/* Mobile Hamburger Toggle */}
        <button
          className="btn btn-outline-secondary btn-sm d-lg-none"
          onClick={onToggleMobileSidebar}
          aria-label="Toggle navigation menu"
          title="Open Menu"
        >
          <i className="bi bi-list fs-5" />
        </button>

        {/* Brand */}
        <span className="app-header-brand mb-0">
          <span className="app-header-mark">DL</span>
          <span className="d-none d-sm-flex flex-column">
            <strong>DeutschLernen AI</strong>
            <small>CEFR MASTERY WORKSPACE</small>
          </span>
        </span>

        {/* Right Controls */}
        <div className="d-flex align-items-center gap-2 gap-sm-3 ms-auto">
          <ThemeToggle />

          {/* Level Switcher */}
          <LevelSelector
            currentLevel={currentLevel}
            onLevelChange={onLevelChange}
            disabled={loading}
          />

          {/* Database & API Health Status Badge */}
          <div
            className="d-none d-md-flex align-items-center gap-2 px-2 py-1 rounded-pill border"
            style={{
              backgroundColor: isMongoConnected ? 'var(--dl-success-soft)' : 'var(--dl-danger-soft)',
              borderColor: isMongoConnected ? 'rgba(16, 185, 129, 0.28)' : 'rgba(239, 68, 68, 0.28)',
              color: isMongoConnected ? 'var(--dl-success)' : 'var(--dl-danger)',
              fontSize: '0.73rem',
              fontWeight: 600,
            }}
            title={`MongoDB: ${healthStatus?.database?.status || 'offline'}, API: ${healthStatus?.status || 'checking'}`}
          >
            <span className={`pulse-dot ${isMongoConnected ? 'online' : 'offline'}`} />
            <span>{isMongoConnected ? 'System Online' : 'Offline'}</span>
          </div>

          {/* Refresh / Sync Button */}
          <motion.button
            whileTap={{ scale: 0.94 }}
            className="btn btn-sm btn-outline-secondary d-flex align-items-center gap-1"
            onClick={onRefresh}
            disabled={loading}
            title="Refresh dashboard stats from API"
          >
            <i className={`bi bi-arrow-clockwise ${loading ? 'spin' : ''}`} />
            <span className="d-none d-lg-inline">Sync</span>
          </motion.button>

          <motion.button
            whileTap={{ scale: 0.94 }}
            className="btn btn-sm btn-outline-secondary"
            onClick={onLogout}
            title="Log out"
            aria-label="Log out"
          >
            <i className="bi bi-box-arrow-right" />
          </motion.button>
        </div>
      </div>
    </header>
  );
}
