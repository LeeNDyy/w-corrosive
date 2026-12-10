import React from 'react';

export function PipeInterior() {
  return (
    <span className="cutaway-casing" aria-hidden="true">
      <span className="cutaway-tubing">
        {[11, 23, 35, 47, 59, 71, 83, 93].map(top => <i key={top} style={{ top: top + '%' }} />)}
      </span>
      <span className="cutaway-inflow">
        <i /><i /><i /><i /><i />
      </span>
    </span>
  );
}

export default function WellCutaway() {
  return (
    <section className="underground" aria-label="Проект и условный разрез скважины">
      <div className="underground-layout">
        <div className="underground-copy purpose">
          <h1>Как меняется стенка НКТ</h1>
          <p>Скорость утонения зависит от состава среды, материала трубы и режима эксплуатации. Прототип показывает, как со временем меняется толщина стенки.</p>
          <div className="ground-insight">
            <h2>Остаточная толщина</h2>
            <p>Это толщина после модельной потери металла. График показывает оценку по медианной скорости и диапазон по скоростям похожих скважин.</p>
          </div>
        </div>
        <div className="cutaway-tags" aria-label="Разрез обсадной колонны и НКТ">
          <span className="cutaway-tag tag-casing">Обсадная колонна</span>
          <span className="cutaway-tag tag-tubing">НКТ</span>
        </div>
        <div className="underground-copy capabilities">
          <h2>От датасета к графику</h2>
          <dl>
            <div><dt>Выберите запись трубы</dt><dd>Найдите идентификатор трубы или код скважины в загруженной книге.</dd></div>
            <div><dt>Получите оценку скорости</dt><dd>Прототип подбирает скважины с похожим составом среды и режимом эксплуатации.</dd></div>
            <div><dt>Сравните горизонты</dt><dd>График показывает остаточную толщину через 3, 6 и 12 месяцев.</dd></div>
          </dl>
        </div>
      </div>
    </section>
  );
}
