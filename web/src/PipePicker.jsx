import React, { useMemo, useState } from 'react';
import { corrosionLabel, formatNumber } from './scenario.js';

const wallAt90 = record => record.forecast?.result.scenarios[0].wall_at_horizon_mm;
const pageSize = 20;

export default function PipePicker({ records, record, selectRecord }) {
  const [query, setQuery] = useState('');
  const [limit, setLimit] = useState(pageSize);
  const ranked = useMemo(() => (records ?? []).filter(item => item.forecast).sort((a, b) =>
    wallAt90(a) - wallAt90(b) ||
    Number(b.corrosionObserved === true) - Number(a.corrosionObserved === true) ||
    b.forecast.rate - a.forecast.rate || a.row - b.row), [records]);
  const top = ranked.slice(0, 10);
  const filter = query.trim().toLocaleUpperCase('ru-RU');
  const matching = filter ? records?.filter(item => [item.record, item.well].some(
    value => value.toLocaleUpperCase('ru-RU').includes(filter),
  )) ?? [] : top;

  return (
    <div className="workspace pipe-picker">
      <header className="page-heading">
        <div>
          <h1>Выбор НКТ</h1>
          <p className="page-description">{records ? `${formatNumber(records.length, 0)} записей в загруженной книге` : 'Загрузите книгу XLSX, чтобы открыть список.'}</p>
        </div>
        {record && (
          <div className="pipe-selection">
            <span>Выбрана запись <strong>{record.record}</strong></span>
            <a className="button secondary" href="#analysis">К прогнозу</a>
          </div>
        )}
      </header>
      {records ? (
        <section className="panel pipe-list" aria-labelledby="pipe-list-title">
          <label className="field-label">
            Идентификатор НКТ или код скважины
            <input type="search" value={query} onChange={event => {
              setQuery(event.target.value);
              setLimit(pageSize);
            }} placeholder="Например, N_3756" />
          </label>
          <h2 id="pipe-list-title" aria-live="polite">{filter ? `Найдено записей: ${formatNumber(matching.length, 0)}` : 'Топ-10 для приоритетной диагностики'}</h2>
          <details className="pipe-list-method">
            <summary>Как построен рейтинг</summary>
            <p>Рейтинг начинается с наименьшей расчётной толщины через 90 суток. При равной толщине учитываются факт коррозии из книги и скорость утонения. Минимум линейной модели равен нулю. Прогноз доступен для {formatNumber(ranked.length, 0)} записей. Риск и срок отказа по XLSX не определяются.</p>
          </details>
          {matching.length > 0 && (
            <div className="pipe-columns" aria-hidden="true">
              <span>НКТ и скважина</span><span>Толщина через 90 суток</span><span>Наличие коррозии на трубе</span>
            </div>
          )}
          <ul className="pipe-options">
            {matching.slice(0, limit).map((item, index) => {
              const thickness = wallAt90(item);
              return (
                <li key={item.row} data-selected={record?.row === item.row}>
                  <button type="button" aria-pressed={record?.row === item.row} onClick={() => selectRecord(item.row)}>
                    <span className="pipe-identity">
                      {!filter && <span className="pipe-rank"><span className="visually-hidden">Место </span>{index + 1}</span>}
                      <span>
                        <strong>{item.record}</strong>
                        <small>{item.well || 'Без кода скважины'}, строка {item.row}</small>
                      </span>
                    </span>
                    <span className="pipe-thickness">
                      <span className="visually-hidden">Через 90 суток: </span>
                      {thickness === undefined ? 'Прогноза нет' : `${formatNumber(thickness)} мм`}
                    </span>
                    <span className="pipe-observation">
                      <span className="visually-hidden">Наличие коррозии на трубе: </span>
                      {corrosionLabel(item.corrosionObserved)}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
          {!matching.length && <p className="workspace-note">{filter ? 'Проверьте идентификатор или код скважины.' : 'Недостаточно данных для рейтинга. НКТ доступны через поиск.'}</p>}
          {matching.length > limit && <button className="button secondary" type="button" onClick={() => setLimit(count => count + pageSize)}>Показать ещё</button>}
        </section>
      ) : <a className="text-button" href="#upload">К загрузке</a>}
    </div>
  );
}
