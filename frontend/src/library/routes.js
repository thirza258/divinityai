import { useMemo, useSyncExternalStore } from "react";

// Hash routes for library.html. Pure helpers so routing is testable without a DOM.

function decode(part) {
  try {
    return decodeURIComponent(part);
  } catch {
    return part;
  }
}

const number = (value) => (/^\d+$/.test(value || "") ? Number(value) : 0);

export function parseRoute(hash) {
  const [path, search = ""] = hash.replace(/^#/, "").split("?");
  const parts = path.split("/").filter(Boolean).map(decode);
  const query = Object.fromEntries(new URLSearchParams(search));
  const [section, a, b] = parts;
  const size = parts.length;
  if (!section || (section === "quran" && size === 1)) return { name: "quran", query };
  if (section === "quran" && a === "juz" && size === 3 && number(b)) return { name: "juz", juz: number(b), query };
  if (section === "quran" && size === 2 && number(a)) return { name: "surah", surah: number(a), query };
  if (section === "quran" && size === 3 && number(a) && number(b)) return { name: "verse", surah: number(a), verse: number(b), query };
  if (section === "search" && size === 1) return { name: "search", query };
  if (section === "hadith" && size === 1) return { name: "hadith", query };
  if (section === "hadith" && size === 3) return { name: "hadithDetail", collection: a, number: b, query };
  if (section === "bookmarks" && size === 1) return { name: "bookmarks", query };
  return { name: "notFound", query };
}

// Build "#/path?a=1" from params, dropping empty values.
export function hashWith(path, params = {}) {
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== "" && value != null)).toString();
  return `#${path}${query ? `?${query}` : ""}`;
}

// Canonical keys (knowledge/keys.py) to the library route that shows them.
export function keyToHref(key) {
  const [type, ...rest] = String(key || "").split(":");
  if (type === "quran" && rest.length === 2) return `#/quran/${rest[0]}/${rest[1]}`;
  if (type === "quran" && rest.length === 1) return `#/quran/${rest[0]}`;
  if (type === "hadith" && rest.length === 2) return `#/hadith/${rest.map(encodeURIComponent).join("/")}`;
  if (type === "tafsir" && rest.length === 3) return `#/quran/${rest[1]}/${rest[2].split("-")[0]}`;
  if (type === "topic" && rest.length === 1) return hashWith("/hadith", { topic: rest[0] });
  return null;
}

export function keyLabel(key) {
  const [type, ...rest] = String(key || "").split(":");
  if (type === "quran") return `Quran ${rest.join(":")}`;
  if (type === "hadith") return `Hadith ${rest.join(" ")}`;
  if (type === "tafsir" && rest.length === 3) return `Tafsir ${rest[0]} on ${rest[1]}:${rest[2]}`;
  if (type === "topic") return `Topic: ${rest.join(":")}`;
  return String(key);
}

function subscribe(callback) {
  window.addEventListener("hashchange", callback);
  return () => window.removeEventListener("hashchange", callback);
}

export function useRoute() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  return useMemo(() => ({ ...parseRoute(hash), hash }), [hash]);
}
