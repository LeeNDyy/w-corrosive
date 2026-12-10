import React from 'react';
import { formatNumber } from './scenario.js';
import './business.css';

const value = (number, unit) => number == null ? 'Нет данных' : `${formatNumber(number, 3)} ${unit}`;

export default function BusinessPage({ records, record }) {
  const oilRate = record?.liquidRate != null && record.waterCut != null
    ? record.liquidRate * ((100 - record.waterCut) / 100) : null;

  return (
    <div className="workspace business-page">
      <header className="page-heading business-heading">
        <div>
          <h1>Бизнес-эффект</h1>
          <p className="page-description">{record ? `${record.record} · скважина ${record.well || 'без кода'}` : 'Сравнение последствий своевременного обслуживания и бездействия.'}</p>
        </div>
        <a className="button secondary" href={records ? '#pipes' : '#upload'}>{records ? 'К выбору трубы' : 'К загрузке'} <span aria-hidden="true">↑</span></a>
      </header>
      {record ? (
        <>
          <section className="panel business-production" aria-labelledby="production">
            <h2 id="production">Производственные данные</h2>
            <dl className="forecast-facts">
              <div><dt>Средний дебит жидкости</dt><dd>{value(record.liquidRate, 'м³')}</dd></div>
              <div><dt>Обводнённость</dt><dd>{value(record.waterCut, '%')}</dd></div>
              <div><dt>Дебит нефти по обводнённости</dt><dd>{value(oilRate, 'м³')}</dd></div>
            </dl>
            <p className="workspace-note">Дебит нефти равен дебиту жидкости × (1 − обводнённость / 100). В словаре XLSX суточный период указан как типичный. Для конкретной записи его нужно подтвердить.</p>
          </section>
          <div className="business-scenarios">
            <section className="panel" aria-labelledby="planned-scenario">
              <h2 id="planned-scenario">Своевременное обслуживание</h2>
              <ul>
                <li>Диагностика, плановый ремонт или замена · стоимость отсутствует в XLSX</li>
                <li>Плановый простой · продолжительность отсутствует в XLSX</li>
              </ul>
            </section>
            <section className="panel" aria-labelledby="failure-scenario">
              <h2 id="failure-scenario">Бездействие и возможный отказ</h2>
              <ul>
                <li>Вероятность отказа · по XLSX не определяется</li>
                <li>Аварийный ремонт и вынужденный простой · стоимость и продолжительность отсутствуют в XLSX</li>
              </ul>
            </section>
          </div>
          <p className="message business-status">Для расчёта экономии нужны тарифы на работы, периоды простоя и маржа добычи по скважине. Для ожидаемых затрат при бездействии также нужна оценка риска отказа.</p>
        </>
      ) : <p className="message">Выберите трубу, чтобы увидеть производственные показатели её скважины.</p>}
    </div>
  );
}
