import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { apiRequest } from "../api";

// Session, sign-in prompt and focus mode, provided by Library.jsx.
export const LibraryContext = createContext({ user: null, requireSignIn: () => {}, focus: false, setFocus: () => {} });
export const useLibrary = () => useContext(LibraryContext);

export const MAX_TRANSLATIONS = 3;

export function withParams(path, params) {
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== "" && value != null)).toString();
  return query ? `${path}${path.includes("?") ? "&" : "?"}${query}` : path;
}

// GET `path` (null = idle). Results are tagged with their request key so a
// stale response never shows under a newer path, and loading is derived.
export function useApi(path, revision = 0) {
  const key = path ? `${path}|${revision}` : null;
  const [result, setResult] = useState({ key: null });
  useEffect(() => {
    if (!path) return undefined;
    const controller = new AbortController();
    apiRequest(path, { signal: controller.signal }).then(
      (data) => setResult({ key, data }),
      (error) => { if (!controller.signal.aborted) setResult({ key, error }); },
    );
    return () => controller.abort();
  }, [path, key]);
  const current = result.key === key ? result : {};
  return { data: current.data ?? null, error: current.error ?? null, loading: Boolean(key) && result.key !== key };
}

// DRF page-number pagination. `next` is an absolute URL the API helper cannot
// follow, so it is only used as the "has more" flag and pages are counted here.
export function usePaged(path, revision = 0) {
  const key = path ? `${path}|${revision}` : null;
  const [state, setState] = useState({ key: null, items: [] });
  const busy = useRef(false);
  useEffect(() => {
    if (!path) return undefined;
    const controller = new AbortController();
    apiRequest(withParams(path, { page: 1 }), { signal: controller.signal }).then(
      (data) => setState({ key, items: data.results || [], count: data.count ?? 0, page: 1, hasNext: Boolean(data.next) }),
      (error) => { if (!controller.signal.aborted) setState({ key, items: [], error }); },
    );
    return () => controller.abort();
  }, [path, key]);

  const loadMore = useCallback(async () => {
    if (busy.current || state.key !== key || !state.hasNext) return;
    busy.current = true;
    setState((s) => ({ ...s, loadingMore: true, moreError: null }));
    try {
      const data = await apiRequest(withParams(path, { page: state.page + 1 }));
      setState((s) => s.key === key ? { ...s, items: [...s.items, ...(data.results || [])], page: s.page + 1, hasNext: Boolean(data.next), loadingMore: false } : s);
    } catch (error) {
      setState((s) => s.key === key ? { ...s, loadingMore: false, moreError: error } : s);
    } finally {
      busy.current = false;
    }
  }, [key, path, state]);

  const update = useCallback((change) => setState((s) => ({ ...s, items: change(s.items) })), []);
  const current = state.key === key ? state : { items: [] };
  return {
    items: current.items, count: current.count ?? 0, hasNext: Boolean(current.hasNext),
    loading: Boolean(key) && state.key !== key, error: current.error ?? null,
    loadingMore: Boolean(current.loadingMore), moreError: current.moreError ?? null, loadMore, update,
  };
}

export function useStoredState(name, initial) {
  const [value, setValue] = useState(() => {
    try {
      const stored = localStorage.getItem(name);
      return stored === null ? initial : JSON.parse(stored);
    } catch {
      return initial;
    }
  });
  useEffect(() => {
    try { localStorage.setItem(name, JSON.stringify(value)); } catch { /* storage unavailable */ }
  }, [name, value]);
  return [value, setValue];
}

// Selected translation identifiers (request order = column order), persisted.
// `ids` stays null until the list has loaded so verses are fetched once.
export function useTranslationChoice() {
  const info = useApi("/quran/translations/");
  const available = info.data?.results || [];
  const [stored, setStored] = useStoredState("library.translations", null);
  const chosen = (stored ?? available.slice(0, 1).map((t) => t.identifier))
    .filter((id) => available.some((t) => t.identifier === id))
    .slice(0, MAX_TRANSLATIONS);
  const toggle = (id) => setStored(chosen.includes(id) ? chosen.filter((x) => x !== id) : [...chosen, id].slice(0, MAX_TRANSLATIONS));
  return { available, chosen, toggle, ids: info.loading ? null : chosen.join(","), loading: info.loading, error: info.error };
}

export function useReadingPrefs() {
  const [fontSize, setFontSize] = useStoredState("library.fontSize", 32);
  const [lineHeight, setLineHeight] = useStoredState("library.lineHeight", 2.2);
  return { fontSize, setFontSize, lineHeight, setLineHeight };
}
