// Session + IndexedDB cache for uploaded XLSX workbook, parsed catalog, and TabPFN v2 metrics.
// - Survives page reloads (F5 / Cmd+R) inside the active browser tab.
// - Auto-cleans when the browser tab closes (sessionStorage), when TTL expires (2 hours),
//   or when the model/schema version changes.

const CACHE_SCHEMA = 'v5-12pct-physics-calibrated';
const CACHE_TTL_MS = 2 * 60 * 60 * 1000; // 2 hours
const SESSION_KEY = 'w_corrosive_session_v2';
const IDB_NAME = 'w_corrosive_cache_v2';
const IDB_STORE = 'files';

function openDb() {
  if (typeof indexedDB === 'undefined') return Promise.resolve(null);
  return new Promise(resolve => {
    try {
      const req = indexedDB.open(IDB_NAME, 1);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(IDB_STORE)) {
          db.createObjectStore(IDB_STORE, { keyPath: 'id' });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

export function createSessionId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `s_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

export async function pruneExpiredFiles() {
  const db = await openDb();
  if (!db) return;
  try {
    const tx = db.transaction(IDB_STORE, 'readwrite');
    const store = tx.objectStore(IDB_STORE);
    const now = Date.now();
    const cursorReq = store.openCursor();
    cursorReq.onsuccess = () => {
      const cursor = cursorReq.result;
      if (!cursor) return;
      const rec = cursor.value;
      if (!rec || typeof rec.savedAt !== 'number' || now - rec.savedAt > CACHE_TTL_MS) {
        cursor.delete();
      }
      cursor.continue();
    };
  } catch {
    // Ignore storage errors in restricted/private browser contexts
  }
}

export function loadSessionState() {
  if (typeof sessionStorage === 'undefined') return null;
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (!raw) {
      pruneExpiredFiles();
      return null;
    }
    const parsed = JSON.parse(raw);
    const expired =
      !parsed ||
      parsed.version !== CACHE_SCHEMA ||
      typeof parsed.savedAt !== 'number' ||
      Date.now() - parsed.savedAt > CACHE_TTL_MS;
    if (expired) {
      sessionStorage.removeItem(SESSION_KEY);
      if (parsed?.sessionId) deleteCachedFile(parsed.sessionId);
      pruneExpiredFiles();
      return null;
    }
    return parsed;
  } catch {
    try {
      sessionStorage.removeItem(SESSION_KEY);
    } catch {
      // ignore
    }
    return null;
  }
}

export function saveSessionState(state) {
  if (typeof sessionStorage === 'undefined') return;
  try {
    const payload = {
      version: CACHE_SCHEMA,
      savedAt: Date.now(),
      sessionId: state.sessionId,
      fileMeta: state.fileMeta ?? null,
      records: state.records ?? null,
      selectedRow: state.selectedRow ?? null,
      classifications: state.classifications ?? {},
    };
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(payload));
  } catch {
    // QuotaExceededError or private mode — degrade gracefully without crashing UI
  }
}

export async function saveCachedFile(sessionId, file) {
  if (!sessionId || !file) return;
  const db = await openDb();
  if (!db) return;
  try {
    const tx = db.transaction(IDB_STORE, 'readwrite');
    tx.objectStore(IDB_STORE).put({
      id: sessionId,
      name: file.name,
      type: file.type || 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      lastModified: file.lastModified || Date.now(),
      savedAt: Date.now(),
      blob: file,
    });
  } catch {
    // ignore
  }
}

export async function loadCachedFile(sessionId) {
  if (!sessionId) return null;
  const db = await openDb();
  if (!db) return null;
  return new Promise(resolve => {
    try {
      const tx = db.transaction(IDB_STORE, 'readonly');
      const req = tx.objectStore(IDB_STORE).get(sessionId);
      req.onsuccess = () => {
        const rec = req.result;
        if (!rec || !rec.blob || Date.now() - (rec.savedAt || 0) > CACHE_TTL_MS) {
          if (rec) deleteCachedFile(sessionId);
          resolve(null);
          return;
        }
        try {
          const restored = new File([rec.blob], rec.name, {
            type: rec.type,
            lastModified: rec.lastModified,
          });
          resolve(restored);
        } catch {
          resolve(rec.blob);
        }
      };
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

export async function deleteCachedFile(sessionId) {
  if (!sessionId) return;
  const db = await openDb();
  if (!db) return;
  try {
    const tx = db.transaction(IDB_STORE, 'readwrite');
    tx.objectStore(IDB_STORE).delete(sessionId);
  } catch {
    // ignore
  }
}

export function clearSessionState(sessionId) {
  try {
    if (typeof sessionStorage !== 'undefined') sessionStorage.removeItem(SESSION_KEY);
  } catch {
    // ignore
  }
  if (sessionId) deleteCachedFile(sessionId);
}
