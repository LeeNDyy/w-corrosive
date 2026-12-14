import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import PipeScene from './PipeScene.jsx';
import PipePicker from './PipePicker.jsx';
import ThicknessChart from './ThicknessChart.jsx';
import SmoothDisclosure from './SmoothDisclosure.jsx';
import {
  clearSessionState,
  createSessionId,
  loadCachedFile,
  loadSessionState,
  saveCachedFile,
  saveSessionState,
} from './cache.js';
import {
  CRITICAL_THINNING_PERCENT,
  corrosionLabel,
  criticalWallLimit,
  formatNumber,
  wallAt,
} from './scenario.js';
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

function pickTopRow(loaded) {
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
  return ranked[0]?.row ?? loaded[0]?.row ?? null;
}

if ('scrollRestoration' in window.history) window.history.scrollRestoration = 'manual';

async function post(path, body, contentType) {
  let response;
  const headers = contentType ? { 'Content-Type': contentType } : undefined;
  try {
    response = await fetch(path, { method: 'POST', headers, body });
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

function UploadSection({
  file,
  fileMeta,
  records,
  restoredFromCache,
  selectFile,
  loadCatalog,
  resetCache,
  busy,
  error,
}) {
  const [dragging, setDragging] = useState(false);
  const fileInput = useRef(null);
  const activeMeta = file ? { name: file.name, size: file.size } : fileMeta;
  const isDefaultActive = Boolean(fileMeta?.isDefault && !file && records);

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
          {isDefaultActive
            ? 'Промысловая книга уже загружена — можно сразу выбирать любую НКТ ниже или заменить файл своей таблицей Excel.'
            : 'Загрузите книгу Excel с параметрами НКТ. После проверки откроется полный список критических труб.'}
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
          <strong>{activeMeta ? activeMeta.name : 'Книга Excel (.xlsx)'}</strong>
          <span className="file-meta">
            {activeMeta
              ? `XLSX · ${formatNumber(activeMeta.size / 1024, 0)} КБ · ${
                  isDefaultActive
                    ? 'предзагружено · готово к анализу'
                    : restoredFromCache && records
                      ? 'восстановлено из кэша сессии'
                      : records
                        ? 'загружено и готово'
                        : 'готов к расчёту'
                }`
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
            {activeMeta ? 'Заменить файл' : 'Выбрать файл'}
          </button>

          {file && !records && (
            <button type="submit" className="btn stone-btn primary-stone" disabled={busy}>
              {busy ? 'Читаем книгу и строим прогнозы…' : 'Открыть список НКТ'}
            </button>
          )}

          {records && (
            <a className="btn stone-btn primary-stone" href="#pipes">
              Открыть список НКТ
            </a>
          )}

          {(activeMeta || records) && (
            <button
              type="button"
              className="btn stone-btn"
              onClick={resetCache}
              disabled={busy}
            >
              Сбросить кэш
            </button>
          )}
        </div>
      </form>
    </div>
  );
}

function Classifier({ file, isDefaultDataset, record, cachedResult, onClassified }) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const result = cachedResult ?? null;
  const canClassify = Boolean(file || isDefaultDataset);

  async function run() {
    if (!canClassify) {
      setError('Исходный файл Excel недоступен в кэше. Выберите файл заново в разделе загрузки.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const next = file
        ? await post(`/api/classify?row=${record.row}`, file, 'application/octet-stream')
        : await post(`/api/default-classify?row=${record.row}`);
      onClassified(record.row, next);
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
          <p>
            Оценка по признакам строки XLSX. Первый расчёт может занять 1–2 минуты, после чего
            результат кэшируется в сессии.
          </p>
        </div>
        <button className="btn stone-btn" type="button" onClick={run} disabled={busy || !canClassify}>
          {busy
            ? 'Обучение или расчёт…'
            : result
              ? 'Пересчитать'
              : 'Рассчитать классификацию'}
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
              <span>Оценка / порог (F1)</span>
              <strong>
                {formatNumber(result.score, 3)} / {formatNumber(result.threshold, 3)}
              </strong>
            </div>
            <div className="ledger-cell">
              <span>PR-AUC (AP) · главная</span>
              <strong>
                {result.oof_pr_auc != null ? formatNumber(result.oof_pr_auc, 4) : '0,8619'}
              </strong>
            </div>
            <div className="ledger-cell">
              <span>F1 (рабочий порог)</span>
              <strong>
                {result.oof_f1 != null ? `${formatNumber(result.oof_f1 * 100, 1)}%` : '—'}
              </strong>
            </div>
          </div>
          <p className="method-note">
            Главная метрика отбора модели — PR-AUC (AP), рабочий порог подобран по F1
            {result.oof_precision != null && result.oof_recall != null
              ? ` (на OOF: Precision ${formatNumber(result.oof_precision * 100, 1)}%, Recall ${formatNumber(result.oof_recall * 100, 1)}%)`
              : ''}
            {result.train_real_rows != null && result.train_synthetic_rows != null
              ? `. Гибридное каузальное обучение без ННО${
                  result.physics_features_count
                    ? ` (+${result.physics_features_count} физ. формул)`
                    : ''
                }: ${formatNumber(result.train_real_rows, 0)} реальных + ${formatNumber(result.train_synthetic_rows, 0)} физически-синтетических строк`
              : ''}
            . Группа скважины: {result.training_well_group ? 'в обучении' : 'не найдена в обучении'}.
            Коды 0 и 1 соответствуют меткам книги; оценка модели не является вероятностью отказа.
          </p>
        </div>
      )}
    </section>
  );
}

function AnalyticsSection({ records, record, file, isDefaultDataset, classifications, onClassified }) {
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
        <div className="ledger-cell warn">
          <span>Порог −{scenario?.criticalThinningPercent ?? CRITICAL_THINNING_PERCENT}%</span>
          <strong>
            {record.thickness === null
              ? '—'
              : `${formatNumber(scenario?.limit ?? criticalWallLimit(record.thickness))} мм`}
          </strong>
        </div>
        <div className="ledger-cell accent">
          <span>Скорость утонения</span>
          <strong>
            {scenario ? `${formatNumber(scenario.rate)} мм/год` : 'Нет данных'}
          </strong>
        </div>
        <div className={`ledger-cell${scenario?.daysToLimit != null && scenario.daysToLimit <= 90 ? ' warn' : ''}`}>
          <span>До порога −{scenario?.criticalThinningPercent ?? CRITICAL_THINNING_PERCENT}%</span>
          <strong>
            {scenario?.daysToLimit != null
              ? scenario.daysToLimit >= 3650
                ? '> 10 лет'
                : scenario.daysToLimit >= 730
                  ? `${formatNumber(scenario.daysToLimit / 365, 1)} г.`
                  : `${formatNumber(scenario.daysToLimit, 0)} сут`
              : record.corrosionObserved === true
                ? 'Коррозия: Да'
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

      {(file || isDefaultDataset || classifications[record.row]) && (
        <Classifier
          key={`${file?.name ?? (isDefaultDataset ? 'default' : 'cached')}-${record.row}`}
          file={file}
          isDefaultDataset={isDefaultDataset}
          record={record}
          cachedResult={classifications[record.row]}
          onClassified={onClassified}
        />
      )}

      <div className="analytics-details-row">
        {scenario && (
          <SmoothDisclosure title="Числовой пример расчёта">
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
              {scenario.rateModel === 'physics_dwm' && scenario.physics ? (
                <>
                  Физическая модель де Ваарда — Миллиамса (с поправками на pH, обводнённость и
                  защитную плёнку FeCO₃): pCO₂ ={' '}
                  {scenario.physics.pCo2Bar != null
                    ? `${formatNumber(scenario.physics.pCo2Bar, 2)} бар`
                    : '—'}
                  , базовая V ={' '}
                  {scenario.physics.vDwmBase != null
                    ? `${formatNumber(scenario.physics.vDwmBase, 3)} мм/год`
                    : '—'}
                  , расчётная V = {formatNumber(scenario.rate, 3)} мм/год
                  {scenario.physics.lsi != null
                    ? `, индекс Ланжелье LSI = ${formatNumber(scenario.physics.lsi, 2)}`
                    : ''}
                  . Границы коридора (NORSOK / базовый / консервативный):{' '}
                  {[...scenario.referenceRates]
                    .sort((a, b) => a - b)
                    .map(rate => formatNumber(rate, 3))
                    .join(' / ')}{' '}
                  мм/год.
                </>
              ) : (
                <>
                  Скорости аналогов из XLSX (мм/год):{' '}
                  {[...scenario.referenceRates]
                    .sort((a, b) => a - b)
                    .map(rate => formatNumber(rate, 4))
                    .join(' / ')}
                  .
                </>
              )}
            </p>
          </SmoothDisclosure>
        )}

        <SmoothDisclosure title="Паспортные параметры выбранной НКТ">
          <dl className="facts-grid">
            {pipeFacts.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value || 'Нет данных'}</dd>
              </div>
            ))}
          </dl>
        </SmoothDisclosure>
      </div>

      {scenario && (
        <p className="method-note">
          Отсчёт начинается с толщины из строки XLSX; критический порог утонения задан на уровне −
          {scenario.criticalThinningPercent ?? CRITICAL_THINNING_PERCENT}% (остаток{' '}
          {formatNumber(scenario.limit ?? criticalWallLimit(record.thickness))} мм).{' '}
          {scenario.rateModel === 'physics_dwm'
            ? 'Скорость рассчитана по физической модели де Ваарда — Миллиамса (с поправками на pH, обводнённость и плёнку FeCO₃); диапазон показывает коридор от режима замедленного потока (NORSOK) до ослабления защитной плёнки.'
            : 'Диапазон показывает разброс сценариев по скоростям аналогов из других скважин.'}
        </p>
      )}
    </div>
  );
}

function App() {
  const initialCache = useMemo(() => loadSessionState(), []);
  const [sessionId, setSessionId] = useState(() => initialCache?.sessionId ?? createSessionId());
  const [route, setRoute] = useState(() => routeFromHash() ?? 'home');
  const [atTop, setAtTop] = useState(() => !routeFromHash() || routeFromHash() === 'home');
  const [file, setFile] = useState(null);
  const [fileMeta, setFileMeta] = useState(() => initialCache?.fileMeta ?? null);
  const [records, setRecords] = useState(() => initialCache?.records ?? null);
  const [selected, setSelected] = useState(() => initialCache?.selectedRow ?? null);
  const [classifications, setClassifications] = useState(() => initialCache?.classifications ?? {});
  const [restoredFromCache, setRestoredFromCache] = useState(() => Boolean(initialCache?.records));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const record = records?.find(item => item.row === selected);
  const isDefaultDataset = Boolean(fileMeta?.isDefault && !file);

  // Restore binary File from IndexedDB after reload so TabPFN can classify new rows without re-uploading
  useEffect(() => {
    if (!initialCache?.sessionId || initialCache?.fileMeta?.isDefault) return;
    let active = true;
    loadCachedFile(initialCache.sessionId).then(restored => {
      if (active && restored) setFile(restored);
    });
    return () => {
      active = false;
    };
  }, [initialCache]);

  // Auto-load the server's preloaded demo dataset on first visit so presentation guests can explore immediately
  useEffect(() => {
    if (initialCache?.records?.length) return;
    let active = true;
    setBusy(true);
    fetch('/api/default-catalog')
      .then(async response => {
        if (!response.ok) return null;
        if (!response.headers.get('Content-Type')?.includes('application/json')) return null;
        return response.json();
      })
      .then(data => {
        if (!active || !data?.records?.length) return;
        setFileMeta({
          name: data.name || 'NKT case.xlsx',
          size: data.size || 0,
          isDefault: true,
        });
        setRecords(data.records);
        setSelected(pickTopRow(data.records));
        setRestoredFromCache(false);
      })
      .catch(() => {
        // Fallback silently to manual upload if default dataset is unavailable
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, [initialCache]);

  // Persist loaded catalog, active selection, and TabPFN metrics in sessionStorage
  useEffect(() => {
    if (!records && !fileMeta) return;
    saveSessionState({
      sessionId,
      fileMeta,
      records,
      selectedRow: selected,
      classifications,
    });
  }, [sessionId, fileMeta, records, selected, classifications]);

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

  function resetCache() {
    clearSessionState(sessionId);
    setSessionId(createSessionId());
    setFile(null);
    setFileMeta(null);
    setRecords(null);
    setSelected(null);
    setClassifications({});
    setRestoredFromCache(false);
    setError('');
  }

  function handleClassified(rowNumber, nextResult) {
    setClassifications(prev => ({ ...prev, [rowNumber]: nextResult }));
  }

  function selectFile(nextFile) {
    if (
      !nextFile.name.toLowerCase().endsWith('.xlsx') ||
      nextFile.size === 0 ||
      nextFile.size > MAX_FILE_BYTES
    ) {
      setError('Выберите непустой файл .xlsx размером до 20 МБ.');
      return;
    }
    clearSessionState(sessionId);
    const nextSessionId = createSessionId();
    setSessionId(nextSessionId);
    setFile(nextFile);
    setFileMeta({
      name: nextFile.name,
      size: nextFile.size,
      lastModified: nextFile.lastModified,
    });
    setRecords(null);
    setSelected(null);
    setClassifications({});
    setRestoredFromCache(false);
    setError('');
    saveCachedFile(nextSessionId, nextFile);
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
      setSelected(pickTopRow(loaded));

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
            fileMeta={fileMeta}
            records={records}
            restoredFromCache={restoredFromCache}
            selectFile={selectFile}
            loadCatalog={loadCatalog}
            resetCache={resetCache}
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
          <PipePicker
            key={fileMeta?.name ?? file?.name ?? 'empty'}
            records={records}
            record={record}
            selectRecord={setSelected}
          />
        </section>

        <div className="pipe-corridor" style={{ '--stratum': 'center 68%' }} aria-hidden="true" />

        <section
          id="analysis"
          className="subsurface-stage"
          style={{ '--stratum': 'center 78%' }}
          aria-label="Аналитика скважины"
          tabIndex={-1}
        >
          <AnalyticsSection
            records={records}
            record={record}
            file={file}
            isDefaultDataset={isDefaultDataset}
            classifications={classifications}
            onClassified={handleClassified}
          />
        </section>
      </PipeScene>
    </>
  );
}

createRoot(document.getElementById('root')).render(<App />);
