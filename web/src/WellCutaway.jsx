import React from 'react';

export function PipeInterior() {
  return (
    <span className="cutaway-casing" aria-hidden="true">
      <span className="cutaway-tubing" />
      <span className="cutaway-perforations" />
    </span>
  );
}

export default function WellCutaway() {
  return (
    <section className="underground" aria-label="Проект и условный разрез скважины">
      <div className="underground-layout">
        <div className="underground-copy purpose">
          <h1>Как меняется стенка НКТ</h1>
          <p>По параметрам из XLSX сервис подбирает похожие скважины. Их скорости утонения дают диапазон остаточной толщины НКТ.</p>
        </div>
        <div className="underground-copy capabilities">
          <h2>Горизонт расчёта</h2>
          <p>Выберите трубу по идентификатору НКТ или коду скважины. На графике можно сравнить остаточную толщину через 3, 6 и 12 месяцев.</p>
        </div>
      </div>
    </section>
  );
}
