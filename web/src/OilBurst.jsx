import React, { useEffect, useRef } from 'react';

const OUTLET_X = .4865;
const OUTLET_Y = .9925;
const POUR_MS = 2700;
const SLICE_HEIGHT = 18;
const droplets = [
  [-.17, .46, .0037, .19], [.16, .45, .0043, .25],
  [-.27, .61, .0047, .33], [.29, .60, .0041, .37],
  [-.38, .77, .0040, .39], [.36, .72, .0052, .43],
  [-.42, .69, .0032, .46], [.43, .76, .0036, .49],
];

function smoothStep(value) {
  const t = Math.max(0, Math.min(1, value));
  return t * t * (3 - 2 * t);
}

function drawDroplets(ctx, outletX, outletY, progress) {
  const { width, height } = ctx.canvas;
  for (const [direction, lift, size, delay] of droplets) {
    const age = (progress - delay) / .48;
    if (age <= 0 || age >= 1) continue;
    const x = outletX + width * direction * (.13 + .87 * age);
    const y = outletY - height * lift * (.23 + 1.94 * age - 1.34 * age ** 2);
    const radius = width * size * (.64 + .36 * Math.sin(age * Math.PI));
    const gleam = ctx.createRadialGradient(
      x - radius * .28, y - radius * .38, 0, x, y, radius * 1.22,
    );
    gleam.addColorStop(0, '#9a8873');
    gleam.addColorStop(.25, '#443b32');
    gleam.addColorStop(.55, '#171512');
    gleam.addColorStop(1, '#090908');
    ctx.save();
    ctx.globalAlpha = .82 * Math.sin(age * Math.PI);
    ctx.fillStyle = gleam;
    ctx.beginPath();
    ctx.ellipse(x, y, radius * .69, radius, direction, 0, 2 * Math.PI);
    ctx.fill();
    ctx.restore();
  }
}

function drawPour(ctx, splash, outletX, outletY, progress, rise) {
  const { width, height } = ctx.canvas;
  const stretch = .85 + .15 * rise;
  const falloff = Math.sin(Math.PI * smoothStep(progress));
  const yAt = y => Math.round(outletY + (y - outletY) * stretch);
  for (let y = 0; y < height; y += SLICE_HEIGHT) {
    const end = Math.min(y + SLICE_HEIGHT, height);
    const dy = yAt(end) - yAt(y);
    if (!dy) continue;
    const elevation = Math.max(0, 1 - (y + end) / (2 * outletY));
    const opening = smoothStep((progress - .17 - .17 * elevation) / (.83 - .17 * elevation));
    const spread = 1 - elevation * .90 * (1 - opening);
    const ripple = width * .014 * elevation * falloff * Math.sin(elevation * 11 - progress * 8);
    ctx.drawImage(splash, 0, y, width, end - y, outletX * (1 - spread) + ripple, yAt(y), width * spread, dy);
  }
}

export function drawOilFrame(ctx, splash, progress) {
  const { width, height } = ctx.canvas;
  ctx.clearRect(0, 0, width, height);
  if (progress === 1) {
    ctx.drawImage(splash, 0, 0);
    return;
  }

  const rise = smoothStep((progress - .025) / .91);
  const outletX = width * OUTLET_X;
  const outletY = height * OUTLET_Y;
  drawPour(ctx, splash, outletX, outletY, progress, rise);

  const edge = height * .10;
  const front = outletY + edge - rise * (height + edge * 2);
  const reveal = ctx.createLinearGradient(0, front - edge, 0, front + edge);
  reveal.addColorStop(0, '#0000');
  reveal.addColorStop(1, '#000');
  ctx.save();
  ctx.globalCompositeOperation = 'destination-in';
  ctx.fillStyle = reveal;
  ctx.fillRect(0, 0, width, height);
  ctx.restore();
  drawDroplets(ctx, outletX, outletY, progress);
}

function hitsOilSurface(canvas, clientX, clientY, mask) {
  const box = canvas.getBoundingClientRect();
  if (!box.width || !box.height) return false;
  const source = mask ?? canvas;
  const scale = source.width / box.width;
  const x = Math.round((clientX - box.left) * scale);
  const y = Math.round((clientY - box.top) * (source.height / box.height));
  const padding = Math.ceil(7 * scale);
  const x0 = Math.max(0, x - padding);
  const y0 = Math.max(0, y - padding);
  const width = Math.min(source.width, x + padding + 1) - x0;
  const height = Math.min(source.height, y + padding + 1) - y0;
  if (width <= 0 || height <= 0) return false;
  const pixels = mask ?? canvas.getContext('2d').getImageData(x0, y0, width, height);
  const start = mask ? y0 * mask.width + x0 : 0;
  for (let row = 0; row < height; row += 1) {
    for (let column = 0; column < width; column += 1) {
      if (pixels.data[(start + row * pixels.width + column) * 4 + 3] > 110) return true;
    }
  }
  return false;
}

function createHitMask(splash) {
  const sample = document.createElement('canvas');
  sample.width = 278;
  sample.height = Math.round(sample.width * splash.naturalHeight / splash.naturalWidth);
  const ctx = sample.getContext('2d', { willReadFrequently: true });
  if (!ctx) return null;
  ctx.drawImage(splash, 0, 0, sample.width, sample.height);
  return ctx.getImageData(0, 0, sample.width, sample.height);
}

export default function OilBurst() {
  const plot = useRef(null);
  const mask = useRef(null);

  useEffect(() => {
    const canvas = plot.current;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const splash = new Image();
    let frame;
    let started;

    function animate(now) {
      started ??= now;
      const progress = Math.min((now - started) / POUR_MS, 1);
      drawOilFrame(ctx, splash, progress);
      if (progress < 1) frame = requestAnimationFrame(animate);
      else canvas.dataset.flow = 'complete';
    }

    splash.onload = () => {
      canvas.width = splash.naturalWidth;
      canvas.height = splash.naturalHeight;
      mask.current = createHitMask(splash);
      if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        drawOilFrame(ctx, splash, 1);
        canvas.dataset.flow = 'complete';
      } else {
        canvas.dataset.flow = 'rising';
        frame = requestAnimationFrame(animate);
      }
    };
    splash.onerror = () => { canvas.dataset.flow = 'unavailable'; };
    splash.src = '/w-oil.webp';

    return () => {
      splash.onload = null;
      splash.onerror = null;
      if (frame !== undefined) cancelAnimationFrame(frame);
    };
  }, []);

  function isOverOil(event) {
    const canvas = plot.current;
    return canvas.dataset.flow !== 'unavailable' && hitsOilSurface(
      canvas, event.clientX, event.clientY, canvas.dataset.flow === 'complete' ? mask.current : null,
    );
  }

  function highlight(event) {
    const canvas = plot.current;
    if (canvas.dataset.flow !== 'complete') return;
    event.currentTarget.dataset.glow = isOverOil(event) ? 'true' : 'false';
  }

  return (
    <a className="oil-link" href="#upload" aria-label="Струя нефти в форме W. Перейти к загрузке"
      onPointerMove={highlight} onPointerLeave={event => { event.currentTarget.dataset.glow = 'false'; }}
      onClick={event => {
        const fromAction = plot.current.dataset.flow === 'complete' && event.target.closest('.oil-action');
        if (event.detail && !fromAction && !isOverOil(event)) event.preventDefault();
      }}>
      <canvas ref={plot} className="oil-canvas" width="1110" height="1068" aria-hidden="true" />
      <span className="oil-action" aria-hidden="true">Открыть загрузку <span>↗</span></span>
    </a>
  );
}
