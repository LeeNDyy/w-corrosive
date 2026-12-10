import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { formatNumber, HORIZONS, wallAt, wallRangeAt } from './scenario.js';

const colors = { line: '#61b7eb', axis: '#a0b0c1', grid: '#303a46', range: '#d8a66e38' };
const chartMargins = { left: 49, right: 23, top: 20, bottom: 36 };

function stroke(ctx, x1, y1, x2, y2, color, width = 1) {
  ctx.beginPath();
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();
}

function plot(ctx, width, height, scenario, horizon, active, selectedPoint) {
  const { current, rate, referenceRates } = scenario;
  const { left, right, top, bottom } = chartMargins;
  const floor = height - bottom;
  const end = width - right;
  const slow = Math.min(...referenceRates);
  const fast = Math.max(...referenceRates);
  const endWall = wallAt({ current, rate: fast }, horizon);
  const normalizer = Math.max(1, current);
  const maxLevel = current / normalizer;
  const minLevel = endWall / normalizer;
  const padding = Math.max((maxLevel - minLevel) * 0.13, maxLevel * 0.04);
  const low = Math.max(0, minLevel - padding);
  const high = maxLevel + padding;
  const x = day => left + day / horizon * (end - left);
  const y = wall => top + (high - wall / normalizer) / (high - low) * (floor - top);

  function points(speed) {
    const zero = speed > 0 ? current / speed * 365 : Infinity;
    const days = zero > 0 && zero < horizon ? [0, zero, horizon] : [0, horizon];
    return days.map(day => [x(day), y(wallAt({ current, rate: speed }, day))]);
  }

  ctx.font = '11px ui-monospace, monospace';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';
  for (let index = 0; index <= 4; index += 1) {
    const level = low + (high - low) * index / 4;
    const row = floor - (floor - top) * index / 4;
    stroke(ctx, left, row, end, row, colors.grid);
    ctx.fillStyle = colors.axis;
    ctx.fillText(formatNumber(level * normalizer, 2), left - 10, row, left - 13);
  }

  const ticks = horizon === 365 ? [0, 90, 180, 270, 365] :
    horizon === 180 ? [0, 45, 90, 135, 180] : [0, 30, 60, 90];
  ctx.textAlign = 'center';
  for (const day of ticks) {
    stroke(ctx, x(day), top, x(day), floor, colors.grid);
    ctx.fillStyle = colors.axis;
    ctx.fillText(String(day), x(day), floor + 19);
  }

  const bounds = [...points(slow), ...points(fast).reverse()];
  ctx.beginPath();
  bounds.forEach(([px, py], index) => {
    if (index === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.closePath();
  ctx.fillStyle = colors.range;
  ctx.fill();

  ctx.beginPath();
  points(rate).forEach(([px, py], index) => {
    if (index === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.strokeStyle = colors.line;
  ctx.lineWidth = 3;
  ctx.stroke();

  const pointX = x(active);
  const pointY = y(selectedPoint);
  stroke(ctx, pointX, top, pointX, floor, '#b8c5d278');
  ctx.beginPath();
  ctx.arc(pointX, pointY, 8, 0, Math.PI * 2);
  ctx.fillStyle = '#181b20';
  ctx.fill();
  ctx.beginPath();
  ctx.arc(pointX, pointY, 5, 0, Math.PI * 2);
  ctx.fillStyle = colors.line;
  ctx.fill();
}

function PlotCanvas({ scenario, horizon, active, value, onDay }) {
  const canvas = useRef(null);
  const [size, setSize] = useState({ width: 0, height: 0 });

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize({ width, height });
    });
    observer.observe(canvas.current);
    return () => observer.disconnect();
  }, []);

  useLayoutEffect(() => {
    const { width, height } = size;
    const element = canvas.current;
    if (width <= chartMargins.left + chartMargins.right || height === 0) return;
    const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
    const pixelWidth = Math.round(width * pixelRatio);
    const pixelHeight = Math.round(height * pixelRatio);
    if (element.width !== pixelWidth) element.width = pixelWidth;
    if (element.height !== pixelHeight) element.height = pixelHeight;
    const ctx = element.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    plot(ctx, width, height, scenario, horizon, active, value);
  }, [size, scenario, horizon, active, value]);

  function chooseDay(event) {
    const rect = event.currentTarget.getBoundingClientRect();
    const plotWidth = rect.width - chartMargins.left - chartMargins.right;
    if (plotWidth <= 0) return;
    const position = (event.clientX - rect.left - chartMargins.left) / plotWidth;
    onDay(Math.round(Math.min(1, Math.max(0, position)) * horizon));
  }

  return (
    <canvas
      ref={canvas}
      className="plot-canvas"
      aria-hidden="true"
      onPointerDown={chooseDay}
      onPointerMove={event => {
        if (event.pointerType === 'mouse' || event.buttons === 1) chooseDay(event);
      }}
    />
  );
}

export default function ThicknessChart({ scenario }) {
  const [horizon, setHorizon] = useState(365);
  const [day, setDay] = useState(365);
  const selectedHorizon = scenario.result.scenarios.find(item => item.horizon_days === horizon);
  const value = day === horizon ? selectedHorizon.wall_at_horizon_mm : wallAt(scenario, day);
  const [low, high] = wallRangeAt(scenario, day);

  function selectHorizon(days) {
    setHorizon(days);
    setDay(days);
  }

  return (
    <section className="panel chart-panel" aria-labelledby="chart-title">
      <div className="chart-head">
        <div>
          <h2 id="chart-title">Толщина стенки</h2>
          <div className="plot-legend">
            <span>Толщина при медианной скорости · мм</span>
            <span className="range-label">Диапазон по аналогам · мм</span>
          </div>
        </div>
        <div className="horizon-picker" role="group" aria-label="Горизонт графика">
          {HORIZONS.map(({ days, label }) => (
            <button type="button" key={days} aria-pressed={horizon === days} onClick={() => selectHorizon(days)}>{label}</button>
          ))}
        </div>
      </div>
      <div className="plot-section" key={horizon}>
        <div className="plot-readout">
          <div className="readout-day">{day === 0 ? 'Начало сценария' : `День ${day}`}</div>
          <strong>{formatNumber(value)} <small>мм</small></strong>
          <span className="range-label">По аналогам · {formatNumber(low)}–{formatNumber(high)} мм</span>
        </div>
        <PlotCanvas scenario={scenario} horizon={horizon} active={day} value={value} onDay={setDay} />
      </div>
      <div className="chart-interaction">
        <label htmlFor="plot-day">День сценария</label>
        <input id="plot-day" type="range" min="0" max={horizon} value={day}
          aria-valuetext={`День ${day}, толщина ${formatNumber(value)} мм, диапазон ${formatNumber(low)}–${formatNumber(high)} мм`}
          onChange={event => setDay(Number(event.target.value))} />
      </div>
      <div className="horizon-results">
        {scenario.result.scenarios.map((item, index) => {
          const [min, max] = wallRangeAt(scenario, item.horizon_days);
          return (
            <button type="button" className="horizon-card" data-active={horizon === item.horizon_days}
              key={item.horizon_days} onClick={() => selectHorizon(item.horizon_days)} aria-pressed={horizon === item.horizon_days}>
              <span>{HORIZONS[index].label} <small>· {item.horizon_days} сут.</small></span>
              <strong>{formatNumber(item.wall_at_horizon_mm)} <small>мм</small></strong>
              <span>По аналогам · {formatNumber(min)}–{formatNumber(max)} мм</span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
