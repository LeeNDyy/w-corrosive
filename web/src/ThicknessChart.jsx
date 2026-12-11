import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  CRITICAL_THINNING_PERCENT,
  criticalWallLimit,
  formatNumber,
  HORIZONS,
  thinningPercentAt,
  wallAt,
  wallRangeAt,
} from './scenario.js';

const colors = {
  line: '#d9ab68',
  limit: '#e86854',
  axis: '#cbc3b2',
  grid: 'rgba(236, 226, 205, 0.11)',
  range: 'rgba(217, 171, 104, 0.18)',
  cursor: 'rgba(236, 226, 205, 0.34)',
};
const chartMargins = { left: 50, right: 22, top: 20, bottom: 38 };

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
  const limit = scenario.limit ?? criticalWallLimit(current);
  const pctLabel = scenario.criticalThinningPercent ?? CRITICAL_THINNING_PERCENT;
  const { left, right, top, bottom } = chartMargins;
  const floor = height - bottom;
  const end = width - right;
  const slow = Math.min(...referenceRates);
  const fast = Math.max(...referenceRates);
  const endWall = wallAt({ current, rate: fast }, horizon);
  const normalizer = Math.max(1, current);
  const maxLevel = current / normalizer;
  const minVal = limit != null ? Math.min(endWall, limit) : endWall;
  const minLevel = minVal / normalizer;
  const padding = Math.max((maxLevel - minLevel) * 0.13, maxLevel * 0.05);
  const low = Math.max(0, minLevel - padding);
  const high = maxLevel + padding;
  const x = day => left + (day / horizon) * (end - left);
  const y = wall => top + ((high - wall / normalizer) / (high - low)) * (floor - top);

  function points(speed) {
    const zero = speed > 0 ? (current / speed) * 365 : Infinity;
    const days = zero > 0 && zero < horizon ? [0, zero, horizon] : [0, horizon];
    return days.map(day => [x(day), y(wallAt({ current, rate: speed }, day))]);
  }

  ctx.font = '11.5px "JetBrains Mono", "IBM Plex Sans", monospace';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';
  for (let index = 0; index <= 4; index += 1) {
    const level = low + ((high - low) * index) / 4;
    const row = floor - ((floor - top) * index) / 4;
    stroke(ctx, left, row, end, row, colors.grid);
    ctx.fillStyle = colors.axis;
    ctx.fillText(formatNumber(level * normalizer, 2), left - 10, row, left - 13);
  }

  const ticks =
    horizon === 365
      ? [0, 90, 180, 270, 365]
      : horizon === 180
        ? [0, 45, 90, 135, 180]
        : [0, 30, 60, 90];
  ctx.textAlign = 'center';
  for (const day of ticks) {
    ctx.fillStyle = colors.axis;
    ctx.fillText(`${day} сут`, x(day), floor + 22);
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

  // Expert 12% critical wall-thinning threshold line (s_min = 0.88 * s0)
  if (limit != null && limit > 0) {
    const limitY = y(limit);
    if (limitY >= top && limitY <= floor) {
      ctx.save();
      ctx.setLineDash([6, 4]);
      stroke(ctx, left, limitY, end, limitY, colors.limit, 1.5);
      ctx.restore();
      ctx.save();
      ctx.font = '11px "JetBrains Mono", "IBM Plex Sans", monospace';
      ctx.fillStyle = colors.limit;
      ctx.textAlign = 'right';
      ctx.textBaseline = 'bottom';
      ctx.fillText(`−${pctLabel}% · ${formatNumber(limit)} мм`, end - 4, limitY - 5);
      ctx.restore();
    }
  }

  ctx.beginPath();
  points(rate).forEach(([px, py], index) => {
    if (index === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.strokeStyle = colors.line;
  ctx.lineWidth = 2.6;
  ctx.stroke();

  const pointX = x(active);
  const pointY = y(selectedPoint);
  stroke(ctx, pointX, top, pointX, floor, colors.cursor);
  ctx.beginPath();
  ctx.arc(pointX, pointY, 6, 0, Math.PI * 2);
  ctx.fillStyle = '#12110e';
  ctx.fill();
  ctx.beginPath();
  ctx.arc(pointX, pointY, 4.2, 0, Math.PI * 2);
  ctx.fillStyle = limit != null && selectedPoint <= limit ? colors.limit : colors.line;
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
  const lossPct = thinningPercentAt(scenario, day);
  const limit = scenario.limit ?? criticalWallLimit(scenario.current);
  const pctLimit = scenario.criticalThinningPercent ?? CRITICAL_THINNING_PERCENT;
  const [low, high] = wallRangeAt(scenario, day);

  function selectHorizon(days) {
    setHorizon(days);
    setDay(days);
  }

  return (
    <div className="chart-region" aria-labelledby="chart-title">
      <div className="chart-meta">
        <div>
          <strong id="chart-title">Остаточная толщина стенки</strong>
          <span className="chart-sub">
            {day === 0 ? 'Начало сценария' : `День ${day}`}:{' '}
            <b className={`readout-inline${limit != null && value <= limit ? ' is-crit' : ''}`}>
              {formatNumber(value)} мм (−{formatNumber(lossPct, 1)}%)
            </b>{' '}
            · критический порог −{pctLimit}% ({formatNumber(limit)} мм) · аналоги {formatNumber(low)}–{formatNumber(high)} мм
          </span>
        </div>

        <div className="horizon-picker" role="group" aria-label="Горизонт графика">
          {HORIZONS.map(({ days, label }) => (
            <button
              type="button"
              key={days}
              aria-pressed={horizon === days}
              onClick={() => selectHorizon(days)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <PlotCanvas scenario={scenario} horizon={horizon} active={day} value={value} onDay={setDay} />

      <div className="chart-interaction">
        <label htmlFor="plot-day">День сценария</label>
        <input
          id="plot-day"
          type="range"
          min="0"
          max={horizon}
          value={day}
          aria-valuetext={`День ${day}, толщина ${formatNumber(value)} мм, потеря ${formatNumber(lossPct, 1)}%, диапазон ${formatNumber(low)}–${formatNumber(high)} мм`}
          onChange={event => setDay(Number(event.target.value))}
        />
      </div>

      <div className="horizon-results">
        {scenario.result.scenarios.map((item, index) => {
          const [min, max] = wallRangeAt(scenario, item.horizon_days);
          const exceeds = item.reaches_limit_by_horizon_under_assumptions;
          return (
            <button
              type="button"
              className="horizon-cell"
              data-active={horizon === item.horizon_days}
              key={item.horizon_days}
              onClick={() => selectHorizon(item.horizon_days)}
            >
              <span>
                {HORIZONS[index].label}
                {exceeds ? ` · > ${pctLimit}%` : ''}
              </span>
              <strong className={exceeds ? 'is-crit' : ''}>
                {formatNumber(item.wall_at_horizon_mm)} мм
              </strong>
              <small>
                от {formatNumber(min)} до {formatNumber(max)} мм
              </small>
            </button>
          );
        })}
      </div>
    </div>
  );
}
