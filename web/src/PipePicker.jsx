import React, { useMemo, useState } from 'react';
import { CRITICAL_THINNING_PERCENT, corrosionLabel, formatNumber } from './scenario.js';
import SmoothDisclosure from './SmoothDisclosure.jsx';

const scenario90 = record => record.forecast?.result?.scenarios?.[0];
const wallAt90 = record => scenario90(record)?.wall_at_horizon_mm;
const TOP_COUNT = 15;
const PAGE_SIZE = 20;

export default function PipePicker({ records, record, selectRecord }) {
  const [query, setQuery] = useState('');
  const [limit, setLimit] = useState(PAGE_SIZE);

  const ranked = useMemo(
    () =>
      (records ?? [])
        .filter(item => item.forecast)
        .sort(
          (a, b) =>
            wallAt90(a) - wallAt90(b) ||
            Number(b.corrosionObserved === true) - Number(a.corrosionObserved === true) ||
            b.forecast.rate - a.forecast.rate ||
            a.row - b.row,
        ),
    [records],
  );

  const top = useMemo(() => ranked.slice(0, TOP_COUNT), [ranked]);
  const filter = query.trim().toLocaleUpperCase('ru-RU');
  const matching = useMemo(() => {
    if (!filter) return top;
    return (
      records?.filter(item =>
        [item.record, item.well, item.field]
          .filter(Boolean)
          .some(value => String(value).toLocaleUpperCase('ru-RU').includes(filter)),
      ) ?? []
    );
  }, [filter, records, top]);

  // Initial empty state (before XLSX upload): unified split-grid frameless rounded-blur cards around the open pipe
  if (!records) {
    return (
      <div className="split-grid">
        <div className="editorial-block left">
          <h2 id="pipe-list-title">Трубы в зоне риска</h2>
          <p>
            После загрузки книги Excel здесь откроется топ-{TOP_COUNT} НКТ с наибольшим риском
            утонения стенки на ближайшие 90 дней.
          </p>
        </div>
        <div className="editorial-block right empty-action-card">
          <div>
            <strong>Список ожидает таблицу</strong>
            <span className="file-meta">Топ-{TOP_COUNT} · поиск по номеру НКТ и скважине</span>
            <p>Загрузите файл XLSX выше, чтобы построить рейтинг и выбрать скважину.</p>
          </div>
          <a className="btn stone-btn" href="#upload">
            Перейти к загрузке
          </a>
        </div>
      </div>
    );
  }

  const subtitle = filter
    ? `Найдено записей: ${formatNumber(matching.length, 0)} из ${formatNumber(records.length, 0)}`
    : `Топ-${TOP_COUNT} по риску утонения стенки за 90 дней (порог −${CRITICAL_THINNING_PERCENT}%) · всего ${formatNumber(records.length, 0)} записей`;

  return (
    <div className="swiss-sheet nkt-sheet">
      <div className="sheet-head">
        <div>
          <h2 id="pipe-list-title">Трубы в зоне риска</h2>
          <p aria-live="polite">{subtitle}</p>
        </div>

        <div className="sheet-actions">
          <input
            className="search-input"
            type="search"
            value={query}
            onChange={event => {
              setQuery(event.target.value);
              setLimit(PAGE_SIZE);
            }}
            placeholder="Поиск по НКТ или скважине"
            aria-label="Поиск по номеру НКТ или скважине"
          />
          {record && (
            <a className="btn stone-btn" href="#analysis">
              Аналитика · {record.record}
            </a>
          )}
        </div>
      </div>

      {matching.length > 0 && (
        <div className="nkt-cols" aria-hidden="true">
          <span>№</span>
          <span>Номер НКТ</span>
          <span>Скважина · Месторождение</span>
          <span>Сейчас</span>
          <span>Через 90 дн.</span>
          <span>Износ / год</span>
          <span>Коррозия</span>
        </div>
      )}

      <ul className="nkt-list">
        {matching.slice(0, limit).map((item, index) => {
          const sc90 = scenario90(item);
          const d90 = sc90?.wall_at_horizon_mm;
          const isSelected = record?.row === item.row;
          const isCritical = Boolean(sc90?.reaches_limit_by_horizon_under_assumptions);
          const wellParts = [
            item.well ? `Скв. ${item.well}` : 'Без кода скважины',
            item.field || null,
          ].filter(Boolean);

          return (
            <li key={item.row}>
              <button
                type="button"
                className="nkt-row-btn"
                data-active={isSelected}
                aria-pressed={isSelected}
                onClick={() => selectRecord(item.row)}
              >
                <span className="rank">
                  {!filter ? String(index + 1).padStart(2, '0') : `·${item.row}`}
                </span>
                <span className="id">{item.record}</span>
                <span className="well">{wellParts.join(' · ')}</span>
                <span className="num">
                  {item.thickness == null ? '—' : `${formatNumber(item.thickness)} мм`}
                </span>
                <span className={`num${isCritical ? ' crit' : ''}`}>
                  {d90 === undefined ? '—' : `${formatNumber(d90)} мм`}
                </span>
                <span className="num">
                  {item.forecast ? `${formatNumber(item.forecast.rate)} мм/год` : '—'}
                </span>
                <span className={`obs${item.corrosionObserved === true ? ' is-yes' : ''}`}>
                  {corrosionLabel(item.corrosionObserved)}
                </span>
              </button>
            </li>
          );
        })}
      </ul>

      {!matching.length && (
        <p className="sheet-empty">
          {filter
            ? 'По запросу ничего не найдено. Проверьте номер НКТ или код скважины.'
            : 'Недостаточно данных для рейтинга. Трубы доступны через поиск.'}
        </p>
      )}

      <div className="sheet-footer">
        {matching.length > limit && (
          <button
            type="button"
            className="btn stone-btn"
            onClick={() => setLimit(count => count + PAGE_SIZE)}
          >
            Показать ещё
          </button>
        )}

        <SmoothDisclosure title="Как построен рейтинг">
          <p>
            Рейтинг начинается с наименьшей расчётной толщины через 90 суток. При равной толщине
            учитываются факт коррозии из книги и скорость утонения. Минимум линейной модели равен
            нулю. Прогноз доступен для {formatNumber(ranked.length, 0)} записей. Риск и срок
            отказа по XLSX не определяются.
          </p>
        </SmoothDisclosure>
      </div>
    </div>
  );
}
