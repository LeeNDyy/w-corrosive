import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import PipeScene from './PipeScene.jsx';
import BusinessPage from './BusinessPage.jsx';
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
  { route: 'business', title: 'Бизнес-эффект' },
];
const MAX_FILE_BYTES = 20 * 1024 * 1024;
const routeFromHash = () => pages.find(page => `#${page.route}` === window.location.hash)?.route;

// The URL, rather than the browser's saved pixel position, determines the initial section.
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
      <button className="nav-toggle" type="button" aria-controls="site-navigation" aria-expanded={menuOpen}
        onClick={() => setMenuOpen(open => !open)}>Разделы</button>
      <header className="topbar" id="site-navigation">
        <a className="brand" href="#home" aria-label="НКТ Прогноз. Главная" onClick={() => setMenuOpen(false)}>
          Прогноз НКТ
        </a>
        <nav className="navigation" aria-label="Разделы сайта">
          {pages.map(page => (
            <a href={`#${page.route}`} key={page.route} aria-current={page.route === route ? 'location' : undefined}
              onClick={() => setMenuOpen(false)}>{page.title}</a>
          ))}
        </nav>
      </header>
    </div>
  );
}

function PageTitle({ title, description, children }) {
  return (
    <div className="page-heading">
      <div>
        <h1>{title}</h1>
        <p className="page-description">{description}</p>
      </div>
      {children}
    </div>
  );
}

function UploadPage({ file, selectFile, loadCatalog, busy, error, record }) {
  const [dragging, setDragging] = useState(false);
  const fileInput = useRef(null);
  const facts = record && [
    ['НКТ / запись', record.record], ['Скважина', record.well], ['Месторождение', record.field],
    ['Диаметр НКТ, мм', record.diameter], ['Толщина из XLSX', record.thickness == null ? record.raw : `${formatNumber(record.thickness)} мм`],
    ['Марка стали', record.steel], ['Глубина скважины, м', record.depth], ['Текущая наработка, сут.', record.operatingDays],
  ];

  return (
    <div className="workspace upload-page">
      <div className="intake-layout">
        <PageTitle title="Данные скважины" description="Загрузите книгу Excel с данными по НКТ. После проверки откроется список труб." />
        <form className="upload-form" onSubmit={loadCatalog} aria-label="Загрузка книги Excel">
          <div className="dropzone" data-dragging={dragging}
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
            }}>
            <strong>{file ? file.name : 'Перетащите XLSX сюда'}</strong>
            <span>{file ? `XLSX, ${formatNumber(file.size / 1024, 0)} КБ` : 'Файл Excel (.xlsx) до 20 МБ'}</span>
            <input ref={fileInput} type="file" id="xlsx-file" accept=".xlsx" className="visually-hidden"
              tabIndex={-1} aria-label="Файл Excel" disabled={busy}
              onChange={event => {
                if (event.target.files?.[0]) selectFile(event.target.files[0]);
                event.target.value = '';
              }} />
            <button type="button" className="button secondary" onClick={() => fileInput.current?.click()} disabled={busy}>
              {file ? 'Заменить файл' : 'Выбрать файл'}
            </button>
          </div>
          {error && <p className="message error" role="alert">{error}</p>}
          {file && <button type="submit" className="button primary" disabled={busy}>
            {busy ? 'Читаем книгу и строим прогнозы…' : 'Открыть список НКТ'}
          </button>}
        </form>
      </div>
      {facts && (
        <section className="panel pipe-facts" aria-label="Характеристики выбранной НКТ">
          <h2>Выбранная НКТ</h2>
          <dl className="forecast-facts">
            {facts.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value || 'Нет данных'}</dd></div>)}
          </dl>
          <a className="text-button" href="#pipes">К выбору НКТ</a>
        </section>
      )}
    </div>
  );
}

function Classifier({ file, record }) {
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function run() {
    setBusy(true); setError(''); setResult(null);
    try { setResult(await post(`/api/classify?row=${record.row}`, file, 'application/octet-stream')); }
    catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  return <section className="panel classifier-panel" aria-label="Классификация TabPFN v2">
    <header className="classifier-heading">
      <div>
        <h2>Классификация TabPFN v2</h2>
        <p>Первый расчёт может занять несколько минут.</p>
      </div>
      <button className="button secondary" type="button" onClick={run} disabled={busy}>{busy ? 'Обучение или расчёт…' : 'Рассчитать классификацию'}</button>
    </header>
    {error && <p className="message error" role="alert">{error}</p>}
    {result && <div aria-live="polite">
      <dl className="forecast-facts">
        <div><dt>Предсказанный код</dt><dd>{result.class}</dd></div>
        <div><dt>Оценка модели</dt><dd>{formatNumber(result.score, 4)}</dd></div>
        <div><dt>Порог</dt><dd>{formatNumber(result.threshold, 4)}</dd></div>
        <div><dt>Precision ≥ 95% на OOF</dt><dd>{result.target_met ? 'Достигнута при подборе' : 'Не достигнута; порог по F1'}</dd></div>
        <div><dt>Группа скважины</dt><dd>{result.training_well_group ? 'В обучении' : 'Не найдена в обучении'}</dd></div>
      </dl>
      <p>Коды 0 и 1 соответствуют меткам книги; их точный смысл требует уточнения. Оценка модели не гарантирует результат и не является вероятностью отказа.</p>
    </div>}
  </section>;
}

function AnalyticsPage({ records, record, file }) {
  const scenario = record?.forecast;
  return (
    <div className="workspace analytics-workspace">
      <PageTitle title="Толщина во времени"
        description={record ? `${record.record}, скважина ${record.well || 'без кода'}` : 'Выберите НКТ из загруженной книги XLSX.'}>
        {record && <a className="text-button heading-link" href="#pipes">К выбору НКТ</a>}
      </PageTitle>
      {scenario ? <ThicknessChart key={record.row} scenario={scenario} /> : (
        <section className="panel empty-plot">
          <h2>График утонения</h2>
          <p>{!records ? 'График строится по данным скважины из XLSX.' :
            !record ? 'Выберите запись скважины.' : record.thickness === null ?
              'В записи нет однозначной числовой толщины стенки.' :
              'В книге недостаточно сопоставимых скважин с записанной скоростью утонения.'}</p>
          {!record && <a className="text-button" href={records ? '#pipes' : '#upload'}>{records ? 'К выбору НКТ' : 'К загрузке'}</a>}
        </section>
      )}
      {record && (
        <section className="panel forecast-summary" aria-label="Данные и пределы расчёта">
          <dl className="forecast-facts">
            <div><dt>Толщина из XLSX</dt><dd>{record.thickness === null ? 'Нет числового значения' : `${formatNumber(record.thickness)} мм`}</dd></div>
            <div><dt>Наличие коррозии на трубе</dt><dd>{corrosionLabel(record.corrosionObserved)}</dd><small>По данным XLSX. Дата осмотра отсутствует.</small></div>
            <div><dt>Расчётная скорость утонения</dt><dd>{scenario ? `${formatNumber(scenario.rate)} мм/год` : 'Недостаточно данных'}</dd>
              {scenario && <small>Медиана скоростей аналогов ({scenario.referenceRates.length})</small>}
            </div>
            {record.recordedRate != null && <div><dt>Записанная скорость в XLSX</dt><dd>{formatNumber(record.recordedRate)} мм/год</dd></div>}
            <div><dt>Допустимый минимум стенки</dt><dd>В XLSX не задан</dd></div>
            <div><dt>Дата и риск отказа</dt><dd>По XLSX не определяются</dd></div>
          </dl>
        </section>
      )}
      {scenario && (
        <details className="panel forecast-example">
          <summary>Числовой пример для этой записи</summary>
          <p>Остаточная толщина равна исходной толщине минус потеря металла за выбранный период. Скорость считаем постоянной. Значение толщины ограничено нулём.</p>
          <p>Через 30 суток <strong>max(0, {formatNumber(scenario.current)} − {formatNumber(scenario.rate, 4)} × 30 / 365)
            ≈ {formatNumber(wallAt(scenario, 30))} мм</strong>.</p>
          <p>Скорости аналогов из XLSX (мм/год): {[...scenario.referenceRates].sort((a, b) => a - b).map(rate => formatNumber(rate, 4)).join(' / ')}.</p>
        </details>
      )}
      {record && file && <Classifier key={`${file.name}-${record.row}`} file={file} record={record} />}
      <div className="analysis-notes">
        {scenario && <p className="workspace-note">Отсчёт начинается с толщины из XLSX. Она может быть паспортной. Диапазон рассчитан по скоростям аналогов из книги. Эти скорости отражают отношение толщины к наработке и дают сценарную оценку. В книге нет даты замера и допустимого минимума стенки.</p>}
        {record && <a className="text-button" href="#business">К бизнес-эффекту</a>}
      </div>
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
    const stages = pages.map(({ route }) => document.getElementById(route));
    let frame;
    let settleTimer;
    let navigating = false;

    function updateRoute() {
      frame = undefined;
      setAtTop(window.scrollY <= 16);
      const current = stages.findLast(stage => stage.getBoundingClientRect().top <= window.innerHeight * .27);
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
        settleTimer = window.setTimeout(() => { navigating = false; }, 180);
      }
    }
    function goToRoute({ focus = false, instant = false } = {}) {
      const destination = routeFromHash() ?? 'home';
      const stage = document.getElementById(destination);
      navigating = true;
      clearTimeout(settleTimer);
      if (focus) stage.focus({ preventScroll: true });
      stage.scrollIntoView({ behavior: instant ? 'instant' : 'auto' });
      setRoute(destination);
      queueUpdate();
    }
    function followAnchor(event) {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const anchor = event.target.closest('a[href^="#"]');
      const destination = anchor?.getAttribute('href')?.slice(1);
      if (!pages.some(page => page.route === destination)) return;
      event.preventDefault();
      if (window.location.hash !== `#${destination}`) window.history.pushState(null, '', `#${destination}`);
      goToRoute({ focus: true });
    }
    function cancelNavigation() {
      navigating = false;
      clearTimeout(settleTimer);
    }
    function onKeyDown(event) {
      if (['ArrowDown', 'ArrowUp', 'PageDown', 'PageUp', 'Home', 'End', ' '].includes(event.key)) cancelNavigation();
    }
    function onHistory() { goToRoute({ instant: true }); }
    function onPageShow(event) { if (event.persisted) goToRoute({ instant: true }); }

    // Run before paint and again on the next frame, after layout has settled.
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
    if (!nextFile.name.toLowerCase().endsWith('.xlsx') || nextFile.size === 0 || nextFile.size > MAX_FILE_BYTES) {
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
      setSelected(loaded.length === 1 ? loaded[0].row : null);
      if (routeFromHash() === 'pipes') document.getElementById('pipes').scrollIntoView();
      else window.location.hash = 'pipes';
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <a className="skip-link" href="#upload">К загрузке датасета</a>
      <Navigation {...{ route, atTop }} />
      <PipeScene route={route}>
        <section id="upload" className="depth-stage intake-stage" aria-label="Данные скважины" tabIndex={-1}>
          <UploadPage {...{ file, selectFile, loadCatalog, busy, error, record }} />
        </section>
        <div className="depth-bridge formation-bridge" aria-hidden="true"><span className="bridge-couplings" /></div>
        <section id="pipes" className="depth-stage analysis-stage" aria-label="Выбор НКТ" tabIndex={-1}>
          <PipePicker key={file?.name} {...{ records, record }} selectRecord={setSelected} />
        </section>
        <section id="analysis" className="depth-stage analysis-stage" aria-label="Аналитика скважины" tabIndex={-1}>
          <AnalyticsPage {...{ records, record, file }} />
        </section>
        <div className="depth-bridge deep-bridge" aria-hidden="true"><span className="bridge-couplings" /></div>
        <section id="business" className="depth-stage economics-stage" aria-label="Бизнес-эффект" tabIndex={-1}>
          <BusinessPage {...{ records, record }} />
        </section>
      </PipeScene>
    </>
  );
}

createRoot(document.getElementById('root')).render(<App />);
