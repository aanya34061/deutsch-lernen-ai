import React from 'react';
import { motion } from 'framer-motion';

export default function LoadingState({ message = 'Loading workspace…', size = 'md' }) {
  const spinnerSize = size === 'sm' ? 22 : 36;
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      className="text-center py-5 d-flex flex-column align-items-center justify-content-center"
    >
      <motion.div
        animate={{ rotate: 360 }}
        transition={{ duration: 1.1, repeat: Infinity, ease: 'linear' }}
        style={{
          width: spinnerSize,
          height: spinnerSize,
          borderRadius: '50%',
          border: '3px solid var(--dl-accent-soft)',
          borderTopColor: 'var(--dl-accent)',
        }}
        role="status"
      >
        <span className="visually-hidden">Loading...</span>
      </motion.div>
      <p className="mt-3 text-muted small fw-medium mb-0">{message}</p>
    </motion.div>
  );
}
