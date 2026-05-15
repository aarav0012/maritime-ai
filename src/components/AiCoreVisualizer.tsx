import React, { useRef, useEffect, useCallback } from 'react';

interface AiCoreVisualizerProps {
  state: 'idle' | 'listening' | 'speaking' | 'processing';
  audioLevelRef?: React.MutableRefObject<number>;
  nightMode?: boolean;
}

interface Particle {
  angle: number;
  radius: number;
  speed: number;
  size: number;
  opacity: number;
  orbitTilt: number;
  phase: number;
}

interface Ring {
  radius: number;
  speed: number;
  width: number;
  dashPattern: number;
  opacity: number;
}

export const AiCoreVisualizer: React.FC<AiCoreVisualizerProps> = ({ state, audioLevelRef, nightMode }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationRef = useRef<number>(0);
  const particlesRef = useRef<Particle[]>([]);
  const ringsRef = useRef<Ring[]>([]);
  const smoothedLevelRef = useRef(0);
  const timeRef = useRef(0);

  // Color palette based on mode
  const getColors = useCallback(() => {
    if (nightMode) {
      return {
        primary: [255, 30, 30] as [number, number, number],
        secondary: [255, 80, 40] as [number, number, number],
        accent: [255, 120, 60] as [number, number, number],
        glow: [255, 0, 0] as [number, number, number],
        bg: [5, 0, 0] as [number, number, number],
      };
    }
    switch (state) {
      case 'listening':
        return {
          primary: [239, 68, 68] as [number, number, number],
          secondary: [251, 146, 60] as [number, number, number],
          accent: [239, 68, 68] as [number, number, number],
          glow: [239, 68, 68] as [number, number, number],
          bg: [2, 6, 23] as [number, number, number],
        };
      case 'speaking':
        return {
          primary: [34, 211, 238] as [number, number, number],
          secondary: [56, 189, 248] as [number, number, number],
          accent: [99, 102, 241] as [number, number, number],
          glow: [34, 211, 238] as [number, number, number],
          bg: [2, 6, 23] as [number, number, number],
        };
      case 'processing':
        return {
          primary: [168, 85, 247] as [number, number, number],
          secondary: [139, 92, 246] as [number, number, number],
          accent: [99, 102, 241] as [number, number, number],
          glow: [168, 85, 247] as [number, number, number],
          bg: [2, 6, 23] as [number, number, number],
        };
      default:
        return {
          primary: [59, 130, 246] as [number, number, number],
          secondary: [6, 182, 212] as [number, number, number],
          accent: [99, 102, 241] as [number, number, number],
          glow: [59, 130, 246] as [number, number, number],
          bg: [2, 6, 23] as [number, number, number],
        };
    }
  }, [state, nightMode]);

  // Initialize particles and rings
  useEffect(() => {
    const particles: Particle[] = [];
    for (let i = 0; i < 60; i++) {
      particles.push({
        angle: Math.random() * Math.PI * 2,
        radius: 80 + Math.random() * 120,
        speed: (0.2 + Math.random() * 0.8) * (Math.random() > 0.5 ? 1 : -1),
        size: 1 + Math.random() * 2.5,
        opacity: 0.3 + Math.random() * 0.7,
        orbitTilt: (Math.random() - 0.5) * 1.2,
        phase: Math.random() * Math.PI * 2,
      });
    }
    particlesRef.current = particles;

    const rings: Ring[] = [
      { radius: 90, speed: 0.15, width: 1.5, dashPattern: 8, opacity: 0.4 },
      { radius: 120, speed: -0.1, width: 1, dashPattern: 16, opacity: 0.25 },
      { radius: 155, speed: 0.08, width: 0.8, dashPattern: 32, opacity: 0.15 },
      { radius: 180, speed: -0.05, width: 0.5, dashPattern: 4, opacity: 0.1 },
    ];
    ringsRef.current = rings;
  }, []);

  // Canvas resize
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const handleResize = () => {
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      canvas.width = rect.width * dpr;
      canvas.height = rect.height * dpr;
      const ctx = canvas.getContext('2d');
      if (ctx) ctx.scale(dpr, dpr);
    };

    handleResize();
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  // Animation loop
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const animate = () => {
      const rect = canvas.getBoundingClientRect();
      const w = rect.width;
      const h = rect.height;
      const cx = w / 2;
      const cy = h / 2;

      const dt = 0.016;
      timeRef.current += dt;
      const t = timeRef.current;

      // Smooth audio level
      const rawLevel = audioLevelRef?.current || 0;
      smoothedLevelRef.current += (rawLevel - smoothedLevelRef.current) * 0.15;
      const level = smoothedLevelRef.current;

      const colors = getColors();

      // Clear
      ctx.clearRect(0, 0, w, h);

      // Background radial gradient
      const bgGrad = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(w, h) * 0.6);
      bgGrad.addColorStop(0, `rgba(${colors.bg[0] + 15}, ${colors.bg[1] + 8}, ${colors.bg[2] + 20}, 1)`);
      bgGrad.addColorStop(1, `rgba(${colors.bg[0]}, ${colors.bg[1]}, ${colors.bg[2]}, 1)`);
      ctx.fillStyle = bgGrad;
      ctx.fillRect(0, 0, w, h);

      // State-dependent animation parameters
      let coreScale = 1;
      let pulseSpeed = 1;
      let pulseIntensity = 0.15;
      let particleSpeedMult = 1;

      switch (state) {
        case 'listening':
          coreScale = 1.05 + level * 0.3;
          pulseSpeed = 2;
          pulseIntensity = 0.25 + level * 0.4;
          particleSpeedMult = 1.5;
          break;
        case 'speaking':
          coreScale = 1.1 + level * 0.5;
          pulseSpeed = 3;
          pulseIntensity = 0.3 + level * 0.6;
          particleSpeedMult = 2;
          break;
        case 'processing':
          coreScale = 1 + Math.sin(t * 4) * 0.1;
          pulseSpeed = 4;
          pulseIntensity = 0.35;
          particleSpeedMult = 2.5;
          break;
        default:
          coreScale = 1 + Math.sin(t * 0.8) * 0.03;
          pulseSpeed = 0.8;
          pulseIntensity = 0.12;
          particleSpeedMult = 0.5;
      }

      // === OUTER GLOW ===
      const outerGlowSize = 200 * coreScale;
      const outerGrad = ctx.createRadialGradient(cx, cy, 0, cx, cy, outerGlowSize);
      outerGrad.addColorStop(0, `rgba(${colors.glow[0]}, ${colors.glow[1]}, ${colors.glow[2]}, ${0.08 + pulseIntensity * 0.1})`);
      outerGrad.addColorStop(0.5, `rgba(${colors.glow[0]}, ${colors.glow[1]}, ${colors.glow[2]}, ${0.02})`);
      outerGrad.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = outerGrad;
      ctx.fillRect(0, 0, w, h);

      // === SCANNING RINGS ===
      ringsRef.current.forEach((ring) => {
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(t * ring.speed);

        const ringPulse = 1 + Math.sin(t * pulseSpeed + ring.radius * 0.01) * pulseIntensity * 0.3;
        const r = ring.radius * ringPulse;

        ctx.beginPath();
        ctx.strokeStyle = `rgba(${colors.primary[0]}, ${colors.primary[1]}, ${colors.primary[2]}, ${ring.opacity * (0.8 + Math.sin(t * 1.5) * 0.2)})`;
        ctx.lineWidth = ring.width;
        ctx.setLineDash([ring.dashPattern, ring.dashPattern * 2]);

        ctx.arc(0, 0, r, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.restore();
      });

      // === HEX GRID OVERLAY (subtle) ===
      if (state !== 'idle') {
        ctx.save();
        ctx.translate(cx, cy);
        const hexRadius = 160 * coreScale;
        const hexCount = 6;
        ctx.rotate(t * 0.05);
        for (let i = 0; i < hexCount; i++) {
          const angle = (i / hexCount) * Math.PI * 2;
          const nextAngle = ((i + 1) / hexCount) * Math.PI * 2;
          ctx.beginPath();
          ctx.moveTo(Math.cos(angle) * hexRadius, Math.sin(angle) * hexRadius);
          ctx.lineTo(Math.cos(nextAngle) * hexRadius, Math.sin(nextAngle) * hexRadius);
          ctx.strokeStyle = `rgba(${colors.accent[0]}, ${colors.accent[1]}, ${colors.accent[2]}, ${0.08 + Math.sin(t * 2 + i) * 0.04})`;
          ctx.lineWidth = 0.5;
          ctx.stroke();
        }
        ctx.restore();
      }

      // === ORBITING PARTICLES ===
      particlesRef.current.forEach((p) => {
        p.angle += p.speed * dt * particleSpeedMult;

        const pulsedRadius = p.radius + Math.sin(t * pulseSpeed + p.phase) * 10 * pulseIntensity;
        const x3d = Math.cos(p.angle) * pulsedRadius;
        const y3d = Math.sin(p.angle) * pulsedRadius * Math.cos(p.orbitTilt);
        const z = Math.sin(p.angle) * pulsedRadius * Math.sin(p.orbitTilt);

        // Fake 3D depth
        const depth = (z + pulsedRadius) / (pulsedRadius * 2);
        const screenX = cx + x3d;
        const screenY = cy + y3d;
        const depthScale = 0.4 + depth * 0.6;

        const pSize = p.size * depthScale * (1 + level * 2);
        const pOpacity = p.opacity * depthScale * (0.5 + Math.sin(t * 2 + p.phase) * 0.3);

        // Particle glow
        const pGrad = ctx.createRadialGradient(screenX, screenY, 0, screenX, screenY, pSize * 3);
        pGrad.addColorStop(0, `rgba(${colors.primary[0]}, ${colors.primary[1]}, ${colors.primary[2]}, ${pOpacity})`);
        pGrad.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = pGrad;
        ctx.fillRect(screenX - pSize * 3, screenY - pSize * 3, pSize * 6, pSize * 6);

        // Particle core
        ctx.beginPath();
        ctx.arc(screenX, screenY, pSize, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${colors.primary[0]}, ${colors.primary[1]}, ${colors.primary[2]}, ${pOpacity * 1.5})`;
        ctx.fill();
      });

      // === CORE ORB ===
      const coreRadius = 45 * coreScale;

      // Core glow layers
      for (let i = 3; i >= 0; i--) {
        const glowR = coreRadius + i * 20 + Math.sin(t * pulseSpeed) * 8 * pulseIntensity;
        const glowGrad = ctx.createRadialGradient(cx, cy, coreRadius * 0.5, cx, cy, glowR);
        glowGrad.addColorStop(0, `rgba(${colors.primary[0]}, ${colors.primary[1]}, ${colors.primary[2]}, ${0.15 - i * 0.03})`);
        glowGrad.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = glowGrad;
        ctx.beginPath();
        ctx.arc(cx, cy, glowR, 0, Math.PI * 2);
        ctx.fill();
      }

      // Core inner gradient
      const coreGrad = ctx.createRadialGradient(cx - coreRadius * 0.2, cy - coreRadius * 0.3, 0, cx, cy, coreRadius);
      coreGrad.addColorStop(0, `rgba(${Math.min(255, colors.primary[0] + 100)}, ${Math.min(255, colors.primary[1] + 100)}, ${Math.min(255, colors.primary[2] + 120)}, 0.95)`);
      coreGrad.addColorStop(0.4, `rgba(${colors.primary[0]}, ${colors.primary[1]}, ${colors.primary[2]}, 0.85)`);
      coreGrad.addColorStop(0.8, `rgba(${colors.secondary[0]}, ${colors.secondary[1]}, ${colors.secondary[2]}, 0.7)`);
      coreGrad.addColorStop(1, `rgba(${colors.accent[0]}, ${colors.accent[1]}, ${colors.accent[2]}, 0.3)`);

      ctx.beginPath();
      ctx.arc(cx, cy, coreRadius, 0, Math.PI * 2);
      ctx.fillStyle = coreGrad;
      ctx.fill();

      // Core highlight
      const highlightGrad = ctx.createRadialGradient(cx - coreRadius * 0.25, cy - coreRadius * 0.25, 0, cx, cy, coreRadius * 0.8);
      highlightGrad.addColorStop(0, 'rgba(255,255,255,0.3)');
      highlightGrad.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = highlightGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, coreRadius, 0, Math.PI * 2);
      ctx.fill();

      // === WAVEFORM RING (when speaking) ===
      if (state === 'speaking' || state === 'listening') {
        ctx.save();
        ctx.translate(cx, cy);
        const waveRadius = coreRadius + 30;
        const segments = 128;
        ctx.beginPath();
        for (let i = 0; i <= segments; i++) {
          const angle = (i / segments) * Math.PI * 2;
          const wave = Math.sin(angle * 8 + t * 6) * level * 25 +
                       Math.sin(angle * 12 - t * 4) * level * 10 +
                       Math.sin(angle * 3 + t * 2) * 3;
          const r = waveRadius + wave;
          const x = Math.cos(angle) * r;
          const y = Math.sin(angle) * r;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.strokeStyle = `rgba(${colors.primary[0]}, ${colors.primary[1]}, ${colors.primary[2]}, ${0.4 + level * 0.5})`;
        ctx.lineWidth = 1.5;
        ctx.stroke();
        ctx.restore();
      }

      // === DATA STREAM LINES ===
      if (state === 'processing') {
        ctx.save();
        ctx.translate(cx, cy);
        for (let i = 0; i < 8; i++) {
          const angle = (i / 8) * Math.PI * 2 + t * 0.3;
          const startR = coreRadius + 20;
          const endR = 160 + Math.sin(t * 3 + i) * 30;
          const progress = ((t * 2 + i * 0.5) % 1);

          const lineGrad = ctx.createLinearGradient(
            Math.cos(angle) * startR, Math.sin(angle) * startR,
            Math.cos(angle) * endR, Math.sin(angle) * endR
          );
          lineGrad.addColorStop(Math.max(0, progress - 0.3), 'rgba(0,0,0,0)');
          lineGrad.addColorStop(progress, `rgba(${colors.primary[0]}, ${colors.primary[1]}, ${colors.primary[2]}, 0.6)`);
          lineGrad.addColorStop(Math.min(1, progress + 0.1), 'rgba(0,0,0,0)');

          ctx.beginPath();
          ctx.moveTo(Math.cos(angle) * startR, Math.sin(angle) * startR);
          ctx.lineTo(Math.cos(angle) * endR, Math.sin(angle) * endR);
          ctx.strokeStyle = lineGrad;
          ctx.lineWidth = 1;
          ctx.stroke();
        }
        ctx.restore();
      }

      // === STATUS LABEL (inside canvas at bottom) ===
      const statusText = `NEURAL CORE: ${state.toUpperCase()}`;
      ctx.save();
      ctx.font = '600 10px "JetBrains Mono", "SF Mono", "Fira Code", monospace';
      ctx.letterSpacing = '4px';
      ctx.textAlign = 'center';
      ctx.fillStyle = `rgba(${colors.primary[0]}, ${colors.primary[1]}, ${colors.primary[2]}, 0.7)`;
      ctx.shadowColor = `rgba(${colors.glow[0]}, ${colors.glow[1]}, ${colors.glow[2]}, 0.5)`;
      ctx.shadowBlur = 10;
      ctx.fillText(statusText, cx, cy + 130);
      ctx.restore();

      animationRef.current = requestAnimationFrame(animate);
    };

    animationRef.current = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(animationRef.current);
  }, [state, nightMode, getColors, audioLevelRef]);

  return (
    <div className={`w-full h-full relative overflow-hidden transition-colors duration-500 ${nightMode ? 'bg-[#050000]' : 'bg-slate-950'}`}>
      <div className={`absolute inset-0 z-10 pointer-events-none ${nightMode ? 'bg-[radial-gradient(circle_at_center,transparent_0%,rgba(20,0,0,0.8)_100%)]' : 'bg-[radial-gradient(circle_at_center,transparent_0%,rgba(2,6,23,0.8)_100%)]'}`}></div>
      <canvas
        ref={canvasRef}
        className="w-full h-full"
        style={{ display: 'block' }}
      />
    </div>
  );
};
