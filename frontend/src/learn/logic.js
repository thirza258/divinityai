export const QUALITY = { again: 1, hard: 3, good: 4, easy: 5 };

export function qualityFor(result) {
  return QUALITY[result] ?? 3;
}

export function confidencePercent(value) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return 0;
  return Math.round(Math.max(0, Math.min(1, numeric)) * 100);
}

export function verseHref(surah, verse) {
  return `/library.html#/quran/${surah}/${verse}`;
}

export function referenceHref(reference) {
  const value = String(reference || "");
  if (value.startsWith("quran:")) {
    const [, surah, verse] = value.split(":");
    return verseHref(surah, verse);
  }
  if (value.startsWith("Q ")) {
    const [surah, verse] = value.slice(2).split(":");
    return verseHref(surah, verse);
  }
  return null;
}

export function parseTags(value) {
  return String(value || "")
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean)
    .slice(0, 20);
}

export function quizPayload(answers) {
  return Object.fromEntries(
    Object.entries(answers)
      .filter(([, value]) => Number.isInteger(value) && value >= 0)
      .map(([key, value]) => [String(key), value]),
  );
}

export function clampVerseRange(start, end) {
  const first = Math.max(1, Number.parseInt(start, 10) || 1);
  const last = Math.max(first, Number.parseInt(end, 10) || first);
  return { first, last };
}