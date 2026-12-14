import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { __setDictionary, detectLanguage, loadLocale, t, translateDocument } from "./i18n";

// Node 25's built-in localStorage shadows jsdom's, so use an in-memory one.
beforeEach(() => {
  const items = new Map();
  vi.stubGlobal("localStorage", {
    getItem: (name) => (items.has(name) ? items.get(name) : null),
    setItem: (name, value) => items.set(name, String(value)),
  });
});

afterEach(() => {
  __setDictionary({});
  window.history.replaceState(null, "", "/");
  vi.unstubAllGlobals();
});

describe("t", () => {
  it("falls back to the inline English when the key is missing", () => {
    expect(t("missingKey", "Sign in")).toBe("Sign in");
  });

  it("uses the locale value and fills placeholders", () => {
    __setDictionary({ nextPrayer: "Berikutnya: {prayer} pukul {time}" }, "id");
    expect(t("nextPrayer", "Next: {prayer} at {time}", { prayer: "Asr", time: "15:10" }))
      .toBe("Berikutnya: Asr pukul 15:10");
  });

  it("leaves unknown placeholders in place", () => {
    expect(t("k", "Hello {name}", {})).toBe("Hello {name}");
  });
});

describe("detectLanguage", () => {
  it("prefers ?lang= and stores it", () => {
    window.history.replaceState(null, "", "/?lang=ar");
    expect(detectLanguage()).toBe("ar");
    expect(localStorage.getItem("lang")).toBe("ar");
  });

  it("ignores unsupported languages", () => {
    window.history.replaceState(null, "", "/?lang=xx");
    expect(detectLanguage()).toBe("en");
  });

  it("uses the stored choice", () => {
    localStorage.setItem("lang", "ja");
    expect(detectLanguage()).toBe("ja");
  });
});

describe("loadLocale", () => {
  it("fetches the locale and sets rtl for Arabic", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, json: async () => ({ signIn: "سجل دخول" }) })));
    await loadLocale("ar");
    expect(fetch).toHaveBeenCalledWith("/locales/ar.json");
    expect(document.documentElement.dir).toBe("rtl");
    expect(t("signIn", "Sign in")).toBe("سجل دخول");
    await loadLocale("en");
    expect(document.documentElement.dir).toBe("ltr");
  });
});

describe("translateDocument", () => {
  it("replaces text only for keys the locale has", () => {
    document.body.innerHTML = '<a data-i18n="navFAQ">FAQ</a><span data-i18n="nope">Keep</span>';
    __setDictionary({ navFAQ: "Tanya jawab" }, "id");
    translateDocument();
    expect(document.body.textContent).toBe("Tanya jawabKeep");
  });
});
