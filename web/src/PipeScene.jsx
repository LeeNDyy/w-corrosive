import React, { useEffect, useRef } from 'react';
import SurfaceRig from './SurfaceRig.jsx';
import WellCutaway from './WellCutaway.jsx';
import OilFinale from './OilFinale.jsx';
import {
  createCorrosionRenderer,
  createFinaleController,
  createOilFlowRenderer,
  solveIK,
  syncCanvasSize,
} from './pipeAnimation.js';

export default function PipeScene({ children }) {
  const rigRefs = useRef({});
  const pipeRef = useRef(null);
  const flowCanvasRef = useRef(null);
  const corrosionCanvasRef = useRef(null);
  const finaleTrackRef = useRef(null);
  const finaleStickyRef = useRef(null);
  const finaleCanvasRef = useRef(null);
  const qrContentRef = useRef(null);

  useEffect(() => {
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const renderCutawayOil = createOilFlowRenderer();
    const paintPipeCorrosion = createCorrosionRenderer();
    const finale = createFinaleController();

    let elapsed = 0.55;
    let lastNow = null;
    let rafId = null;
    let currentScrollProgress = -1;
    let scrollDirty = true;
    let cachedHeroHeight = window.innerHeight * 0.8;
    let cachedPipeTop = window.innerHeight * 0.6;

    // Ultra-lightweight scroll handler: ZERO DOM reads or canvas work inside scroll!
    function onScroll() {
      scrollDirty = true;
    }

    function flushScroll(clock) {
      scrollDirty = false;
      const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const p = Math.max(0, Math.min(1, window.scrollY / maxScroll));

      finale.updateFromScroll(
        finaleTrackRef.current,
        finaleCanvasRef.current,
        qrContentRef.current,
        finaleStickyRef.current,
        reducedMotion,
        clock,
      );

      if (
        !finale.isTransitioning() &&
        (Math.abs(p - currentScrollProgress) >= 0.025 || p === 0 || p === 1)
      ) {
        currentScrollProgress = p;
        paintPipeCorrosion(corrosionCanvasRef.current, p);
      }
    }

    function updateScene(t, dt) {
      if (scrollDirty) flushScroll(t);

      const omega = (Math.PI * 2) / 3.4;
      const theta = t * omega;
      const stroke = Math.sin(theta);
      const upstrokeVelocity = Math.cos(theta);

      // Only mutate SurfaceRig SVG DOM when hero is visible on screen
      if (window.scrollY < cachedHeroHeight + 120) {
        const refs = rigRefs.current;

        refs.crankGroup?.setAttribute('transform', `translate(186 204) rotate(${((theta * 180) / Math.PI).toFixed(2)})`);
        refs.motorPulley?.setAttribute('transform', `translate(173 219) rotate(${((theta * 3 * 180) / Math.PI).toFixed(1)})`);
        const vaporLift = Math.max(0, upstrokeVelocity);
        refs.vaporWisp?.setAttribute('opacity', (0.08 + vaporLift * 0.42).toFixed(2));
        refs.vaporWisp?.setAttribute('transform', `translate(0 ${(-vaporLift * 5.5).toFixed(2)})`);
        const crankPinX = 186 + Math.cos(theta) * 21;
        const crankPinY = 204 + Math.sin(theta) * 21;
        const beamAngle = -stroke * 0.205;
        refs.walkingBeam?.setAttribute('transform', `translate(244 124) rotate(${((beamAngle * 180) / Math.PI).toFixed(2)})`);
        const tailX = 244 - Math.cos(beamAngle) * 64;
        const tailY = 124 - Math.sin(beamAngle) * 64;
        for (const arm of [refs.pitmanArm, refs.pitmanArmRim]) {
          if (!arm) continue;
          arm.setAttribute('x1', crankPinX.toFixed(2));
          arm.setAttribute('y1', crankPinY.toFixed(2));
          arm.setAttribute('x2', tailX.toFixed(2));
          arm.setAttribute('y2', tailY.toFixed(2));
        }

        const rodTopY = 166 - stroke * 15.5;
        refs.bridleCable?.setAttribute('y1', (124 + Math.sin(beamAngle) * 76).toFixed(2));
        refs.bridleCable?.setAttribute('y2', rodTopY.toFixed(2));
        refs.carrierBar?.setAttribute('y', (rodTopY - 2).toFixed(2));
        refs.polishedRod?.setAttribute('y1', (rodTopY + 1).toFixed(2));

        const needleAngle = -2.2 + (0.5 + 0.5 * stroke) * 1.65;
        refs.gaugeNeedle?.setAttribute('x2', (347 + Math.cos(needleAngle) * 4.8).toFixed(2));
        refs.gaugeNeedle?.setAttribute('y2', (196 + Math.sin(needleAngle) * 4.8).toFixed(2));
        refs.statusLampGlow?.setAttribute('opacity', (0.62 + 0.38 * Math.max(0, upstrokeVelocity)).toFixed(2));

        const alarmPulse = Math.pow(0.5 + 0.5 * Math.sin(t * ((Math.PI * 2) / 1.5)), 1.4);
        refs.alertIcon?.setAttribute('opacity', (0.34 + 0.66 * alarmPulse).toFixed(2));
        refs.alertHalo?.setAttribute('opacity', (0.28 + 0.68 * alarmPulse).toFixed(2));
        refs.alertLed?.setAttribute('opacity', (0.35 + 0.65 * alarmPulse).toFixed(2));
        refs.engAlertRim?.setAttribute('opacity', (0.25 + 0.70 * alarmPulse).toFixed(2));
        refs.engHead?.setAttribute('transform', `translate(102 150) rotate(${(4 - Math.sin(theta * 0.5) * 9).toFixed(1)})`);

        const leverAngle = -0.34 + stroke * 0.40;
        const gripX = 366 + Math.cos(leverAngle) * 45;
        const gripY = 198 + Math.sin(leverAngle) * 45;
        for (const lv of [refs.pumpLever, refs.pumpLeverRim]) {
          if (!lv) continue;
          lv.setAttribute('x2', gripX.toFixed(2));
          lv.setAttribute('y2', gripY.toFixed(2));
        }
        refs.pumpGrip?.setAttribute('cx', gripX.toFixed(2));
        refs.pumpGrip?.setAttribute('cy', gripY.toFixed(2));
        refs.leverLinkRod?.setAttribute('x1', (366 - Math.cos(leverAngle) * 8).toFixed(2));
        refs.leverLinkRod?.setAttribute('y1', (198 - Math.sin(leverAngle) * 8).toFixed(2));

        const push = 0.5 + 0.5 * stroke;
        const hipX = 433 - push * 2.8;
        const hipY = 196 + push * 3.0;
        const shX = 428 - push * 7.2;
        const shY = 165 + push * 5.6;
        const fKneeX = 425 - push * 2.0;
        const fKneeY = 216 + push * 1.8;
        const bKneeX = 443 - push * 1.3;
        const bKneeY = 216 + push * 1.5;

        const frontLegD = `M ${(hipX - 2.5).toFixed(1)} ${hipY.toFixed(1)} L ${fKneeX.toFixed(1)} ${fKneeY.toFixed(1)} L 422 236`;
        refs.workerFrontLeg?.setAttribute('d', frontLegD);
        refs.workerFrontLegRim?.setAttribute('d', frontLegD);
        refs.workerBackLeg?.setAttribute('d', `M ${(hipX + 4.5).toFixed(1)} ${hipY.toFixed(1)} L ${bKneeX.toFixed(1)} ${bKneeY.toFixed(1)} L 448 236`);
        refs.workerTorso?.setAttribute(
          'd',
          `M ${(shX - 5.5).toFixed(1)} ${(shY - 2).toFixed(1)} L ${(shX + 11).toFixed(1)} ${(shY + 1).toFixed(1)} L ${(hipX + 8.5).toFixed(1)} ${(hipY + 1).toFixed(1)} L ${(hipX - 6.5).toFixed(1)} ${(hipY + 1).toFixed(1)} Z`,
        );
        refs.workerStripe?.setAttribute('x1', ((shX + hipX) * 0.5 - 5.5).toFixed(1));
        refs.workerStripe?.setAttribute('y1', ((shY + hipY) * 0.5 - 1).toFixed(1));
        refs.workerStripe?.setAttribute('x2', ((shX + hipX) * 0.5 + 8.5).toFixed(1));
        refs.workerStripe?.setAttribute('y2', ((shY + hipY) * 0.5 + 0.5).toFixed(1));
        refs.workerStripe2?.setAttribute('x1', ((shX + hipX) * 0.5 - 5).toFixed(1));
        refs.workerStripe2?.setAttribute('y1', ((shY + hipY) * 0.5 + 6).toFixed(1));
        refs.workerStripe2?.setAttribute('x2', ((shX + hipX) * 0.5 + 8.5).toFixed(1));
        refs.workerStripe2?.setAttribute('y2', ((shY + hipY) * 0.5 + 7.5).toFixed(1));
        refs.workerHead?.setAttribute(
          'transform',
          `translate(${(shX - 1.5 - push * 1.2).toFixed(1)} ${(shY - 13.5).toFixed(1)}) rotate(${(-push * 9.5).toFixed(1)})`,
        );

        const frontIK = solveIK(shX, shY + 2, gripX, gripY, 18.5, 18.5, -1);
        const fArmD = `M ${shX.toFixed(1)} ${(shY + 2).toFixed(1)} L ${frontIK.ex.toFixed(1)} ${frontIK.ey.toFixed(1)} L ${gripX.toFixed(1)} ${gripY.toFixed(1)}`;
        refs.workerFrontArm?.setAttribute('d', fArmD);
        refs.workerFrontArmRim?.setAttribute('d', fArmD);
        const backIK = solveIK(shX + 4, shY + 1, gripX + 2, gripY - 1, 18, 18, -1);
        refs.workerBackArm?.setAttribute(
          'd',
          `M ${(shX + 4).toFixed(1)} ${(shY + 1).toFixed(1)} L ${backIK.ex.toFixed(1)} ${backIK.ey.toFixed(1)} L ${(gripX + 2).toFixed(1)} ${(gripY - 1).toFixed(1)}`,
        );
        refs.workerHand?.setAttribute('cx', gripX.toFixed(1));
        refs.workerHand?.setAttribute('cy', gripY.toFixed(1));

        const glintPos = ((t * 0.09) % 1.6) - 0.3;
        refs.skyWGlint?.setAttribute('x1', (glintPos - 0.16).toFixed(3));
        refs.skyWGlint?.setAttribute('x2', (glintPos + 0.16).toFixed(3));
      }

      // Cutaway pipe oil flow: ONLY paint visible viewport slice, skip 100% when covered by black oil finale
      if (!finale.isOpaque() && flowCanvasRef.current) {
        const visTop = window.scrollY - cachedPipeTop - 40;
        const visBottom = visTop + window.innerHeight + 80;
        renderCutawayOil(flowCanvasRef.current, dt, upstrokeVelocity, -stroke * 0.5, visTop, visBottom);
      }

      // 60 FPS reversible blowout & W-confetti sprites
      finale.stepAndRender(finaleCanvasRef.current, qrContentRef.current, finaleStickyRef.current, dt, t);
    }

    let lastWidth = window.innerWidth;

    function resizeAll(widthChanged = true) {
      const heroEl = document.getElementById('home');
      cachedHeroHeight = heroEl ? heroEl.offsetHeight : window.innerHeight * 0.7;
      cachedPipeTop = pipeRef.current ? pipeRef.current.offsetTop : cachedHeroHeight * 0.9;

      const flowResized = syncCanvasSize(flowCanvasRef.current, 1);
      const corrResized = syncCanvasSize(corrosionCanvasRef.current, 1);
      if (widthChanged) {
        const finaleDpr = window.innerWidth >= 1100 ? 1 : 1.15;
        syncCanvasSize(finaleCanvasRef.current, finaleDpr);
        finale.render(finaleCanvasRef.current, qrContentRef.current, finaleStickyRef.current, elapsed);
      }

      if (corrResized || widthChanged) {
        paintPipeCorrosion(corrosionCanvasRef.current, Math.max(0, currentScrollProgress));
      }
      // Immediately repaint flow canvas in the same frame so resizing never flashes an empty pipe
      if (flowResized && !finale.isOpaque() && flowCanvasRef.current) {
        const visTop = window.scrollY - cachedPipeTop - 40;
        const visBottom = visTop + window.innerHeight + 80;
        renderCutawayOil(flowCanvasRef.current, 0, 0, 0, visTop, visBottom);
      }
      scrollDirty = true;
    }

    let resizeTimer = null;
    function queueBodyResize() {
      const widthChanged = window.innerWidth !== lastWidth;
      lastWidth = window.innerWidth;
      if (resizeTimer) clearTimeout(resizeTimer);
      // Wait for CSS disclosure / layout transitions (320ms) to finish before resizing tall pipe canvases
      resizeTimer = window.setTimeout(() => resizeAll(widthChanged), widthChanged ? 80 : 380);
    }

    const ro = new ResizeObserver(queueBodyResize);
    if (finaleCanvasRef.current) ro.observe(finaleCanvasRef.current);
    ro.observe(document.body);

    window.addEventListener('scroll', onScroll, { passive: true });
    resizeAll(true);
    flushScroll(elapsed);
    updateScene(elapsed, 0.016);

    function frame(now) {
      if (lastNow === null) lastNow = now;
      const dt = Math.min((now - lastNow) / 1000, 0.05);
      lastNow = now;
      elapsed += dt;
      updateScene(elapsed, dt);
      rafId = requestAnimationFrame(frame);
    }

    if (!reducedMotion) {
      rafId = requestAnimationFrame(frame);
    }

    return () => {
      if (rafId !== null) cancelAnimationFrame(rafId);
      if (resizeTimer) clearTimeout(resizeTimer);
      window.removeEventListener('scroll', onScroll);
      ro.disconnect();
    };
  }, []);

  return (
    <main className="scene-root">
      <SurfaceRig rigRefs={rigRefs} />

      <WellCutaway
        pipeRef={pipeRef}
        flowCanvasRef={flowCanvasRef}
        corrosionCanvasRef={corrosionCanvasRef}
      />

      <section className="subsurface-stage intro-stage" aria-label="Как работает сервис">
        <div className="split-grid">
          <div className="editorial-block left">
            <h1>Как меняется стенка НКТ</h1>
            <p>
              По термобарике, CO₂ и химии воды из XLSX сервис рассчитывает физическую скорость
              коррозии и оценивает риск гибридной моделью TabPFN v2.
            </p>
          </div>
          <div className="editorial-block right">
            <h2>Горизонт расчёта</h2>
            <p>
              Выберите трубу по идентификатору НКТ или коду скважины. На графике можно сравнить
              остаточную толщину через 3, 6 и 12 месяцев.
            </p>
          </div>
        </div>
      </section>

      {children}

      <OilFinale
        finaleTrackRef={finaleTrackRef}
        finaleStickyRef={finaleStickyRef}
        finaleCanvasRef={finaleCanvasRef}
        qrContentRef={qrContentRef}
      />
    </main>
  );
}
