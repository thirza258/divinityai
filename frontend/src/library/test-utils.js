import { createElement } from "react";
import { render } from "@testing-library/react";
import { vi } from "vitest";
import Library from "./Library";

// Synthetic fixtures only: no real Quran or hadith text in tests.
export const dataset = {
  identifier: "synthetic-text", version: "1", name: "Synthetic text dataset",
  license: "Synthetic licence", attribution: "Synthetic attribution", source_url: "https://example.org/source",
};
export const reader = { id: 1, name: "Test Reader", email: "reader@example.com" };
export const surahList = {
  dataset,
  results: [{ number: 1, key: "quran:1", name_ar: "نص تجريبي", transliteration: "Synthetic Surah", translation: "Synthetic opening", revelation_type: "meccan", verse_count: 3 }],
};
export const translationList = {
  results: [
    { identifier: "en.synthetic", language: "en", translator: "Synthetic Translator", publisher: "Synthetic Press", edition: "First synthetic edition", publication_year: 2000, license: "Synthetic translation licence", source_url: "https://example.org/en", dataset },
    { identifier: "id.synthetic", language: "id", translator: "Penerjemah Sintetis", publisher: "Synthetic Press ID", edition: "Edisi sintetis", publication_year: 2001, license: "Synthetic translation licence", source_url: "https://example.org/id", dataset },
  ],
};
const translators = Object.fromEntries(translationList.results.map((t) => [t.identifier, t.translator]));

export function verse(number, ids = [], surah = 1) {
  return {
    key: `quran:${surah}:${number}`, surah, number, global_number: number, text_uthmani: `نص تجريبي ${number}`,
    juz: 1, hizb: 1, rub: 1, sajdah: null, page: 1,
    translations: ids.map((id) => ({ identifier: id, language: id.split(".")[0], translator: translators[id], text: `synthetic verse ${number} (${id})` })),
  };
}

export const page = (results, next = null) => ({ count: results.length, next, previous: null, results });

const REPLY = Symbol("reply");
export const reply = (status, data = null) => ({ [REPLY]: true, status, data });

// Routes fetch by "METHOD /path/" (without /api/v1). A handler is data, a
// reply(status, data), or a function of {params, body}. Unknown routes are 404.
export function mockApi(routes = {}) {
  const calls = [];
  const all = { "GET /auth/session": { user: null, csrf_token: "test-csrf" }, ...routes };
  const fetchMock = vi.fn((url, options = {}) => {
    const parsed = new URL(url, "http://localhost");
    const path = parsed.pathname.replace(/^\/api\/v1/, "");
    const method = options.method || "GET";
    const body = options.body ? JSON.parse(options.body) : undefined;
    calls.push({ method, path, params: parsed.searchParams, body, headers: options.headers || {} });
    let result = all[`${method} ${path}`];
    if (typeof result === "function") result = result({ params: parsed.searchParams, body });
    const { status, data } = result === undefined ? reply(404, { detail: "Not found." }) : result[REPLY] ? result : reply(200, result);
    return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(structuredClone(data)) });
  });
  vi.stubGlobal("fetch", fetchMock);
  return {
    calls,
    find: (method, path) => calls.filter((c) => c.method === method && c.path === path),
  };
}

export function renderAt(hash) {
  window.location.hash = hash;
  return render(createElement(Library));
}

// Node 25's built-in localStorage shadows jsdom's and has no methods without
// --localstorage-file, so tests get an in-memory Storage.
function memoryStorage() {
  const items = new Map();
  return {
    getItem: (name) => (items.has(name) ? items.get(name) : null),
    setItem: (name, value) => items.set(name, String(value)),
    removeItem: (name) => items.delete(name),
    clear: () => items.clear(),
  };
}

export function resetLibrary() {
  vi.stubGlobal("localStorage", memoryStorage());
  document.documentElement.classList.remove("dark");
  vi.stubGlobal("scrollTo", vi.fn());
}
