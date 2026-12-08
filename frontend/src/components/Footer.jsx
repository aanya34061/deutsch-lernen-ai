import React from 'react';

export default function Footer() {
  return (
    <footer className="app-footer py-3 px-4 text-center small mt-auto">
      <div className="container-fluid d-flex flex-column flex-sm-row justify-content-between align-items-center gap-2">
        <span>
          <strong>DeutschLernen AI</strong> · Structured CEFR German Mastery Platform
        </span>
        <span>
          Practice analytics assist self-study and do not represent official CEFR certification.
        </span>
      </div>
    </footer>
  );
}
