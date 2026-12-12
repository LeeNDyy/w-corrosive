// High-performance 60 FPS canvas renderers for the architectural cutaway pipe,
// scroll-driven progressive steel corrosion, and GPU-friendly oil blowout + cached "W" confetti sprites.

export function makeRand(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

export function syncCanvasSize(canvas, maxDpr = 1) {
  if (!canvas) return false;
  const dpr = Math.min(window.devicePixelRatio || 1, maxDpr);
  const w = Math.max(1, Math.round(canvas.clientWidth * dpr));
  const h = Math.max(1, Math.round(canvas.clientHeight * dpr));
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
    return true;
  }
  return false;
}

export function solveIK(sx, sy, tx, ty, l1, l2, bendDir) {
  const dx = tx - sx;
  const dy = ty - sy;
  const dist = Math.max(0.001, Math.min(l1 + l2 - 0.5, Math.hypot(dx, dy)));
  const cosA = Math.max(-1, Math.min(1, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)));
  const baseAngle = Math.atan2(dy, dx);
  const elbowAngle = baseAngle + bendDir * Math.acos(cosA);
  return {
    ex: sx + Math.cos(elbowAngle) * l1,
    ey: sy + Math.sin(elbowAngle) * l1,
  };
}

// ============================================================
// 1. VIEWPORT-CLIPPED VISCOUS CRUDE OIL FLOW & SUCKER ROD (60 FPS CACHED SPRITES)
//    Features Poiseuille-like laminar speed (faster core, slower sticky wall film),
//    glossy obsidian/amber oil shear ribbons, rising associated-gas bubbles,
//    and sucker rod couplings with wet oil meniscus rings.
// ============================================================
function buildOilSprites() {
  const makeRadialSprite = (w, h, stops) => {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    const g = c.getContext('2d');
    if (!g) return c;
    g.save();
    g.scale(1, h / w);
    const r = w * 0.5;
    const grad = g.createRadialGradient(r * 0.88, r * 0.72, 0.5, r, r, r);
    for (const [stop, color] of stops) grad.addColorStop(stop, color);
    g.fillStyle = grad;
    g.fillRect(0, 0, w, w);
    g.restore();
    return c;
  };

  // Unified glossy pitch-black crude sheen (same homogeneous crude on both sides of the sucker rod)
  const coolSheen = makeRadialSprite(36, 128, [
    [0.0, 'rgba(132, 134, 130, 0.42)'],
    [0.24, 'rgba(62, 64, 62, 0.28)'],
    [0.58, 'rgba(20, 21, 20, 0.14)'],
    [1.0, 'rgba(5, 6, 6, 0)'],
  ]);

  // Subtle secondary wet-oil highlight (matching dark obsidian tone, zero two-fluid split)
  const amberSheen = makeRadialSprite(36, 128, [
    [0.0, 'rgba(116, 114, 108, 0.36)'],
    [0.28, 'rgba(54, 54, 52, 0.24)'],
    [0.62, 'rgba(18, 19, 18, 0.12)'],
    [1.0, 'rgba(5, 6, 6, 0)'],
  ]);

  // Heavy dark crude bolus (gives thick viscous depth & contrast against highlights)
  const darkBolus = makeRadialSprite(44, 136, [
    [0.0, 'rgba(3, 4, 5, 0.90)'],
    [0.55, 'rgba(5, 6, 7, 0.58)'],
    [1.0, 'rgba(5, 6, 7, 0)'],
  ]);

  // Subtle dark-oil gas micro-bubble (unified metallic-obsidian tone)
  const bubble = document.createElement('canvas');
  bubble.width = 20;
  bubble.height = 20;
  const bg = bubble.getContext('2d');
  if (bg) {
    const bGrad = bg.createRadialGradient(7, 6.5, 1, 10, 10, 8.5);
    bGrad.addColorStop(0.0, 'rgba(196, 198, 194, 0.72)');
    bGrad.addColorStop(0.32, 'rgba(98, 100, 98, 0.28)');
    bGrad.addColorStop(0.76, 'rgba(16, 17, 17, 0.58)');
    bGrad.addColorStop(1.0, 'rgba(10, 11, 11, 0)');
    bg.fillStyle = bGrad;
    bg.beginPath();
    bg.arc(10, 10, 8.5, 0, Math.PI * 2);
    bg.fill();
    bg.strokeStyle = 'rgba(182, 184, 180, 0.45)';
    bg.lineWidth = 1;
    bg.beginPath();
    bg.arc(10, 10, 6.4, -2.3, -0.7);
    bg.stroke();
  }

  return { coolSheen, amberSheen, darkBolus, bubble };
}

export function createOilFlowRenderer() {
  const rand = makeRand(3089);
  const sprites = typeof document !== 'undefined' ? buildOilSprites() : null;

  // Core laminar lobes (fast) + boundary shear lobes (slower sticky oil on steel walls)
  const oilLobes = Array.from({ length: 16 }, (_, i) => {
    const isWall = i % 3 === 0;
    const sideSign = i % 2 === 0 ? -1 : 1;
    return {
      offset: i / 16 + (rand() - 0.5) * 0.03,
      xNorm: isWall ? 0.5 + sideSign * (0.34 + rand() * 0.09) : 0.5 + sideSign * (0.14 + rand() * 0.16),
      wFrac: isWall ? 0.24 + rand() * 0.10 : 0.32 + rand() * 0.16,
      len: isWall ? 52 + rand() * 38 : 66 + rand() * 52,
      kind: i % 5 === 0 ? 'dark' : sideSign > 0 ? 'amber' : 'cool',
      speedMul: isWall ? 0.52 : 1.0 + rand() * 0.18,
      alpha: isWall ? 0.58 : 0.48 + rand() * 0.30,
      phase: rand() * Math.PI * 2,
    };
  });

  // Rising associated-gas micro-bubbles (buoyant: rise faster than crude with gentle wobble)
  const gasBubbles = Array.from({ length: 14 }, (_, i) => ({
    offset: i / 14 + rand() * 0.05,
    xNorm: (i % 2 === 0 ? 0.25 : 0.75) + (rand() - 0.5) * 0.16,
    size: 4 + rand() * 5.5,
    speedMul: 1.38 + rand() * 0.34,
    wobbleAmp: 2.2 + rand() * 3.2,
    wobbleFreq: 2.2 + rand() * 2.4,
    phase: rand() * Math.PI * 2,
  }));

  let coreScroll = 0;
  let wallScroll = 0;
  let bubbleScroll = 0;
  let clock = 0;
  let cachedW = 0;
  let cachedBaseGrad = null;
  let cachedRodGrad = null;
  let cachedRodX = 0;
  let cachedRodW = 0;

  return function renderCutawayOil(canvas, dt, upstrokeVelocity, rodTravelNorm, visTop, visBottom) {
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const w = canvas.width;
    const h = canvas.height;
    if (!w || !h) return;

    const y0 = Math.max(0, Math.floor(visTop));
    const y1 = Math.min(h, Math.ceil(visBottom));
    if (y1 <= y0) return;

    if (w !== cachedW || !cachedBaseGrad) {
      cachedW = w;
      cachedBaseGrad = ctx.createLinearGradient(0, 0, w, 0);
      cachedBaseGrad.addColorStop(0.0, '#050606');
      cachedBaseGrad.addColorStop(0.22, '#0f1010');
      cachedBaseGrad.addColorStop(0.50, '#060707');
      cachedBaseGrad.addColorStop(0.78, '#0f1010');
      cachedBaseGrad.addColorStop(1.0, '#050606');

      cachedRodW = Math.max(3, w * 0.14);
      cachedRodX = (w - cachedRodW) * 0.5;
      cachedRodGrad = ctx.createLinearGradient(cachedRodX, 0, cachedRodX + cachedRodW, 0);
      cachedRodGrad.addColorStop(0.0, '#181a18');
      cachedRodGrad.addColorStop(0.32, '#969c95');
      cachedRodGrad.addColorStop(0.62, '#2d302b');
      cachedRodGrad.addColorStop(0.88, '#b9935f');
      cachedRodGrad.addColorStop(1.0, '#3a3024');
    }

    clock += dt;
    const upPulse = Math.max(0, upstrokeVelocity);
    const coreSpeed = 36 + upPulse * 146;
    const cycleH = 280;
    coreScroll = (coreScroll + dt * coreSpeed) % cycleH;
    wallScroll = (wallScroll + dt * coreSpeed * 0.50) % cycleH;
    bubbleScroll = (bubbleScroll + dt * (coreSpeed * 1.32 + 16)) % cycleH;

    // 1. Rich obsidian base fill for visible viewport slice only
    ctx.fillStyle = cachedBaseGrad;
    ctx.fillRect(0, y0, w, y1 - y0);

    // 2. Glossy viscous oil lobes (core + sticky boundary wall film) via cached sprites
    if (sprites) {
      const stretch = 1.0 + upPulse * 0.34;
      for (let i = 0; i < oilLobes.length; i += 1) {
        const lobe = oilLobes[i];
        const scrollRef = lobe.speedMul < 0.7 ? wallScroll : coreScroll;
        const firstRep = Math.floor((y0 + scrollRef - 110) / cycleH);
        const lastRep = Math.ceil((y1 + scrollRef + 110) / cycleH);
        const img =
          lobe.kind === 'dark'
            ? sprites.darkBolus
            : lobe.kind === 'amber'
              ? sprites.amberSheen
              : sprites.coolSheen;
        const dw = Math.max(8, w * lobe.wFrac);
        const dh = lobe.len * stretch;
        const sway = Math.sin(clock * 1.4 + lobe.phase) * w * 0.028;
        const cx = w * lobe.xNorm + sway;

        ctx.globalAlpha = lobe.alpha * (0.72 + upPulse * 0.38);
        for (let r = firstRep; r <= lastRep; r += 1) {
          const py = r * cycleH - scrollRef + lobe.offset * cycleH;
          if (py < y0 - dh || py > y1 + dh) continue;
          ctx.drawImage(img, cx - dw * 0.5, py - dh * 0.5, dw, dh);
        }
      }

      // 3. Soft hydrodynamic pressure-wave sheen sweeping up on upstroke
      const waveCycle = 148;
      const waveOffset = (cycleH - ((coreScroll * 1.35) % cycleH)) % waveCycle;
      const firstWave = Math.floor((y0 - waveOffset - 40) / waveCycle) * waveCycle + waveOffset;
      ctx.globalAlpha = 0.16 + upPulse * 0.24;
      for (let wy = firstWave; wy < y1 + 40; wy += waveCycle) {
        ctx.drawImage(sprites.amberSheen, w * 0.08, wy - 24, w * 0.84, 48);
      }

      // 4. Rising associated-gas micro-bubbles
      ctx.globalAlpha = 0.72 + upPulse * 0.25;
      const bFirst = Math.floor((y0 + bubbleScroll - 40) / cycleH);
      const bLast = Math.ceil((y1 + bubbleScroll + 40) / cycleH);
      for (let i = 0; i < gasBubbles.length; i += 1) {
        const b = gasBubbles[i];
        const bx = w * b.xNorm + Math.sin(clock * b.wobbleFreq + b.phase) * b.wobbleAmp;
        for (let r = bFirst; r <= bLast; r += 1) {
          const by = r * cycleH - bubbleScroll + b.offset * cycleH;
          if (by < y0 - 16 || by > y1 + 16) continue;
          ctx.drawImage(sprites.bubble, bx - b.size * 0.5, by - b.size * 0.5, b.size, b.size);
        }
      }
      ctx.globalAlpha = 1;
    }

    // 5. Thin wet sticky crude meniscus highlights clinging evenly to left & right NKT walls
    const edgeShimmer = (0.12 + upPulse * 0.09).toFixed(3);
    ctx.fillStyle = `rgba(168, 172, 170, ${edgeShimmer})`;
    ctx.fillRect(0, y0, 1.5, y1 - y0);
    ctx.fillRect(w - 1.5, y0, 1.5, y1 - y0);

    // 6. Reciprocating steel sucker rod & couplings with wet oil collar meniscus
    ctx.fillStyle = cachedRodGrad;
    ctx.fillRect(cachedRodX, y0, cachedRodW, y1 - y0);

    const scale = canvas.width / Math.max(1, canvas.clientWidth);
    const couplingShift = rodTravelNorm * 28 * scale;
    const firstCoup = Math.floor((y0 - 65 - couplingShift) / 210) * 210 + 65 + couplingShift;
    for (let cy = firstCoup; cy < y1 + 20; cy += 210) {
      if (cy < y0 - 18) continue;
      // Dark oil wake clinging directly below the coupling
      ctx.fillStyle = 'rgba(4, 5, 6, 0.72)';
      ctx.fillRect(cachedRodX - 2.5, cy + 12, cachedRodW + 5, 6);
      // Steel coupling body
      ctx.fillStyle = '#363934';
      ctx.fillRect(cachedRodX - 1.8, cy, cachedRodW + 3.6, 12);
      // Top glossy oil-film meniscus highlight
      ctx.fillStyle = 'rgba(232, 186, 118, 0.58)';
      ctx.fillRect(cachedRodX - 1.8, cy, cachedRodW + 3.6, 2.2);
    }
  };
}

// ============================================================
// 2. PROGRESSIVE REALISTIC STEEL WEAR, EMBOSSED SCUFFS & MICRO-PITTING ON PIPE WALLS
// ============================================================
export function createCorrosionRenderer() {
  const rand = makeRand(9137);

  // Subtle metallic scratches & gouges from tubing trips (СПО) — embossed dark groove + steel glint
  const steelScratches = Array.from({ length: 85 }, () => {
    const side = rand() < 0.5 ? 0 : 1;
    const isDiagonal = rand() < 0.65;
    return {
      yNorm: 0.03 + rand() * 0.94,
      side,
      xLocal: 0.14 + rand() * 0.72,
      len: isDiagonal ? 6 + rand() * 14 : 10 + rand() * 24,
      angle: isDiagonal
        ? (side === 0 ? 0.35 : Math.PI - 0.35) + (rand() - 0.5) * 0.55
        : Math.PI * 0.5 + (rand() - 0.5) * 0.16,
      width: 0.7 + rand() * 0.85,
      threshold: rand() * 0.45,
      depth: 0.45 + rand() * 0.55,
    };
  });

  // Realistic small corrosion pits & dings ("коцки") with subtle rust halo + recessed shadow + metallic rim glint
  const metalPits = Array.from({ length: 140 }, () => {
    const side = rand() < 0.5 ? 0 : 1;
    return {
      yNorm: 0.08 + rand() * 0.90,
      side,
      xLocal: 0.16 + rand() * 0.68,
      rx: 1.1 + rand() * 2.4,
      ry: 1.0 + rand() * 3.1,
      rot: (rand() - 0.5) * 0.9,
      threshold: 0.12 + rand() * 0.58,
      rustAmount: rand(),
      hasStreak: rand() < 0.28,
      streakLen: 8 + rand() * 22,
    };
  });

  // Soft translucent iron-oxide patches blended organically into steel
  const oxidePatches = Array.from({ length: 42 }, () => {
    const side = rand() < 0.5 ? 0 : 1;
    return {
      yNorm: 0.16 + rand() * 0.82,
      side,
      xLocal: 0.18 + rand() * 0.64,
      rx: 4 + rand() * 8,
      ry: 10 + rand() * 26,
      threshold: 0.18 + rand() * 0.55,
      warmth: rand(),
    };
  });

  return function paintPipeCorrosion(canvas, scrollProgress) {
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const w = canvas.width;
    const h = canvas.height;
    if (!w || !h) return;
    ctx.clearRect(0, 0, w, h);

    // Strictly clip all wear & dings to the left and right brushed steel pipe walls
    const wallW = Math.max(4, Math.floor(w * 0.235));
    const rightX = w - wallW;
    const globalBoost = 0.28 + scrollProgress * 0.72;

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, wallW, h);
    ctx.rect(rightX, 0, wallW, h);
    ctx.clip();

    // 1. Subtle depth patina gradient (clean steel near surface -> warm iron oxide deeper down)
    const wash = ctx.createLinearGradient(0, h * 0.10, 0, h * 0.98);
    wash.addColorStop(0.0, 'rgba(138, 72, 34, 0)');
    wash.addColorStop(0.40, `rgba(138, 70, 32, ${(0.12 * globalBoost).toFixed(3)})`);
    wash.addColorStop(0.75, `rgba(148, 64, 26, ${(0.24 * globalBoost).toFixed(3)})`);
    wash.addColorStop(1.0, `rgba(126, 48, 20, ${(0.34 * globalBoost).toFixed(3)})`);
    ctx.fillStyle = wash;
    ctx.fillRect(0, 0, wallW, h);
    ctx.fillRect(rightX, 0, wallW, h);

    // 2. Subtle tubing section seams (joints along steel walls where light oxidation accumulates)
    const seamSpacing = 380;
    for (let sy = 260; sy < h - 80; sy += seamSpacing) {
      const depthNorm = sy / h;
      const oxAlpha = (0.08 + depthNorm * 0.18 * globalBoost).toFixed(3);
      const oxGrad = ctx.createLinearGradient(0, sy - 14, 0, sy + 20);
      oxGrad.addColorStop(0, 'rgba(132, 58, 22, 0)');
      oxGrad.addColorStop(0.45, `rgba(132, 58, 22, ${oxAlpha})`);
      oxGrad.addColorStop(1, 'rgba(132, 58, 22, 0)');
      ctx.fillStyle = oxGrad;
      ctx.fillRect(0, sy - 14, wallW, 34);
      ctx.fillRect(rightX, sy - 14, wallW, 34);

      // Machined dark joint groove + crisp metallic upper bevel
      ctx.fillStyle = 'rgba(14, 15, 13, 0.58)';
      ctx.fillRect(0, sy, wallW, 2);
      ctx.fillRect(rightX, sy, wallW, 2);
      ctx.fillStyle = 'rgba(218, 214, 198, 0.24)';
      ctx.fillRect(0, sy + 2, wallW, 1);
      ctx.fillRect(rightX, sy + 2, wallW, 1);
    }

    // 3. Soft radial oxide tarnish patches (semi-transparent, never harsh flat blobs)
    for (let i = 0; i < oxidePatches.length; i += 1) {
      const p = oxidePatches[i];
      const depthFactor = Math.min(1, p.yNorm * 1.08 + scrollProgress * 0.28);
      if (depthFactor < p.threshold) continue;
      const intensity = Math.min(1, (depthFactor - p.threshold) / 0.42);
      const cx = (p.side === 0 ? 0 : rightX) + p.xLocal * wallW;
      const cy = p.yNorm * h;
      const r = Math.max(p.rx, p.ry);

      ctx.save();
      ctx.translate(cx, cy);
      ctx.scale(p.rx / r, p.ry / r);
      const og = ctx.createRadialGradient(0, 0, 0.5, 0, 0, r);
      const baseRgb = p.warmth > 0.45 ? '152, 68, 28' : '98, 46, 22';
      og.addColorStop(0, `rgba(${baseRgb}, ${(0.34 * intensity).toFixed(3)})`);
      og.addColorStop(0.55, `rgba(${baseRgb}, ${(0.14 * intensity).toFixed(3)})`);
      og.addColorStop(1, `rgba(${baseRgb}, 0)`);
      ctx.fillStyle = og;
      ctx.beginPath();
      ctx.arc(0, 0, r, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    // 4. Realistic embossed steel scratches & wear marks (dark recessed line + bright metallic catchlight)
    ctx.lineCap = 'round';
    for (let i = 0; i < steelScratches.length; i += 1) {
      const s = steelScratches[i];
      const depthFactor = Math.min(1, s.yNorm * 1.05 + scrollProgress * 0.25);
      if (depthFactor < s.threshold) continue;
      const intensity = Math.min(1, (depthFactor - s.threshold) / 0.35) * s.depth;
      const x0 = (s.side === 0 ? 0 : rightX) + s.xLocal * wallW;
      const y0 = s.yNorm * h;
      const x1 = x0 + Math.cos(s.angle) * s.len;
      const y1 = y0 + Math.sin(s.angle) * s.len;

      // Recessed shadow groove
      ctx.strokeStyle = `rgba(18, 17, 15, ${(0.52 * intensity).toFixed(3)})`;
      ctx.lineWidth = s.width;
      ctx.beginPath();
      ctx.moveTo(x0, y0);
      ctx.lineTo(x1, y1);
      ctx.stroke();

      // Offset 1px metallic rim catchlight (makes scratches look physically carved into steel)
      ctx.strokeStyle = `rgba(218, 214, 200, ${(0.30 * intensity).toFixed(3)})`;
      ctx.lineWidth = Math.max(0.6, s.width * 0.72);
      ctx.beginPath();
      ctx.moveTo(x0 + 0.9, y0 + 0.9);
      ctx.lineTo(x1 + 0.9, y1 + 0.9);
      ctx.stroke();
    }

    // 5. Realistic metallic micro-pitting dings ("коцки"): rust halo + recessed indent + lower-rim steel highlight
    for (let i = 0; i < metalPits.length; i += 1) {
      const pit = metalPits[i];
      const depthFactor = Math.min(1, pit.yNorm * 1.10 + scrollProgress * 0.30);
      if (depthFactor < pit.threshold) continue;
      const intensity = Math.min(1, (depthFactor - pit.threshold) / 0.36);
      const cx = (pit.side === 0 ? 0 : rightX) + pit.xLocal * wallW;
      const cy = pit.yNorm * h;
      const rx = pit.rx * (0.72 + intensity * 0.45);
      const ry = pit.ry * (0.72 + intensity * 0.45);

      // Delicate vertical oxide drip below deeper pits
      if (pit.hasStreak && intensity > 0.35) {
        const stH = pit.streakLen * intensity;
        const sg = ctx.createLinearGradient(0, cy, 0, cy + stH);
        sg.addColorStop(0, `rgba(128, 54, 22, ${(0.24 * intensity).toFixed(3)})`);
        sg.addColorStop(1, 'rgba(128, 54, 22, 0)');
        ctx.fillStyle = sg;
        ctx.fillRect(cx - rx * 0.45, cy, rx * 0.9, stH);
      }

      // Soft rust oxidation ring around the pit rim
      if (pit.rustAmount > 0.25) {
        ctx.fillStyle = `rgba(148, 66, 26, ${(0.34 * intensity * pit.rustAmount).toFixed(3)})`;
        ctx.beginPath();
        ctx.ellipse(cx, cy, rx * 1.55, ry * 1.45, pit.rot, 0, Math.PI * 2);
        ctx.fill();
      }

      // Metallic catchlight rim on the bottom-right lip of the dent
      ctx.fillStyle = `rgba(216, 210, 194, ${(0.34 * intensity).toFixed(3)})`;
      ctx.beginPath();
      ctx.ellipse(cx + 0.75, cy + 0.85, rx * 0.96, ry * 0.96, pit.rot, 0, Math.PI * 2);
      ctx.fill();

      // Recessed metallic cavity (dark warm steel shadow, never pure flat black ink)
      ctx.fillStyle = `rgba(24, 20, 17, ${(0.68 * intensity).toFixed(3)})`;
      ctx.beginPath();
      ctx.ellipse(cx, cy, rx * 0.88, ry * 0.88, pit.rot, 0, Math.PI * 2);
      ctx.fill();

      // Inner deep micro-core for larger pits
      if (rx > 2.0) {
        ctx.fillStyle = `rgba(14, 12, 10, ${(0.55 * intensity).toFixed(3)})`;
        ctx.beginPath();
        ctx.ellipse(cx - 0.35, cy - 0.35, rx * 0.45, ry * 0.45, pit.rot, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    ctx.restore();
  };
}

// ============================================================
// 3. 60 FPS REVERSIBLE OIL BLOWOUT + PRE-RENDERED "W" CONFETTI SPRITES
// ============================================================
const W_STYLES = [
  { fill: '#e8ba74', rim: '#fff2cc', weight: 0.40, thickRim: false },
  { fill: '#ece4d3', rim: '#ffffff', weight: 0.25, thickRim: false },
  { fill: '#df7d4e', rim: '#f8b98f', weight: 0.20, thickRim: false },
  { fill: '#0b0b0d', rim: '#e8ba74', weight: 0.15, thickRim: true },
];

function drawBrandW(ctx, size) {
  const s = size / 750;
  ctx.beginPath();
  ctx.moveTo(-744 * s, -292 * s);
  ctx.lineTo(-556 * s, -292 * s);
  ctx.lineTo(-316 * s, 156 * s);
  ctx.lineTo(-108 * s, -204 * s);
  ctx.lineTo(108 * s, -204 * s);
  ctx.lineTo(316 * s, 156 * s);
  ctx.lineTo(556 * s, -292 * s);
  ctx.lineTo(744 * s, -292 * s);
  ctx.lineTo(422 * s, 292 * s);
  ctx.lineTo(230 * s, 292 * s);
  ctx.lineTo(0, -66 * s);
  ctx.lineTo(-230 * s, 292 * s);
  ctx.lineTo(-422 * s, 292 * s);
  ctx.closePath();
}

function buildConfettiSprites() {
  const sw = 72;
  const sh = 42;
  return W_STYLES.map(style => {
    const makeOne = glint => {
      const c = document.createElement('canvas');
      c.width = sw;
      c.height = sh;
      const g = c.getContext('2d');
      if (!g) return c;
      g.translate(sw * 0.5, sh * 0.5);
      drawBrandW(g, 30);
      g.fillStyle = glint && !style.thickRim ? style.rim : style.fill;
      g.fill();
      g.strokeStyle = style.rim;
      g.lineWidth = style.thickRim ? 3.2 : 1.5;
      g.stroke();
      return c;
    };
    return { normal: makeOne(false), glint: makeOne(true) };
  });
}

function pickStyleIndex(r) {
  let acc = 0;
  for (let i = 0; i < W_STYLES.length; i += 1) {
    acc += W_STYLES[i].weight;
    if (r <= acc) return i;
  }
  return 0;
}

export function createFinaleController() {
  const finRand = makeRand(4021);
  const blowoutJets = Array.from({ length: 20 }, (_, i) => ({
    ang: (i / 20) * Math.PI * 2 + (finRand() - 0.5) * 0.24,
    reach: 0.84 + finRand() * 0.52,
    width: 26 + finRand() * 48,
    offset: finRand() * 0.08,
    cos: 0,
    sin: 0,
  }));
  blowoutJets.forEach(j => {
    j.cos = Math.cos(j.ang);
    j.sin = Math.sin(j.ang);
  });

  const floodWaves = Array.from({ length: 24 }, (_, i) => {
    const ang = (i / 24) * Math.PI * 2;
    return {
      ang,
      cos: Math.cos(ang),
      sin: Math.sin(ang),
      speed: 0.88 + finRand() * 0.30,
      phase: finRand() * Math.PI * 2,
    };
  });

  const sparks = Array.from({ length: 28 }, () => {
    const ang = finRand() * Math.PI * 2;
    return {
      cos: Math.cos(ang),
      sin: Math.sin(ang),
      speed: 0.48 + finRand() * 0.72,
      len: 14 + finRand() * 24,
    };
  });

  const oilDroplets = Array.from({ length: 30 }, () => {
    const ang = finRand() * Math.PI * 2;
    return {
      ang,
      cos: Math.cos(ang),
      sin: Math.sin(ang),
      speed: 0.44 + finRand() * 0.84,
      r: 3.5 + finRand() * 8.5,
    };
  });

  const sprites = typeof document !== 'undefined' ? buildConfettiSprites() : [];

  let confettiPieces = [];
  let confettiBurstAge = 0;
  let confettiSeedCounter = 900;
  let trackRatio = -1;
  let slideEngaged = false;
  let oilTransition = 0;
  let burstDirection = 1;
  let punchShakeTime = 0;

  let cachedW = 0;
  let cachedH = 0;
  let cachedOilBg = null;
  let cachedTopWave = null;
  let lastQrOpacity = -1;
  let lastQrReady = null;
  let canvasCleared = true;

  function spawnWConfetti(canvas) {
    const w = canvas?.width || window.innerWidth;
    const h = canvas?.height || window.innerHeight;
    const dpr = w / Math.max(1, canvas?.clientWidth || window.innerWidth);
    const cx = w * 0.5;
    const cy = h * 0.5;
    const rnd = makeRand(++confettiSeedCounter * 73);
    const pieces = [];
    const total = 76;
    for (let i = 0; i < total; i += 1) {
      const ang = (i / total) * Math.PI * 2 + (rnd() - 0.5) * 0.28;
      const speed = (360 + rnd() * 960) * dpr;
      const isAmbient = i % 3 === 0;
      pieces.push({
        x: cx + (rnd() - 0.5) * 28 * dpr,
        y: cy + (rnd() - 0.5) * 28 * dpr,
        vx: Math.cos(ang) * speed,
        vy: Math.sin(ang) * speed - (160 + rnd() * 300) * dpr,
        size: (11 + rnd() * 14) * dpr,
        rot: rnd() * Math.PI * 2,
        vRot: (rnd() - 0.5) * 8.2,
        tilt: rnd() * Math.PI * 2,
        vTilt: (2.8 + rnd() * 6.0) * (rnd() < 0.5 ? -1 : 1),
        drag: 1.48 + rnd() * 1.12,
        gravity: (125 + rnd() * 130) * dpr,
        swayFreq: 1.6 + rnd() * 2.1,
        swayAmp: (24 + rnd() * 40) * dpr,
        phase: rnd() * Math.PI * 2,
        life: isAmbient ? 999 : 2.5 + rnd() * 2.2,
        isAmbient,
        styleIdx: pickStyleIndex(rnd()),
      });
    }
    confettiPieces = pieces;
    confettiBurstAge = 0;
    punchShakeTime = 0.32;
  }

  function stepWConfetti(canvas, dt) {
    if (!confettiPieces.length || !canvas) return;
    const w = canvas.width;
    const h = canvas.height;
    const dpr = w / Math.max(1, canvas.clientWidth || window.innerWidth);
    confettiBurstAge += dt;
    const slowPhase = confettiBurstAge > 1.32;

    for (let i = 0; i < confettiPieces.length; i += 1) {
      const p = confettiPieces[i];
      if (!p.isAmbient && confettiBurstAge > p.life) continue;
      const damping = Math.exp(-p.drag * dt);
      p.vx *= damping;
      p.vy = p.vy * damping + p.gravity * dt;
      if (p.isAmbient && slowPhase) {
        p.vy = Math.min(p.vy, 34 * dpr);
      }
      p.x += (p.vx + Math.sin(confettiBurstAge * p.swayFreq + p.phase) * p.swayAmp) * dt;
      p.y += p.vy * dt;
      p.rot += p.vRot * (slowPhase ? 0.35 : 1) * dt;
      p.tilt += p.vTilt * (slowPhase ? 0.45 : 1) * dt;
      if (p.isAmbient && p.y > h + 36 * dpr) {
        p.y = -28 * dpr;
        p.x = (0.04 + ((i * 0.137) % 0.92)) * w;
        p.vy = (18 + (i % 5) * 6) * dpr;
      }
    }
  }

  function updateFromScroll(finaleTrackEl, canvas, qrContentEl, finaleStickyEl, reducedMotion, clock) {
    if (!finaleTrackEl) return;
    const rect = finaleTrackEl.getBoundingClientRect();
    const travel = Math.max(1, rect.height - window.innerHeight);
    trackRatio = -rect.top / travel;

    if (!slideEngaged && trackRatio >= 0.34) {
      slideEngaged = true;
      burstDirection = 1;
      if (reducedMotion) {
        oilTransition = 1;
        confettiPieces = [];
        render(canvas, qrContentEl, finaleStickyEl, clock);
      } else {
        spawnWConfetti(canvas);
      }
    } else if (slideEngaged && trackRatio <= 0.28) {
      slideEngaged = false;
      burstDirection = -1;
      if (reducedMotion) {
        oilTransition = 0;
        confettiPieces = [];
        render(canvas, qrContentEl, finaleStickyEl, clock);
      }
    }
  }

  function stepAndRender(canvas, qrContentEl, finaleStickyEl, dt, clock) {
    const target = slideEngaged ? 1 : 0;
    const speed = slideEngaged ? 1.15 : 1.65;
    if (oilTransition < target) {
      oilTransition = Math.min(1, oilTransition + dt * speed);
    } else if (oilTransition > target) {
      oilTransition = Math.max(0, oilTransition - dt * speed);
      if (oilTransition <= 0.02) confettiPieces = [];
    }
    if (punchShakeTime > 0) {
      punchShakeTime = Math.max(0, punchShakeTime - dt);
    }
    if (confettiPieces.length && oilTransition > 0.08) {
      stepWConfetti(canvas, dt);
    }
    // Skip rendering completely when explosion has not started and is fully retracted
    if (oilTransition <= 0.002) {
      if (lastQrOpacity !== 0) {
        lastQrOpacity = 0;
        if (qrContentEl) {
          qrContentEl.style.opacity = '0';
          qrContentEl.style.transform = 'translate3d(0, 24px, 0)';
          const scrollWrap = qrContentEl.parentElement;
          if (scrollWrap && scrollWrap.classList.contains('qr-finale-scroll')) {
            scrollWrap.scrollTop = 0;
          }
        }
        if (finaleStickyEl && lastQrReady !== 'false') {
          lastQrReady = 'false';
          finaleStickyEl.dataset.qrReady = 'false';
        }
      }
      if (!canvasCleared) {
        const ctx = canvas?.getContext('2d');
        if (ctx && canvas) ctx.clearRect(0, 0, canvas.width, canvas.height);
        canvasCleared = true;
      }
      return;
    }
    canvasCleared = false;
    render(canvas, qrContentEl, finaleStickyEl, clock);
  }

  function render(canvas, qrContentEl, finaleStickyEl, clock) {
    if (!canvas) return;
    const ctx = canvas.getContext('2d', { alpha: true, desynchronized: true });
    if (!ctx) return;
    const w = canvas.width;
    const h = canvas.height;
    if (!w || !h) return;

    const val = oilTransition;
    const ratio = trackRatio;

    if (w !== cachedW || h !== cachedH || !cachedOilBg) {
      cachedW = w;
      cachedH = h;
      const maxR = Math.hypot(w, h) * 0.72;
      cachedOilBg = ctx.createRadialGradient(w * 0.5, h * 0.18, w * 0.05, w * 0.5, h * 0.5, maxR);
      cachedOilBg.addColorStop(0.0, '#101012');
      cachedOilBg.addColorStop(0.48, '#060607');
      cachedOilBg.addColorStop(1.0, '#040405');

      cachedTopWave = ctx.createLinearGradient(0, 0, w, 0);
      cachedTopWave.addColorStop(0, 'rgba(182, 194, 208, 0.08)');
      cachedTopWave.addColorStop(0.5, 'rgba(217, 171, 104, 0.24)');
      cachedTopWave.addColorStop(1, 'rgba(182, 194, 208, 0.08)');
    }

    const cx = w * 0.5;
    const cy = h * 0.5;
    const dpr = w / Math.max(1, canvas.clientWidth);
    const maxR = Math.hypot(w, h) * 0.72;

    // Fast path when full-screen black oil has already settled (skip clearRect — overwrite directly!)
    const settledFlood = val >= 0.82;
    if (settledFlood) {
      ctx.fillStyle = cachedOilBg;
      ctx.fillRect(0, 0, w, h);

      ctx.strokeStyle = cachedTopWave;
      ctx.lineWidth = 2 * dpr;
      ctx.beginPath();
      ctx.moveTo(0, 2 * dpr);
      ctx.bezierCurveTo(w * 0.28, 14 * dpr, w * 0.72, -4 * dpr, w, 6 * dpr);
      ctx.stroke();
    } else {
      ctx.clearRect(0, 0, w, h);
    }

    ctx.save();
    // Lightweight sub-pixel detonation punch directly in canvas space (zero 3800px DOM layer invalidation!)
    if (punchShakeTime > 0 && !settledFlood) {
      const amp = (punchShakeTime / 0.32) * 5 * dpr;
      ctx.translate(Math.sin(clock * 78) * amp, Math.cos(clock * 64) * amp * 0.55);
    }

    // 1. Expanding/retracting hydraulic oil blowout directly on trigger (no floating red cracks on scroll)
    if (val > 0.01 && !settledFlood) {
      const fRaw = Math.max(0, Math.min(1, (val - 0.01) / 0.81));
      const floodEase = 1 - Math.pow(1 - fRaw, 3.0);

      if (burstDirection > 0 && fRaw < 0.84) {
        const sp = fRaw / 0.84;
        const se = 1 - Math.pow(1 - sp, 2.4);
        const ringR = maxR * (0.08 + se * 1.12);
        const ringR2 = maxR * (0.04 + Math.pow(se, 1.35) * 0.92);
        const fade2 = (1 - sp) * (1 - sp);

        ctx.strokeStyle = `rgba(240, 192, 124, ${(fade2 * 0.72).toFixed(3)})`;
        ctx.lineWidth = (5.5 * (1 - sp) + 1.2) * dpr;
        ctx.beginPath();
        ctx.arc(cx, cy, ringR, 0, Math.PI * 2);
        ctx.stroke();

        ctx.strokeStyle = `rgba(232, 226, 212, ${(fade2 * 0.34).toFixed(3)})`;
        ctx.lineWidth = (2.4 * (1 - sp) + 0.6) * dpr;
        ctx.beginPath();
        ctx.arc(cx, cy, ringR2, 0, Math.PI * 2);
        ctx.stroke();

        if (sp < 0.58) {
          const fp = 1 - sp / 0.58;
          const fg = ctx.createRadialGradient(cx, cy, 0, cx, cy, 200 * dpr);
          fg.addColorStop(0, `rgba(255, 236, 198, ${(0.86 * fp * fp).toFixed(3)})`);
          fg.addColorStop(0.32, `rgba(236, 134, 62, ${(0.42 * fp * fp).toFixed(3)})`);
          fg.addColorStop(1, 'rgba(232, 126, 56, 0)');
          ctx.fillStyle = fg;
          ctx.beginPath();
          ctx.arc(cx, cy, 200 * dpr, 0, Math.PI * 2);
          ctx.fill();

          ctx.strokeStyle = `rgba(255, 210, 138, ${(0.92 * fp).toFixed(3)})`;
          ctx.lineWidth = 1.9 * dpr;
          const sparkProg = 1 - Math.pow(1 - sp / 0.58, 2.2);
          ctx.beginPath();
          for (let i = 0; i < sparks.length; i += 1) {
            const s = sparks[i];
            const dist = maxR * 0.58 * s.speed * sparkProg;
            const sx = cx + s.cos * dist;
            const sy = cy + s.sin * dist;
            ctx.moveTo(sx, sy);
            ctx.lineTo(sx - s.cos * s.len * dpr * fp, sy - s.sin * s.len * dpr * fp);
          }
          ctx.stroke();
        }

        const da = Math.max(0, 1 - sp * 1.12);
        if (da > 0.02) {
          ctx.fillStyle = `rgba(8, 8, 10, ${(0.92 * da).toFixed(3)})`;
          ctx.strokeStyle = `rgba(217, 171, 104, ${(0.42 * da).toFixed(3)})`;
          ctx.lineWidth = 1.1 * dpr;
          ctx.beginPath();
          for (let i = 0; i < oilDroplets.length; i += 1) {
            const d = oilDroplets[i];
            const dist = maxR * 0.88 * d.speed * se;
            const dx = cx + d.cos * dist;
            const dy = cy + d.sin * dist;
            const rr = d.r * dpr;
            ctx.moveTo(dx + rr, dy);
            ctx.arc(dx, dy, rr, 0, Math.PI * 2);
          }
          ctx.fill();
          ctx.stroke();
        }
      }

      // Batched curved oil blowout jets
      if (fRaw < 0.96) {
        ctx.fillStyle = '#050506';
        ctx.beginPath();
        for (let i = 0; i < blowoutJets.length; i += 1) {
          const j = blowoutJets[i];
          const jp = Math.max(0, Math.min(1, (fRaw - j.offset) / 0.72));
          if (jp <= 0.01) continue;
          const je = 1 - Math.pow(1 - jp, 2.8);
          const tipX = cx + j.cos * maxR * j.reach * je;
          const tipY = cy + j.sin * maxR * j.reach * je;
          const perpX = -j.sin;
          const perpY = j.cos;
          const bend = Math.sin(i * 1.9) * 44 * dpr * je;
          const midX = (cx + tipX) * 0.5 + perpX * bend;
          const midY = (cy + tipY) * 0.5 + perpY * bend;
          const baseW = j.width * dpr * (0.75 + 0.75 * je);
          const tipW = j.width * 0.34 * dpr;

          ctx.moveTo(cx + perpX * baseW * 0.5, cy + perpY * baseW * 0.5);
          ctx.quadraticCurveTo(midX + perpX * baseW * 0.25, midY + perpY * baseW * 0.25, tipX + perpX * tipW, tipY + perpY * tipW);
          ctx.lineTo(tipX - perpX * tipW, tipY - perpY * tipW);
          ctx.quadraticCurveTo(midX - perpX * baseW * 0.25, midY - perpY * baseW * 0.25, cx - perpX * baseW * 0.5, cy - perpY * baseW * 0.5);
          ctx.closePath();
        }
        ctx.fill();
      }

      // Expanding organic obsidian oil flood
      const pts = new Array(floodWaves.length);
      for (let i = 0; i < floodWaves.length; i += 1) {
        const fw = floodWaves[i];
        const waveMod = 1 + 0.13 * Math.sin(fw.ang * 5 + fw.phase) + 0.07 * Math.cos(fw.ang * 9 - val * 4);
        const r = maxR * 1.18 * floodEase * fw.speed * waveMod;
        pts[i] = [cx + fw.cos * r, cy + fw.sin * r];
      }
      ctx.beginPath();
      for (let i = 0; i < pts.length; i += 1) {
        const p0 = pts[i];
        const p1 = pts[(i + 1) % pts.length];
        const mx = (p0[0] + p1[0]) * 0.5;
        const my = (p0[1] + p1[1]) * 0.5;
        if (i === 0) ctx.moveTo(mx, my);
        else ctx.quadraticCurveTo(p0[0], p0[1], mx, my);
      }
      ctx.closePath();
      ctx.fillStyle = '#050506';
      ctx.fill();
      ctx.strokeStyle = 'rgba(217, 171, 104, 0.34)';
      ctx.lineWidth = 2.4 * dpr;
      ctx.stroke();
    }

    // 2.5 Branded 3D-tumbling miniature Team "W" confetti via cached offscreen sprites (< 0.3ms!)
    if (confettiPieces.length && val > 0.14 && sprites.length) {
      const retractFade = Math.min(1, Math.max(0, (val - 0.14) / 0.28));
      const qrSettle = Math.max(0, Math.min(1, (confettiBurstAge - 0.95) / 0.75));
      const invHalfW = 1 / (w * 0.36);
      const invHalfH = 1 / (h * 0.26);

      for (let i = 0; i < confettiPieces.length; i += 1) {
        const p = confettiPieces[i];
        if (!p.isAmbient && confettiBurstAge > p.life) continue;
        let alpha = retractFade;
        if (!p.isAmbient) {
          const rem = Math.max(0, (p.life - confettiBurstAge) / 0.9);
          alpha *= Math.min(1, rem);
        } else if (confettiBurstAge > 1.2) {
          alpha *= 0.62;
        }
        if (qrSettle > 0.01) {
          const nx = Math.abs(p.x - cx) * invHalfW;
          const ny = Math.abs(p.y - h * 0.56) * invHalfH;
          if (nx < 1 && ny < 1) {
            alpha *= 1 - qrSettle * 0.78;
          }
        }
        if (alpha <= 0.025) continue;

        const flip = Math.cos(p.tilt);
        const absFlip = Math.max(0.14, Math.abs(flip));
        const isGlint = Math.abs(Math.abs(flip) - 0.35) < 0.14;
        const pair = sprites[p.styleIdx];
        const img = isGlint ? pair.glint : pair.normal;
        const dw = p.size * 2.15;
        const dh = dw * (42 / 72);

        ctx.globalAlpha = alpha;
        ctx.setTransform(
          Math.cos(p.rot),
          Math.sin(p.rot),
          -Math.sin(p.rot) * absFlip,
          Math.cos(p.rot) * absFlip,
          p.x,
          p.y,
        );
        ctx.drawImage(img, -dw * 0.5, -dh * 0.5, dw, dh);
      }
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalAlpha = 1;
    }

    ctx.restore();

    // 3. Reveal/hide the minimalist 3-QR slide via GPU-only opacity & translate3d (skip redundant DOM writes!)
    const qrProgress = Math.max(0, Math.min(1, (val - 0.66) / 0.34));
    const qrEase = Number((1 - Math.pow(1 - qrProgress, 2.6)).toFixed(3));
    if (qrEase !== lastQrOpacity) {
      lastQrOpacity = qrEase;
      if (qrContentEl) {
        qrContentEl.style.opacity = String(qrEase);
        qrContentEl.style.transform = `translate3d(0, ${((1 - qrEase) * 22).toFixed(1)}px, 0)`;
      }
    }
    const readyStr = qrProgress > 0.35 ? 'true' : 'false';
    if (finaleStickyEl && readyStr !== lastQrReady) {
      lastQrReady = readyStr;
      finaleStickyEl.dataset.qrReady = readyStr;
    }
  }

  return {
    updateFromScroll,
    stepAndRender,
    render,
    isOpaque: () => oilTransition >= 0.96,
    isTransitioning: () => oilTransition > 0.02 && oilTransition < 0.98,
  };
}
