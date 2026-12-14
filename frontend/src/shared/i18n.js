/* Minimal i18n for a multi-page app.
   English lives inline in the code as the fallback; other languages are flat
   key maps in /public/locales/<lang>.json. The locale is loaded once before
   a page renders, and switching language reloads the page, so t() can stay a
   plain function with no React state. */

export const LANGUAGES = [
  ["en", "English"],
  ["id", "Bahasa Indonesia"],
  ["ar", "العربية"],
  ["zh", "中文"],
  ["ja", "日本語"],
  ["ru", "Русский"],
  ["hi", "हिन्दी"],
  ["es", "Español"],
];

const SUPPORTED = new Set(LANGUAGES.map(([code]) => code));
const RTL = new Set(["ar"]);
const STORAGE_KEY = "lang";

let dict = {};
let current = "en";

function pick(code) {
  const base = (code || "").toLowerCase().split("-")[0];
  return SUPPORTED.has(base) ? base : null;
}

function readStored() {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function detectLanguage() {
  const fromQuery = pick(new URLSearchParams(window.location.search).get("lang"));
  if (fromQuery) {
    try {
      localStorage.setItem(STORAGE_KEY, fromQuery);
    } catch {
      /* storage blocked: the query parameter still applies to this page */
    }
    return fromQuery;
  }
  return pick(readStored()) || pick(navigator.language) || "en";
}

export function getLanguage() {
  return current;
}

/* Fetch the locale for the detected language and set <html lang/dir>.
   A failed fetch leaves English in place. */
export async function loadLocale(lang = detectLanguage()) {
  current = lang;
  document.documentElement.lang = lang;
  document.documentElement.dir = RTL.has(lang) ? "rtl" : "ltr";
  if (lang === "en") return;
  try {
    const response = await fetch(`/locales/${lang}.json`);
    if (response.ok) dict = await response.json();
  } catch {
    dict = {};
  }
}

export function setLanguage(lang) {
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    /* storage blocked: fall through to the query parameter */
  }
  const url = new URL(window.location.href);
  url.searchParams.set("lang", lang);
  window.location.assign(url.toString());
}

/* t("key", "English text {name}", { name }) */
export function t(key, fallback, vars) {
  const text = dict[key] ?? fallback;
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (match, name) => (name in vars ? String(vars[name]) : match));
}

/* For static pages: replace the text of every [data-i18n] element whose key
   exists in the locale. English markup stays as the fallback. */
export function translateDocument(root = document) {
  root.querySelectorAll("[data-i18n]").forEach((el) => {
    const text = dict[el.dataset.i18n];
    if (text != null) el.textContent = text;
  });
  root.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const text = dict[el.dataset.i18nPlaceholder];
    if (text != null) el.setAttribute("placeholder", text);
  });
  root.querySelectorAll("select[data-lang-switch]").forEach((select) => {
    select.replaceChildren(
      ...LANGUAGES.map(([code, label]) => new Option(label, code, false, code === current)),
    );
    select.addEventListener("change", () => setLanguage(select.value));
  });
}

/* Test hook: install a dictionary directly. */
export function __setDictionary(next, lang = "en") {
  dict = next;
  current = lang;
}
