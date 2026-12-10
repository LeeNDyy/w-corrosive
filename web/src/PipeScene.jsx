import React, { useEffect, useRef, useState } from 'react';
import OilBurst from './OilBurst.jsx';
import WellCutaway, { PipeInterior } from './WellCutaway.jsx';

const stops = ['home', 'upload', 'pipes', 'analysis', 'business'];
const stageLabels = { home: 'началу', upload: 'загрузке датасета', pipes: 'выбору трубы', analysis: 'аналитике', business: 'бизнес-эффекту' };
const nextStop = stage => stops[(stops.indexOf(stage) + 1) % stops.length];

export default function PipeScene({ route, children }) {
  const [oilVisible, setOilVisible] = useState(false);
  const [assetLoaded, setAssetLoaded] = useState(false);
  const landing = useRef(null);
  const surface = useRef(null);

  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setOilVisible(true);
      return;
    }
    const timer = window.setTimeout(() => setOilVisible(true), 390);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    const root = landing.current;
    const stage = surface.current;
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    let frame = null;

    function update() {
      frame = null;
      const { top } = root.getBoundingClientRect();
      const travel = -top / Math.max(1, stage.clientHeight);
      const progress = Math.max(0, Math.min(1, (travel - .08) / .76));
      const reveal = motion.matches ? Number(progress >= .5) : progress * progress * (3 - 2 * progress);
      root.style.setProperty('--cutaway', reveal);
      stage.dataset.oilHidden = travel >= .65 ? 'true' : 'false';
    }

    function queueUpdate() {
      if (frame === null) frame = requestAnimationFrame(update);
    }

    window.addEventListener('scroll', queueUpdate, { passive: true });
    window.addEventListener('resize', queueUpdate);
    motion.addEventListener('change', queueUpdate);
    update();
    return () => {
      window.removeEventListener('scroll', queueUpdate);
      window.removeEventListener('resize', queueUpdate);
      motion.removeEventListener('change', queueUpdate);
      if (frame !== null) cancelAnimationFrame(frame);
    };
  }, []);

  const next = nextStop(route);
  function followPipe(event) {
    if (!event.detail || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const clickedStage = stops.findLast(id => document.getElementById(id).getBoundingClientRect().top <= event.clientY);
    const destination = nextStop(clickedStage ?? route);
    if (destination !== next) {
      event.preventDefault();
      if (window.location.hash === `#${destination}`) document.getElementById(destination).scrollIntoView();
      else window.location.hash = destination;
    }
  }

  return (
    <main className="landing" ref={landing} id="main-content" tabIndex={-1}>
      <section ref={surface} id="home" tabIndex={-1} className={`hero ${oilVisible ? 'hero-oil-visible' : ''}`}
        aria-label="Интерактивная сцена с трубой и выбросом нефти">
        {oilVisible && <OilBurst />}
      </section>
      <a className={`pipe-link ${assetLoaded ? 'has-asset' : ''}`} href={`#${next}`} onClick={followPipe}
        aria-label={`Труба. Перейти к ${stageLabels[next]}`}>
        <PipeInterior />
        <span className="pipe-shell" aria-hidden="true" />
        <img className="pipe-image" alt="" src="/nkt-steel.webp" onLoad={() => setAssetLoaded(true)} draggable={false} />
      </a>
      <WellCutaway />
      <div className="depth-bridge" aria-hidden="true" />
      {children}
    </main>
  );
}
