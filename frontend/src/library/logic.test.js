import { describe, expect, it } from "vitest";
import { hashWith, keyLabel, keyToHref, parseRoute } from "./routes";
import { formatAlternateNumbers, formatVerseCopy, webUrl } from "./format";
import { buildQueue, nextIndex } from "./audio";

describe("parseRoute", () => {
  it.each([
    ["", { name: "quran" }],
    ["#/quran", { name: "quran" }],
    ["#/quran/2", { name: "surah", surah: 2 }],
    ["#/quran/juz/3", { name: "juz", juz: 3 }],
    ["#/quran/2/255", { name: "verse", surah: 2, verse: 255 }],
    ["#/search?q=synthetic", { name: "search", query: { q: "synthetic" } }],
    ["#/hadith?collection=synthetic&book=2", { name: "hadith", query: { collection: "synthetic", book: "2" } }],
    ["#/hadith/synthetic/52a", { name: "hadithDetail", collection: "synthetic", number: "52a" }],
    ["#/bookmarks", { name: "bookmarks" }],
    ["#/quran/0", { name: "notFound" }],
    ["#/quran/juz/x", { name: "notFound" }],
    ["#/elsewhere", { name: "notFound" }],
  ])("parses %s", (hash, expected) => {
    expect(parseRoute(hash)).toMatchObject(expected);
  });

  it("keeps the resume verse as a query parameter", () => {
    expect(parseRoute("#/quran/2?verse=255")).toMatchObject({ name: "surah", surah: 2, query: { verse: "255" } });
  });

  it("does not throw on malformed escapes", () => {
    expect(parseRoute("#/hadith/synthetic/%E0%A4%A").name).toBe("hadithDetail");
  });
});

describe("canonical keys", () => {
  it("links every key type to its route", () => {
    expect(keyToHref("quran:2:255")).toBe("#/quran/2/255");
    expect(keyToHref("quran:2")).toBe("#/quran/2");
    expect(keyToHref("hadith:synthetic:7 a")).toBe("#/hadith/synthetic/7%20a");
    expect(keyToHref("tafsir:synthetic-tafsir:2:255-257")).toBe("#/quran/2/255");
    expect(keyToHref("topic:synthetic-topic")).toBe("#/hadith?topic=synthetic-topic");
    expect(keyToHref("unknown:1")).toBeNull();
  });

  it("labels keys and builds filtered hashes", () => {
    expect(keyLabel("quran:2:255")).toBe("Quran 2:255");
    expect(keyLabel("hadith:synthetic:7")).toBe("Hadith synthetic 7");
    expect(hashWith("/hadith", { collection: "synthetic", book: "", grade: null })).toBe("#/hadith?collection=synthetic");
  });
});

describe("formatting", () => {
  it("copies Arabic, the selected translations and the reference", () => {
    const verse = { surah: 1, number: 2, text_uthmani: "نص تجريبي", translations: [{ text: "synthetic verse 2", translator: "Synthetic Translator" }] };
    expect(formatVerseCopy(verse)).toBe("نص تجريبي\n\nsynthetic verse 2 (Synthetic Translator)\n\nQuran 1:2");
  });

  it("renders alternate numbers from dicts, lists and strings", () => {
    expect(formatAlternateNumbers({ "scheme-a": "7a", "scheme-b": 9 })).toBe("scheme-a: 7a, scheme-b: 9");
    expect(formatAlternateNumbers(["7a", "8"])).toBe("7a, 8");
    expect(formatAlternateNumbers("7a")).toBe("7a");
    expect(formatAlternateNumbers({})).toBe("");
  });

  it("only allows web links from dataset metadata", () => {
    expect(webUrl("https://example.org")).toBe("https://example.org");
    expect(webUrl("javascript:alert(1)")).toBeNull();
    expect(webUrl(null)).toBeNull();
  });
});

describe("recitation queue", () => {
  const tracks = [1, 2, 3, 4].map((v) => ({ key: `quran:1:${v}`, url: `https://audio.example.org/${v}.mp3` }));
  const verses = (queue) => queue.map((t) => Number(t.key.split(":")[2]));

  it("plays the surah in order and stops after the last verse", () => {
    const queue = buildQueue(tracks);
    expect(verses(queue)).toEqual([1, 2, 3, 4]);
    expect(nextIndex(queue, 0)).toBe(1);
    expect(nextIndex(queue, 3)).toBe(-1);
  });

  it("repeats each verse N times", () => {
    expect(verses(buildQueue(tracks, { from: 2, to: 2, verseRepeat: 3 }))).toEqual([2, 2, 2]);
  });

  it("repeats a verse range, with per-verse repeats inside each round", () => {
    expect(verses(buildQueue(tracks, { from: 2, to: 3, rangeRepeat: 2 }))).toEqual([2, 3, 2, 3]);
    expect(verses(buildQueue(tracks, { from: 3, to: 4, verseRepeat: 2, rangeRepeat: 2 }))).toEqual([3, 3, 4, 4, 3, 3, 4, 4]);
  });

  it("returns an empty queue when the range has no audio", () => {
    expect(buildQueue(tracks, { from: 9, to: 10 })).toEqual([]);
  });
});
