import React, { useEffect, useRef } from 'react';
import { createFountain } from './oilFlow.js';
import { makeOilSprites, makeOilSurface } from './oilSurface.js';

function hitsOil(plot, event, frame) {
  if (!frame) return false;
  const { left, top, width, height } = plot.getBoundingClientRect();
  const x = event.clientX - left;
  const y = event.clientY - top;
  const { buffer, streamCount } = frame;
  for (let i = 0; i < streamCount * 8; i += 8) {
    if (buffer[i + 5] < .12) continue;
    const rx = x - buffer[i] * width;
    const ry = y - buffer[i + 1] * height;
    const radius = buffer[i + 2] * height * buffer[i + 4] + 8;
    if (rx * rx + ry * ry < radius * radius) return true;
  }
  return false;
}

export default function OilBurst() {
  const stage = useRef(null);
  const primary = useRef(null);
  const fallback = useRef(null);
  const current = useRef(null);
  const interactive = useRef(null);

  useEffect(() => {
    const element = stage.current;
    const canvas = primary.current;
    const spare = fallback.current;
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const projection = createFountain();
    let surface = makeOilSurface(canvas, refreshStill);
    let sprites = surface ? null : makeOilSprites(spare);
    let visible = false;
    let animation = null;
    let last = null;
    let time = 0;
    let sceneWidth = 0;
    let sceneHeight = 0;

    function useRenderer() {
      element.dataset.renderer = surface ? 'surface' : sprites ? 'sprites' : 'unavailable';
    }

    function paint(at) {
      const renderer = surface ?? sprites;
      if (!renderer || !sceneWidth || !sceneHeight) return;
      current.current = projection(at, sceneWidth, sceneHeight);
      const link = interactive.current;
      const boost = link.matches(':focus-visible') || link.dataset.glow === 'true' ? 1.30 : 1;
      renderer.paint(current.current, boost);
    }

    function resize() {
      const { clientWidth, clientHeight } = element;
      if (!clientWidth || !clientHeight) return;
      sceneWidth = clientWidth;
      sceneHeight = clientHeight;
      const scale = Math.min(window.devicePixelRatio || 1, 1.4, 1280 / Math.max(clientWidth, clientHeight));
      for (const layer of [canvas, spare]) {
        const width = Math.max(1, Math.round(clientWidth * scale));
        const height = Math.max(1, Math.round(clientHeight * scale));
        if (layer.width !== width || layer.height !== height) {
          layer.width = width;
          layer.height = height;
        }
      }
      paint(motion.matches ? 6.35 : time);
    }

    function tick(now) {
      last ??= now;
      if (now - last >= 23) {
        time += Math.min((now - last) / 1000, .09);
        last = now;
        paint(time);
        if (time >= 1.6) element.dataset.flow = 'complete';
      }
      animation = requestAnimationFrame(tick);
    }

    function sync() {
      if (animation !== null) cancelAnimationFrame(animation);
      animation = null;
      last = null;
      if (motion.matches) {
        element.dataset.flow = 'static';
        paint(6.35);
      } else if (visible && !document.hidden && (surface || sprites)) {
        element.dataset.flow = time < 1.6 ? 'rising' : 'complete';
        animation = requestAnimationFrame(tick);
      }
    }

    function loseContext(event) {
      event.preventDefault();
      surface?.dispose();
      surface = null;
      sprites ??= makeOilSprites(spare);
      useRenderer();
      sync();
    }
    function restoreContext() {
      surface = makeOilSurface(canvas, refreshStill);
      useRenderer();
      sync();
    }
    function refreshStill() {
      if (motion.matches) paint(6.35);
    }

    const layout = new ResizeObserver(resize);
    const view = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    });
    useRenderer();
    resize();
    sync();
    layout.observe(element);
    view.observe(element);
    canvas.addEventListener('webglcontextlost', loseContext);
    canvas.addEventListener('webglcontextrestored', restoreContext);
    motion.addEventListener('change', sync);
    document.addEventListener('visibilitychange', sync);
    const link = interactive.current;
    link.addEventListener('focus', refreshStill);
    link.addEventListener('blur', refreshStill);
    link.addEventListener('pointermove', refreshStill);
    link.addEventListener('pointerleave', refreshStill);

    return () => {
      if (animation !== null) cancelAnimationFrame(animation);
      layout.disconnect();
      view.disconnect();
      canvas.removeEventListener('webglcontextlost', loseContext);
      canvas.removeEventListener('webglcontextrestored', restoreContext);
      motion.removeEventListener('change', sync);
      document.removeEventListener('visibilitychange', sync);
      link.removeEventListener('focus', refreshStill);
      link.removeEventListener('blur', refreshStill);
      link.removeEventListener('pointermove', refreshStill);
      link.removeEventListener('pointerleave', refreshStill);
      surface?.dispose();
      sprites?.dispose();
    };
  }, []);

  return (
    <div className="oil-stage" ref={stage}>
      <canvas ref={primary} className="oil-canvas" aria-hidden="true" />
      <canvas ref={fallback} className="oil-canvas oil-sprites" aria-hidden="true" />
      <a ref={interactive} className="oil-link" href="#upload" aria-label="Струя нефти в форме W. Перейти к загрузке"
        onPointerMove={event => {
          event.currentTarget.dataset.glow = String(hitsOil(stage.current, event, current.current));
        }}
        onPointerLeave={event => { event.currentTarget.dataset.glow = 'false'; }}
        onClick={event => {
          if (event.detail && stage.current.dataset.renderer !== 'unavailable' &&
            !hitsOil(stage.current, event, current.current)) event.preventDefault();
        }}>
        <span className="oil-unavailable">К загрузке</span>
      </a>
    </div>
  );
}
