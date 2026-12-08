import React, { lazy, Suspense } from 'react';

const ThreeHeroScene = lazy(() => import('./ThreeHeroScene.jsx'));

export default function LazyThreeHeroScene({ variant = 'dashboard', className = '' }) {
  const fallback = <div className={`three-hero-canvas-wrap ${className}`} aria-hidden="true" />;
  return (
    <Suspense fallback={fallback}>
      <ThreeHeroScene variant={variant} className={className} />
    </Suspense>
  );
}
