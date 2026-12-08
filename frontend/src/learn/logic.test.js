import { describe, expect, it } from "vitest";
import {
  clampVerseRange, confidencePercent, parseTags, qualityFor, quizPayload, referenceHref, verseHref,
} from "./logic";

describe("learning logic", () => {
  it("maps review outcomes to SRS qualities", () => {
    expect(qualityFor("again")).toBe(1);
    expect(qualityFor("good")).toBe(4);
    expect(qualityFor("unknown")).toBe(3);
  });

  it("links canonical and human references to the reader", () => {
    expect(verseHref(2, 255)).toBe("/library.html#/quran/2/255");
    expect(referenceHref("quran:112:1")).toBe("/library.html#/quran/112/1");
    expect(referenceHref("Q 2:153")).toBe("/library.html#/quran/2/153");
    expect(referenceHref("Standard grammar reference")).toBeNull();
  });

  it("sanitises tags and quiz answers", () => {
    expect(parseTags(" tawhid, patience ,, ")).toEqual(["tawhid", "patience"]);
    expect(quizPayload({ 1: 0, 2: 3, 3: -1, 4: "x" })).toEqual({ 1: 0, 2: 3 });
  });

  it("clamps verse ranges and confidence", () => {
    expect(clampVerseRange("0", "9")).toEqual({ first: 1, last: 9 });
    expect(clampVerseRange("7", "2")).toEqual({ first: 7, last: 7 });
    expect(confidencePercent(0.556)).toBe(56);
    expect(confidencePercent("bad")).toBe(0);
  });
});