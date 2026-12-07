// Text helpers shared by the library views. No content is generated here:
// every string shown to readers comes from the API or is a fixed UI label.

// Exact labels required by docs/phase4-api-contract.md.
export const PROVENANCE_LABELS = {
  source: "Stated in the source",
  editorial: "Editorial metadata",
  ai_inferred: "AI suggestion — not reviewed",
};

export const BOOKMARK_KINDS = {
  quran_verse: "Quran verse",
  hadith: "Hadith",
  tafsir: "Tafsir",
};

export function formatVerseCopy(verse) {
  return [
    verse.text_uthmani,
    ...(verse.translations || []).map((t) => `${t.text} (${t.translator})`),
    `Quran ${verse.surah}:${verse.number}`,
  ].join("\n\n");
}

export function verseShareUrl(surah, verse) {
  return `${window.location.origin}/library.html#/quran/${surah}/${verse}`;
}

export function verseDomId(key) {
  return `verse-${String(key).replace(/:/g, "-")}`;
}

// The model stores alternate numbers as a JSON dict; tolerate lists and strings.
export function formatAlternateNumbers(value) {
  if (!value) return "";
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "object") return Object.entries(value).map(([scheme, n]) => `${scheme}: ${n}`).join(", ");
  return String(value);
}

// Links built from dataset metadata must stay plain web links.
export function webUrl(url) {
  return /^https?:\/\//i.test(url || "") ? url : null;
}
