import React, { useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import PipeScene from './PipeScene.jsx';
import PipePicker from './PipePicker.jsx';
import ThicknessChart from './ThicknessChart.jsx';
import { corrosionLabel, formatNumber, wallAt } from './scenario.js';
import './style.css';
import './descent.css';

const pages = [
  { route: 'home', title: 'Главная' },
  { route: 'upload', title: 'Загрузка' },
  { route: 'pipes', title: 'НКТ' },
  { route: 'analysis', title: 'Аналитика' },
  { route: 'finale', title: 'Финал' },
];
const MAX_FILE_BYTES = 20 * 1024 * 1024;
const routeFromHash = () => pages.find(page => `#${page.route}` === window.location.hash)?.route;

if ('scrollRestoration' in window.history) window.history.scrollRestoration = 'manual';

async function post(path, body, contentType) {
  let response;
  try {
    response = await fetch(path, { method: 'POST', headers: { 'Content-Type': contentType }, body });
  } catch {
    throw new Error('Сервер недоступен. Проверьте, запущен ли локальный сервер.');
  }
  if (!response.headers.get('Content-Type')?.includes('application/json')) {
    throw new Error('Сервер не вернул данные. Откройте сайт через локальный сервер Python.');
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Запрос не выполнен.');
  return data;
}

function Navigation({ route, atTop }) {
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <div className="nav-shell" data-at-top={atTop} data-menu-open={menuOpen}>
      <button
        className="nav-toggle"
        type="button"
        aria-controls="site-navigation"
        aria-expanded={menuOpen}
        onClick={() => setMenuOpen(open => !open)}
      >
        Разделы
      </button>
      <header className="topbar" id="site-navigation">
        <a
          className="brand"
          href="#home"
          aria-label="Прогноз НКТ. Главная"
          onClick={() => setMenuOpen(false)}
        >
          Прогноз НКТ
        </a>
        <nav className="navigation" aria-label="Разделы сайта">
          {pages.map(page => (
            <a
              href={`#${page.route}`}
              key={page.route}
              aria-current={page.route === route ? 'location' : undefined}
              onClick={() => setMenuOpen(false)}
            >
              {page.title}
            </a>
          ))}
        </nav>
      </header>
    </div>
  );
}

function UploadSection({ file, records, selectFile, loadCatalog, busy, error }) {
  const [dragging, setDragging] = useState(false);
  const fileInput = useRef(null);

  const stats = useMemo(() => {
    if (!records) return null;
    const corroded = records.filter(item => item.corrosionObserved === true).length;
    return { total: records.length, corroded };
  }, [records]);

  return (
    <div className="split-grid">
      <div className="editorial-block left upload-card-left">
        <h2>Данные скважины</h2>
        <p>
          Загрузите книгу Excel с параметрами НКТ. После проверки откроется полный список
          критических труб.
        </p>
        <div className="inline-figures">
          {stats ? (
            <>
              <div>
                <span>Записей в книге</span>
                <strong>{formatNumber(stats.total, 0)}</strong>
              </div>
              <div>
                <span>С коррозией</span>
                <strong className="warn">{formatNumber(stats.corroded, 0)}</strong>
              </div>
            </>
          ) : (
            <>
              <div>
                <span>Формат книги</span>
                <strong>XLSX</strong>
              </div>
              <div>
                <span>Лимит файла</span>
                <strong>20 МБ</strong>
              </div>
            </>
          )}
        </div>
      </div>

      <form
        className="editorial-block right upload-drop-card"
        data-dragging={dragging}
        onSubmit={loadCatalog}
        aria-label="Загрузка книги Excel"
        onDragOver={event => {
          event.preventDefault();
          if (!busy) setDragging(true);
        }}
        onDragLeave={event => {
          if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
        }}
        onDrop={event => {
          event.preventDefault();
          setDragging(false);
          if (!busy && event.dataTransfer.files.length) selectFile(event.dataTransfer.files[0]);
        }}
      >
        <div>
          <strong>{file ? file.name : 'Книга Excel (.xlsx)'}</strong>
          <span className="file-meta">
            {file
              ? `XLSX · ${formatNumber(file.size / 1024, 0)} КБ · готов к расчёту`
              : 'XLSX · параметры НКТ · до 20 МБ'}
          </span>
          <p>Перетащите файл сюда или выберите таблицу на компьютере.</p>
        </div>

        <input
          ref={fileInput}
          type="file"
          id="xlsx-file"
          accept=".xlsx"
          className="visually-hidden"
          tabIndex={-1}
          aria-label="Файл Excel"
          disabled={busy}
          onChange={event => {
            if (event.target.files?.[0]) selectFile(event.target.files[0]);
            event.target.value = '';
          }}
        />

        {error && (
          <p className="message error" role="alert">
            {error}
          </p>
        )}

        <div className="upload-actions">
          <button
            type="button"
            className="btn stone-btn"
            onClick={() => fileInput.current?.click()}
            disabled={busy}
          >
            {file ? 'Заменить файл' : 'Выбрать файл'}
          </button>

          {file && (
            <button type="submit" className="btn stone-btn primary-stone" disabled={busy}>
              {busy ? 'Читаем книгу и строим прогнозы…' : 'Открыть список НКТ'}
            </button>
          )}
        </div>
      </form>
    </div>
  );
}

function Classifier({ file, record }) {
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true);
    setError('');
    setResult(null);
    try {
      setResult(await post(`/api/classify?row=${record.row}`, file, 'application/octet-stream'));
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="classifier-block" aria-label="Классификация TabPFN v2">
      <div className="classifier-head">
        <div>
          <h3>Классификация TabPFN v2</h3>
          <p>Оценка по признакам строки XLSX. Первый расчёт может занять несколько минут.</p>
        </div>
        <button className="btn stone-btn" type="button" onClick={run} disabled={busy}>
          {busy ? 'Обучение или расчёт…' : 'Рассчитать классификацию'}
        </button>
      </div>

      {error && (
        <p className="message error" role="alert">
          {error}
        </p>
      )}

      {result && (
        <div className="classifier-result" aria-live="polite">
          <div className="ledger-strip compact-ledger">
            <div className="ledger-cell">
              <span>Предсказанный код</span>
              <strong>{result.class}</strong>
            </div>
            <div className="ledger-cell accent">
              <span>Оценка модели</span>
              <strong>{formatNumber(result.score, 4)}</strong>
            </div>
            <div className="ledger-cell">
              <span>Порог</span>
              <strong>{formatNumber(result.threshold, 4)}</strong>
            </div>
            <div className="ledger-cell">
              <span>Precision ≥ 95% на OOF</span>
              <strong className="small-val">
                {result.target_met ? 'Достигнута' : 'По F1'}
              </strong>
            </div>
          </div>
          <p className="method-note">
            Группа скважины: {result.training_well_group ? 'в обучении' : 'не найдена в обучении'}.
            Коды 0 и 1 соответствуют меткам книги; их точный смысл требует уточнения. Оценка модели
            не гарантирует результат и не является вероятностью отказа.
          </p>
        </div>
      )}
    </section>
  );
}

function AnalyticsSection({ records, record, file }) {
  const scenario = record?.forecast;

  // Initial empty state (before dataset upload or pipe selection): unified split-grid frameless rounded-blur cards around the open pipe
  if (!record) {
    return (
      <div className="split-grid">
        <div className="editorial-block left">
          <h2>Толщина во времени</h2>
          <p>
            {records
              ? 'Выберите любую трубу из списка выше — построим кривую остаточной толщины стенки на 3, 6 и 12 месяцев и оценку TabPFN v2.'
              : 'После загрузки книги и выбора НКТ здесь появятся интерактивный график утонения стенки и классификация TabPFN v2.'}
          </p>
        </div>
        <div className="editorial-block right empty-action-card">
          <div>
            <strong>{records ? 'Выберите трубу для расчёта' : 'График и классификация'}</strong>
            <p>
              {records
                ? 'Нажмите на нужную строку в рейтинге, чтобы увидеть динамику износа.'
                : 'Загрузите книгу Excel выше, чтобы открыть список труб и аналитику.'}
            </p>
          </div>
          <a className="btn stone-btn" href={records ? '#pipes' : '#upload'}>
            {records ? 'Выбрать НКТ' : 'Перейти к загрузке'}
          </a>
        </div>
      </div>
    );
  }

  const subParts = [
    record.well ? `Скв. ${record.well}` : 'Без кода скважины',
    record.field || null,
    'сценарная оценка утонения и классификация TabPFN v2',
  ].filter(Boolean);

  const pipeFacts = [
    ['НКТ / запись', record.record],
    ['Скважина', record.well],
    ['Месторождение', record.field],
    ['Диаметр НКТ, мм', record.diameter],
    [
      'Толщина из XLSX',
      record.thickness == null ? record.raw : `${formatNumber(record.thickness)} мм`,
    ],
    ['Марка стали', record.steel],
    ['Глубина скважины, м', record.depth],
    ['Текущая наработка, сут.', record.operatingDays],
  ];

  return (
    <div className="swiss-sheet analytics-sheet">
      <div className="sheet-head">
        <div>
          <h2>Толщина во времени · {record.record}</h2>
          <p>{subParts.join(' · ')}</p>
        </div>
        <a className="btn stone-btn" href="#pipes">
          К списку НКТ
        </a>
      </div>

      <div className="ledger-strip" aria-label="Ключевые показатели выбранной трубы">
        <div className="ledger-cell">
          <span>Толщина из XLSX</span>
          <strong>
            {record.thickness === null ? 'Нет данных' : `${formatNumber(record.thickness)} мм`}
          </strong>
        </div>
        <div className={`ledger-cell${record.corrosionObserved === true ? ' warn' : ''}`}>
          <span>Наличие коррозии</span>
          <strong>{corrosionLabel(record.corrosionObserved)}</strong>
        </div>
        <div className="ledger-cell accent">
          <span>Скорость утонения</span>
          <strong>
            {scenario ? `${formatNumber(scenario.rate)} мм/год` : 'Нет данных'}
          </strong>
        </div>
        <div className="ledger-cell">
          <span>{record.recordedRate != null ? 'Скорость в XLSX' : 'Аналогов в книге'}</span>
          <strong>
            {record.recordedRate != null
              ? `${formatNumber(record.recordedRate)} мм/год`
              : scenario
                ? formatNumber(scenario.referenceRates.length, 0)
                : '—'}
          </strong>
        </div>
      </div>

      {scenario ? (
        <ThicknessChart key={record.row} scenario={scenario} />
      ) : (
        <div className="empty-plot-block">
          <p>
            {record.thickness === null
              ? 'В выбранной записи нет однозначной числовой толщины стенки.'
              : 'В книге недостаточно сопоставимых скважин с записанной скоростью утонения.'}
          </p>
        </div>
      )}

      {file && <Classifier key={`${file.name}-${record.row}`} file={file} record={record} />}

      <div className="analytics-details-row">
        {scenario && (
          <details className="method-details">
            <summary>Числовой пример расчёта</summary>
            <p>
              Остаточная толщина равна исходной толщине минус потеря металла за выбранный период.
              Скорость считаем постоянной, значение ограничено нулём. Через 30 суток:{' '}
              <strong>
                max(0, {formatNumber(scenario.current)} − {formatNumber(scenario.rate, 4)} × 30 /
                365) ≈ {formatNumber(wallAt(scenario, 30))} мм
              </strong>
              .
            </p>
            <p>
              Скорости аналогов из XLSX (мм/год):{' '}
              {[...scenario.referenceRates]
                .sort((a, b) => a - b)
                .map(rate => formatNumber(rate, 4))
                .join(' / ')}
              .
            </p>
          </details>
        )}

        <details className="method-details">
          <summary>Паспортные параметры выбранной НКТ</summary>
          <dl className="facts-grid">
            {pipeFacts.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value || 'Нет данных'}</dd>
              </div>
            ))}
          </dl>
        </details>
      </div>

      {scenario && (
        <p className="method-note">
          Отсчёт начинается с толщины из строки XLSX. Диапазон показывает разброс сценариев по
          скоростям аналогов. Дата замера и допустимый инженерный минимум стенки в книге
          отсутствуют; дата и риск отказа по XLSX не определяются.
        </p>
      )}
    </div>
  );
}

function App() {
  const [route, setRoute] = useState(() => routeFromHash() ?? 'home');
  const [atTop, setAtTop] = useState(() => !routeFromHash() || routeFromHash() === 'home');
  const [file, setFile] = useState(null);
  const [records, setRecords] = useState(null);
  const [selected, setSelected] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const record = records?.find(item => item.row === selected);

  useLayoutEffect(() => {
    const stages = pages.map(({ route: id }) => document.getElementById(id));
    let frame;
    let settleTimer;
    let navigating = false;

    function updateRoute() {
      frame = undefined;
      setAtTop(window.scrollY <= 16);
      const current = stages.findLast(
        stage => stage && stage.getBoundingClientRect().top <= window.innerHeight * 0.32,
      );
      const active = current?.id ?? 'home';
      setRoute(active);
      if (!navigating && routeFromHash() !== active) {
        window.history.replaceState(window.history.state, '', `#${active}`);
      }
    }

    function queueUpdate() {
      if (frame === undefined) frame = requestAnimationFrame(updateRoute);
      if (navigating) {
        clearTimeout(settleTimer);
        settleTimer = window.setTimeout(() => {
          navigating = false;
        }, 220);
      }
    }

    function goToRoute({ focus = false, instant = false } = {}) {
      const destination = routeFromHash() ?? 'home';
      if (window.location.hash && !routeFromHash()) {
        window.history.replaceState(window.history.state, '', '#home');
      }
      const targetEl =
        destination === 'finale'
          ? document.getElementById('finale-end') || document.getElementById('finale')
          : document.getElementById(destination);
      if (!targetEl) return;
      navigating = true;
      clearTimeout(settleTimer);
      if (focus) {
        const focusStage = document.getElementById(destination);
        focusStage?.focus({ preventScroll: true });
      }
      targetEl.scrollIntoView({ behavior: instant ? 'instant' : 'smooth' });
      setRoute(destination);
      queueUpdate();
    }

    function followAnchor(event) {
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      ) {
        return;
      }
      const anchor = event.target.closest('a[href^="#"]');
      const destination = anchor?.getAttribute('href')?.slice(1);
      if (!pages.some(page => page.route === destination)) return;
      event.preventDefault();
      if (window.location.hash !== `#${destination}`) {
        window.history.pushState(null, '', `#${destination}`);
      }
      goToRoute({ focus: true });
    }

    function cancelNavigation() {
      navigating = false;
      clearTimeout(settleTimer);
    }

    function onKeyDown(event) {
      if (['ArrowDown', 'ArrowUp', 'PageDown', 'PageUp', 'Home', 'End', ' '].includes(event.key)) {
        cancelNavigation();
      }
    }

    function onHistory() {
      goToRoute({ instant: true });
    }

    function onPageShow(event) {
      if (event.persisted) goToRoute({ instant: true });
    }

    goToRoute({ instant: true });
    const initialFrame = requestAnimationFrame(() => goToRoute({ instant: true }));
    window.addEventListener('scroll', queueUpdate, { passive: true });
    window.addEventListener('resize', queueUpdate);
    window.addEventListener('popstate', onHistory);
    window.addEventListener('hashchange', onHistory);
    window.addEventListener('pageshow', onPageShow);
    window.addEventListener('wheel', cancelNavigation, { passive: true });
    window.addEventListener('touchstart', cancelNavigation, { passive: true });
    window.addEventListener('keydown', onKeyDown);
    document.addEventListener('click', followAnchor);

    return () => {
      cancelAnimationFrame(initialFrame);
      if (frame !== undefined) cancelAnimationFrame(frame);
      clearTimeout(settleTimer);
      window.removeEventListener('scroll', queueUpdate);
      window.removeEventListener('resize', queueUpdate);
      window.removeEventListener('popstate', onHistory);
      window.removeEventListener('hashchange', onHistory);
      window.removeEventListener('pageshow', onPageShow);
      window.removeEventListener('wheel', cancelNavigation);
      window.removeEventListener('touchstart', cancelNavigation);
      window.removeEventListener('keydown', onKeyDown);
      document.removeEventListener('click', followAnchor);
    };
  }, []);

  function selectFile(nextFile) {
    if (
      !nextFile.name.toLowerCase().endsWith('.xlsx') ||
      nextFile.size === 0 ||
      nextFile.size > MAX_FILE_BYTES
    ) {
      setError('Выберите непустой файл .xlsx размером до 20 МБ.');
      return;
    }
    setFile(nextFile);
    setRecords(null);
    setSelected(null);
    setError('');
  }

  async function loadCatalog(event) {
    event.preventDefault();
    if (busy || !file) return;
    setBusy(true);
    setError('');
    try {
      const { records: loaded } = await post('/api/catalog', file, 'application/octet-stream');
      if (!loaded.length) throw new Error('В загруженной книге нет записей НКТ.');
      setRecords(loaded);
      const ranked = loaded
        .filter(item => item.forecast)
        .sort(
          (a, b) =>
            (a.forecast.result?.scenarios?.[0]?.wall_at_horizon_mm ?? 999) -
              (b.forecast.result?.scenarios?.[0]?.wall_at_horizon_mm ?? 999) ||
            Number(b.corrosionObserved === true) - Number(a.corrosionObserved === true) ||
            b.forecast.rate - a.forecast.rate ||
            a.row - b.row,
        );
      setSelected(ranked[0]?.row ?? loaded[0]?.row ?? null);

      const pipesEl = document.getElementById('pipes');
      if (pipesEl) pipesEl.scrollIntoView({ behavior: 'smooth' });
      window.history.replaceState(window.history.state, '', '#pipes');
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <a className="skip-link" href="#upload">
        К загрузке датасета
      </a>
      <Navigation route={route} atTop={atTop} />
      <PipeScene>
        <div className="pipe-corridor" style={{ '--stratum': 'center 26%' }} aria-hidden="true" />

        <section
          id="upload"
          className="subsurface-stage"
          style={{ '--stratum': 'center 38%' }}
          aria-label="Данные скважины"
          tabIndex={-1}
        >
          <UploadSection
            file={file}
            records={records}
            selectFile={selectFile}
            loadCatalog={loadCatalog}
            busy={busy}
            error={error}
          />
        </section>

        <div className="pipe-corridor" style={{ '--stratum': 'center 48%' }} aria-hidden="true" />

        <section
          id="pipes"
          className="subsurface-stage"
          style={{ '--stratum': 'center 58%' }}
          aria-label="Трубы в зоне риска"
          tabIndex={-1}
        >
          <PipePicker key={file?.name} records={records} record={record} selectRecord={setSelected} />
        </section>

        <div className="pipe-corridor" style={{ '--stratum': 'center 68%' }} aria-hidden="true" />

        <section
          id="analysis"
          className="subsurface-stage"
          style={{ '--stratum': 'center 78%' }}
          aria-label="Аналитика скважины"
          tabIndex={-1}
        >
          <AnalyticsSection records={records} record={record} file={file} />
        </section>
      </PipeScene>
    </>
  );
}

createRoot(document.getElementById('root')).render(<App />);
