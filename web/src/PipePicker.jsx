import React, { useMemo, useState } from 'react';
import { formatNumber } from './scenario.js';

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
          <h1>Выбор трубы</h1>
          <p className="page-description">{records ? `${formatNumber(records.length, 0)} записей в загруженной книге` : 'Загрузите книгу XLSX, чтобы открыть список.'}</p>
        </div>
        {record && <a className="button secondary" href="#analysis">К прогнозу <span aria-hidden="true">↓</span></a>}
      </header>
      {records ? (
        <section className="panel pipe-list" aria-labelledby="pipe-list-title">
          <label className="field-label">
            Идентификатор трубы или код скважины
            <input type="search" value={query} onChange={event => {
              setQuery(event.target.value);
              setLimit(pageSize);
            }} placeholder="Например, N_3756" />
          </label>
          <h2 id="pipe-list-title">{filter ? `Найдено записей · ${formatNumber(matching.length, 0)}` : 'Топ-10 для приоритетной диагностики'}</h2>
          <p className="pipe-list-method">Сначала трубы с меньшей расчётной толщиной через 90 суток. При равенстве учитываются выявленная коррозия и скорость утонения. Ноль — нижняя граница линейной модели. Прогноз есть для {formatNumber(ranked.length, 0)} записей. Риск и срок отказа по XLSX не определяются.</p>
          <ul className="pipe-options">
            {matching.slice(0, limit).map((item, index) => {
              const thickness = wallAt90(item);
              return (
                <li key={item.row} data-selected={record?.row === item.row}>
                  <button type="button" aria-pressed={record?.row === item.row} onClick={() => selectRecord(item.row)}>
                    <span><strong>{!filter && `${index + 1}. `}{item.record}</strong><small>{item.well || 'Код скважины отсутствует'} · строка {item.row}</small></span>
                    <span><strong>{thickness === undefined ? 'Прогноза нет' : `${formatNumber(thickness)} мм через 90 сут.`}</strong>
                      <small>Коррозия · {item.corrosionObserved === null ? 'нет данных' : item.corrosionObserved ? 'выявлена' : 'не выявлена'}</small></span>
                  </button>
                </li>
              );
            })}
          </ul>
          {!matching.length && <p className="workspace-note">{filter ? 'Проверьте идентификатор или код скважины.' : 'Недостаточно данных для рейтинга. Трубы доступны через поиск.'}</p>}
          {matching.length > limit && <button className="button secondary" type="button" onClick={() => setLimit(count => count + pageSize)}>Показать ещё</button>}
        </section>
      ) : <a className="text-button" href="#upload">К загрузке <span aria-hidden="true">↑</span></a>}
    </div>
  );
}
