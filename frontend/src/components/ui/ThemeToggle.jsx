import React from 'react';
import { motion } from 'framer-motion';
import { useTheme } from '../../context/ThemeContext';

/**
 * Animated segmented Light/Dark theme switcher powered by Framer Motion layoutId.
 */
export default function ThemeToggle({ compact = false }) {
  const { theme, setTheme } = useTheme();

  const options = [
    { id: 'light', label: 'Light', icon: 'bi-sun-fill' },
    { id: 'dark', label: 'Dark', icon: 'bi-moon-stars-fill' },
  ];

  return (
    <div
      className="theme-toggle-pill"
      role="group"
      aria-label="Color theme"
    >
      {options.map((opt) => {
        const active = theme === opt.id;
        return (
          <button
            key={opt.id}
            type="button"
            className={`theme-toggle-btn ${active ? 'active' : ''}`}
            onClick={() => setTheme(opt.id)}
            aria-pressed={active}
            title={`Switch to ${opt.label} theme`}
          >
            {active && (
              <motion.span
                layoutId="theme-toggle-indicator"
                className="theme-toggle-indicator"
                transition={{ type: 'spring', stiffness: 420, damping: 32 }}
              />
            )}
            <i className={`bi ${opt.icon}`} />
            {!compact && <span className="d-none d-sm-inline">{opt.label}</span>}
          </button>
        );
      })}
    </div>
  );
}
