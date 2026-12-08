import React, { useRef } from 'react';
import {
  motion,
  useMotionTemplate,
  useMotionValue,
  useSpring,
  useTransform,
} from 'framer-motion';

export const springSnappy = {
  type: 'spring',
  stiffness: 340,
  damping: 26,
  mass: 0.75,
};

export const easeArchitectural = [0.22, 1, 0.36, 1];

/**
 * Page transition wrapper using GPU-composited opacity and subtle 3D depth arrival.
 */
export function MotionPage({ children, className = '' }) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 12, scale: 0.994 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -8, scale: 0.996 }}
      transition={{ duration: 0.28, ease: easeArchitectural }}
    >
      {children}
    </motion.div>
  );
}

/**
 * Interactive 3D perspective card with spring-physics tilt and cursor-tracking specular sheen.
 */
export function Tilt3DCard({
  children,
  className = '',
  maxTilt = 6,
  lift = -4,
  spotlight = true,
  onClick,
  style,
}) {
  const cardRef = useRef(null);
  const pointerX = useMotionValue(0.5);
  const pointerY = useMotionValue(0.5);

  const smoothX = useSpring(pointerX, { stiffness: 260, damping: 24 });
  const smoothY = useSpring(pointerY, { stiffness: 260, damping: 24 });

  const rotateX = useTransform(smoothY, [0, 1], [maxTilt, -maxTilt]);
  const rotateY = useTransform(smoothX, [0, 1], [-maxTilt, maxTilt]);

  const spotX = useTransform(smoothX, [0, 1], ['0%', '100%']);
  const spotY = useTransform(smoothY, [0, 1], ['0%', '100%']);
  const spotlightBg = useMotionTemplate`radial-gradient(360px circle at ${spotX} ${spotY}, var(--dl-spotlight), transparent 72%)`;

  const handlePointerMove = (event) => {
    const el = cardRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    pointerX.set((event.clientX - rect.left) / rect.width);
    pointerY.set((event.clientY - rect.top) / rect.height);
  };

  const handlePointerLeave = () => {
    pointerX.set(0.5);
    pointerY.set(0.5);
  };

  return (
    <motion.div
      ref={cardRef}
      className={`tilt-3d-card ${className}`}
      style={{
        transformPerspective: 1000,
        rotateX,
        rotateY,
        ...style,
      }}
      whileHover={{ y: lift }}
      transition={springSnappy}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      onClick={onClick}
    >
      {spotlight && (
        <motion.div
          className="tilt-3d-spotlight"
          style={{ background: spotlightBg }}
          aria-hidden="true"
        />
      )}
      {children}
    </motion.div>
  );
}

/**
 * Staggered reveal container for grid cards and lists.
 */
export function StaggerGrid({ children, className = '', delay = 0.04 }) {
  return (
    <motion.div
      className={className}
      initial="hidden"
      animate="visible"
      variants={{
        hidden: {},
        visible: {
          transition: {
            staggerChildren: delay,
          },
        },
      }}
    >
      {children}
    </motion.div>
  );
}

export function StaggerItem({ children, className = '' }) {
  return (
    <motion.div
      className={className}
      variants={{
        hidden: { opacity: 0, y: 14, scale: 0.98 },
        visible: {
          opacity: 1,
          y: 0,
          scale: 1,
          transition: { duration: 0.34, ease: easeArchitectural },
        },
      }}
    >
      {children}
    </motion.div>
  );
}
