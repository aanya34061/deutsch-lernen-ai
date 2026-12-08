import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { useTheme } from '../../context/ThemeContext';

function drawRoundedRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

function createLinguisticCardTexture({
  kicker,
  title,
  subtitle,
  accent,
  badgeText,
  width = 512,
  height = 320,
}) {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');

  // Card background
  drawRoundedRect(ctx, 8, 8, width - 16, height - 16, 28);
  const grad = ctx.createLinearGradient(0, 0, width, height);
  grad.addColorStop(0, 'rgba(18, 23, 36, 0.94)');
  grad.addColorStop(1, 'rgba(26, 33, 52, 0.9)');
  ctx.fillStyle = grad;
  ctx.fill();

  // Outer hairline border
  ctx.lineWidth = 3;
  ctx.strokeStyle = accent;
  ctx.stroke();

  // Top accent bar
  ctx.save();
  drawRoundedRect(ctx, 8, 8, width - 16, height - 16, 28);
  ctx.clip();
  ctx.fillStyle = accent;
  ctx.fillRect(8, 8, width - 16, 10);
  ctx.restore();

  // Badge pill
  if (badgeText) {
    drawRoundedRect(ctx, 36, 42, 118, 42, 14);
    ctx.fillStyle = `${accent}33`;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = accent;
    ctx.stroke();

    ctx.fillStyle = '#f8fafc';
    ctx.font = '700 22px Inter, system-ui, sans-serif';
    ctx.textBaseline = 'middle';
    ctx.fillText(badgeText, 56, 63);
  }

  // Kicker
  if (kicker) {
    ctx.fillStyle = '#9ca3af';
    ctx.font = '700 18px "JetBrains Mono", monospace';
    ctx.textBaseline = 'top';
    ctx.fillText(kicker.toUpperCase(), badgeText ? 174 : 36, 52);
  }

  // Main German word / title
  ctx.fillStyle = '#ffffff';
  ctx.font = '700 54px Georgia, "Newsreader", serif';
  ctx.textBaseline = 'top';
  ctx.fillText(title, 36, 124);

  // Translation / subtitle
  if (subtitle) {
    ctx.fillStyle = '#cbd5e1';
    ctx.font = '500 24px Inter, system-ui, sans-serif';
    ctx.fillText(subtitle, 36, 206);
  }

  // Subtle corner coordinate / CEFR rule
  ctx.fillStyle = accent;
  ctx.fillRect(36, height - 46, 72, 4);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}

function createGlyphTexture(glyph, accent) {
  const size = 256;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');

  drawRoundedRect(ctx, 12, 12, size - 24, size - 24, 42);
  ctx.fillStyle = 'rgba(17, 22, 34, 0.88)';
  ctx.fill();
  ctx.lineWidth = 3;
  ctx.strokeStyle = accent;
  ctx.stroke();

  ctx.fillStyle = '#f8fafc';
  ctx.font = '700 116px Georgia, "Newsreader", serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(glyph, size / 2, size / 2 + 4);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

/**
 * German-language-specific interactive Three.js 3D WebGL scenes:
 * - dashboard: Floating 3D der/die/das vocabulary slabs, CEFR hub, and German umlauts (ä, ö, ü, ß)
 * - auth: 3D German competency architecture (Lesen, Hören, Schreiben, Sprechen) + umlaut constellation
 * - goethe: 3D Goethe-Zertifikat seal orbited by the 4 exam module plates
 */
export default function ThreeHeroScene({ variant = 'dashboard', className = '' }) {
  const mountRef = useRef(null);
  const { theme } = useTheme();

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return undefined;

    const prefersReducedMotion =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: 'high-performance',
      });
    } catch {
      return undefined;
    }

    const width = container.clientWidth || 640;
    const height = container.clientHeight || 300;

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.setClearColor(0x000000, 0);
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(38, width / height, 0.1, 100);
    camera.position.set(0, 0, variant === 'auth' ? 6.4 : 6.1);

    const ambientLight = new THREE.AmbientLight(0xffffff, 0.95);
    scene.add(ambientLight);

    const keyLight = new THREE.DirectionalLight(0xfde68a, 1.35);
    keyLight.position.set(4, 5, 6);
    scene.add(keyLight);

    const fillLight = new THREE.PointLight(0x4c6ef5, 1.8, 22);
    fillLight.position.set(-4, -2, 5);
    scene.add(fillLight);

    const disposables = [];
    const rootGroup = new THREE.Group();
    const setResponsiveOffset = (w) => {
      if (variant === 'auth') {
        rootGroup.position.set(0.15, 0.05, 0);
        rootGroup.scale.setScalar(w < 540 ? 0.85 : 1.04);
      } else {
        rootGroup.position.set(w < 720 ? 1.15 : 1.95, 0, 0);
        rootGroup.scale.setScalar(w < 720 ? 0.72 : 0.96);
      }
    };
    setResponsiveOffset(width);
    scene.add(rootGroup);

    const makeCardMesh = (spec, pos, rot, size = [2.1, 1.32, 0.06]) => {
      const tex = createLinguisticCardTexture(spec);
      const sideMat = new THREE.MeshStandardMaterial({
        color: spec.accent,
        metalness: 0.45,
        roughness: 0.3,
        transparent: true,
        opacity: 0.85,
      });
      const faceMat = new THREE.MeshBasicMaterial({
        map: tex,
        transparent: true,
      });
      const backMat = new THREE.MeshStandardMaterial({
        color: 0x111827,
        metalness: 0.25,
        roughness: 0.45,
      });
      const geo = new THREE.BoxGeometry(size[0], size[1], size[2]);
      const mesh = new THREE.Mesh(geo, [sideMat, sideMat, sideMat, sideMat, faceMat, backMat]);
      mesh.position.set(...pos);
      mesh.rotation.set(...rot);
      disposables.push(tex, sideMat, faceMat, backMat, geo);
      return mesh;
    };

    const animatedItems = [];

    if (variant === 'dashboard') {
      const cardSpecs = [
        {
          spec: {
            badgeText: 'der',
            kicker: 'Maskulin · A1',
            title: 'der Schritt',
            subtitle: 'step · progress',
            accent: '#4c6ef5',
          },
          pos: [-0.85, 0.62, 0.2],
          rot: [0.08, -0.24, -0.04],
          phase: 0,
        },
        {
          spec: {
            badgeText: 'die',
            kicker: 'Feminin · A2',
            title: 'die Sprache',
            subtitle: 'language · speech',
            accent: '#e14d58',
          },
          pos: [0.92, 0.05, 0.55],
          rot: [-0.04, -0.34, 0.03],
          phase: 1.7,
        },
        {
          spec: {
            badgeText: 'das',
            kicker: 'Neutrum · B1',
            title: 'das Ziel',
            subtitle: 'goal · destination',
            accent: '#10b981',
          },
          pos: [-0.4, -0.78, 0.4],
          rot: [-0.08, -0.18, 0.02],
          phase: 3.1,
        },
      ];

      cardSpecs.forEach(({ spec, pos, rot, phase }) => {
        const mesh = makeCardMesh(spec, pos, rot, [2.05, 1.28, 0.06]);
        rootGroup.add(mesh);
        animatedItems.push({ mesh, basePos: [...pos], baseRot: [...rot], phase, amp: 0.08 });
      });
    } else if (variant === 'goethe') {
      // Central Goethe Seal
      const sealMesh = makeCardMesh(
        {
          badgeText: 'A1–B1',
          kicker: 'Goethe-Format',
          title: 'Zertifikat',
          subtitle: '4-Module Mock Exam',
          accent: '#e5a93c',
        },
        [0.1, 0.05, 0.45],
        [0.02, -0.24, 0],
        [2.25, 1.4, 0.07]
      );
      rootGroup.add(sealMesh);
      animatedItems.push({ mesh: sealMesh, basePos: [0.1, 0.05, 0.45], baseRot: [0.02, -0.24, 0], phase: 0, amp: 0.06 });

      const modules = [
        { kicker: 'Modul 1', title: 'Lesen', subtitle: 'Reading', accent: '#4c6ef5', pos: [-1.35, 0.85, -0.2], rot: [0.08, 0.12, -0.03], phase: 0.8 },
        { kicker: 'Modul 2', title: 'Hören', subtitle: 'Listening', accent: '#38bdf8', pos: [1.45, 0.72, -0.15], rot: [0.06, -0.38, 0.03], phase: 1.9 },
        { kicker: 'Modul 3', title: 'Schreiben', subtitle: 'Writing', accent: '#10b981', pos: [-1.2, -0.82, 0.05], rot: [-0.06, 0.14, 0.03], phase: 2.8 },
        { kicker: 'Modul 4', title: 'Sprechen', subtitle: 'Speaking', accent: '#e14d58', pos: [1.35, -0.78, 0.1], rot: [-0.05, -0.35, -0.02], phase: 3.9 },
      ];
      modules.forEach((m) => {
        const mesh = makeCardMesh(m, m.pos, m.rot, [1.52, 0.96, 0.05]);
        rootGroup.add(mesh);
        animatedItems.push({ mesh, basePos: [...m.pos], baseRot: [...m.rot], phase: m.phase, amp: 0.07 });
      });
    } else {
      // Auth 3D German Language Studio Stack
      const authCards = [
        {
          badgeText: 'CEFR',
          kicker: 'A1 → C2 Path',
          title: 'Wortschatz',
          subtitle: 'der · die · das Mastery',
          accent: '#e5a93c',
          pos: [0.0, 0.78, 0.3],
          rot: [0.06, -0.2, -0.02],
          phase: 0.2,
        },
        {
          badgeText: 'RAG AI',
          kicker: 'Contextual Tutor',
          title: 'Grammatik',
          subtitle: 'Satzbau & Fälle',
          accent: '#4c6ef5',
          pos: [-0.75, -0.15, 0.55],
          rot: [0.02, 0.18, 0.02],
          phase: 1.8,
        },
        {
          badgeText: 'GOETHE',
          kicker: '4 Competencies',
          title: 'Sprechen',
          subtitle: 'Lesen · Hören · Schreiben',
          accent: '#e14d58',
          pos: [0.85, -0.72, 0.15],
          rot: [-0.05, -0.26, -0.02],
          phase: 3.2,
        },
      ];
      authCards.forEach((c) => {
        const mesh = makeCardMesh(c, c.pos, c.rot, [2.15, 1.32, 0.06]);
        rootGroup.add(mesh);
        animatedItems.push({ mesh, basePos: [...c.pos], baseRot: [...c.rot], phase: c.phase, amp: 0.08 });
      });
    }

    // Floating German Special Characters (ä, ö, ü, ß)
    const glyphs = [
      { char: 'ä', accent: '#4c6ef5', pos: [-2.0, -0.1, -0.7], phase: 0.5 },
      { char: 'ö', accent: '#e14d58', pos: [1.85, 1.05, -0.8], phase: 1.4 },
      { char: 'ü', accent: '#10b981', pos: [1.95, -1.05, -0.5], phase: 2.5 },
      { char: 'ß', accent: '#e5a93c', pos: [-1.55, 1.15, -0.9], phase: 3.7 },
    ];

    glyphs.forEach((g) => {
      const tex = createGlyphTexture(g.char, g.accent);
      const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.9 });
      const geo = new THREE.PlaneGeometry(0.56, 0.56);
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(...g.pos);
      rootGroup.add(mesh);
      disposables.push(tex, mat, geo);
      animatedItems.push({
        mesh,
        basePos: [...g.pos],
        baseRot: [0, 0, 0],
        phase: g.phase,
        amp: 0.1,
        isGlyph: true,
      });
    });

    // Architectural subtle grid/constellation dots
    const dotCount = 80;
    const dotGeo = new THREE.BufferGeometry();
    const dotPos = new Float32Array(dotCount * 3);
    for (let i = 0; i < dotCount; i += 1) {
      dotPos[i * 3] = (Math.random() - 0.5) * 10;
      dotPos[i * 3 + 1] = (Math.random() - 0.5) * 5.5;
      dotPos[i * 3 + 2] = (Math.random() - 0.5) * 3 - 1.5;
    }
    dotGeo.setAttribute('position', new THREE.BufferAttribute(dotPos, 3));
    const dotMat = new THREE.PointsMaterial({
      color: theme === 'dark' ? 0xe5a93c : 0x94a3b8,
      size: 0.032,
      transparent: true,
      opacity: 0.42,
    });
    const dots = new THREE.Points(dotGeo, dotMat);
    scene.add(dots);
    disposables.push(dotGeo, dotMat);

    const targetPointer = { x: 0, y: 0 };
    const currentPointer = { x: 0, y: 0 };

    const onPointerMove = (event) => {
      const rect = container.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      targetPointer.x = ((event.clientX - rect.left) / rect.width - 0.5) * 2;
      targetPointer.y = ((event.clientY - rect.top) / rect.height - 0.5) * 2;
    };

    const onPointerLeave = () => {
      targetPointer.x = 0;
      targetPointer.y = 0;
    };

    container.addEventListener('pointermove', onPointerMove, { passive: true });
    container.addEventListener('pointerleave', onPointerLeave, { passive: true });

    const resizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const w = entry.contentRect.width;
        const h = entry.contentRect.height;
        if (w > 0 && h > 0) {
          camera.aspect = w / h;
          camera.updateProjectionMatrix();
          renderer.setSize(w, h);
          setResponsiveOffset(w);
        }
      }
    });
    resizeObserver.observe(container);

    const clock = new THREE.Clock();
    let frameId = 0;

    const animate = () => {
      const t = clock.getElapsedTime();

      currentPointer.x += (targetPointer.x - currentPointer.x) * 0.06;
      currentPointer.y += (targetPointer.y - currentPointer.y) * 0.06;

      rootGroup.rotation.y = currentPointer.x * 0.22;
      rootGroup.rotation.x = -currentPointer.y * 0.14;

      animatedItems.forEach((item) => {
        item.mesh.position.y = item.basePos[1] + Math.sin(t * 1.15 + item.phase) * item.amp;
        item.mesh.position.x = item.basePos[0] + Math.cos(t * 0.75 + item.phase) * (item.amp * 0.35);
        if (item.isGlyph) {
          item.mesh.rotation.y = Math.sin(t * 0.9 + item.phase) * 0.25;
          item.mesh.rotation.z = Math.cos(t * 0.7 + item.phase) * 0.08;
        } else {
          item.mesh.rotation.y = item.baseRot[1] + Math.sin(t * 0.65 + item.phase) * 0.08;
          item.mesh.rotation.x = item.baseRot[0] + Math.cos(t * 0.55 + item.phase) * 0.04;
        }
      });

      dots.rotation.y = t * 0.02 + currentPointer.x * 0.05;

      renderer.render(scene, camera);
      frameId = window.requestAnimationFrame(animate);
    };

    if (prefersReducedMotion) {
      renderer.render(scene, camera);
    } else {
      frameId = window.requestAnimationFrame(animate);
    }

    return () => {
      if (frameId) window.cancelAnimationFrame(frameId);
      resizeObserver.disconnect();
      container.removeEventListener('pointermove', onPointerMove);
      container.removeEventListener('pointerleave', onPointerLeave);
      disposables.forEach((item) => item.dispose());
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [variant, theme]);

  return <div ref={mountRef} className={`three-hero-canvas-wrap ${className}`} aria-hidden="true" />;
}
