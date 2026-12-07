import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { dataset, mockApi, page, reader, renderAt, reply, resetLibrary, surahList, translationList, verse } from "./test-utils";

function quranRoutes(extra = {}) {
  return {
    "GET /quran/surahs/": surahList,
    "GET /quran/juz/": { results: [{ juz: 1, start_key: "quran:1:1", end_key: "quran:1:3", verse_count: 3 }] },
    "GET /quran/translations/": translationList,
    "GET /quran/reciters/": { results: [] },
    "GET /quran/surahs/1/verses/": ({ params }) => page([1, 2, 3].map((n) => verse(n, (params.get("translations") || "").split(",").filter(Boolean)))),
    ...extra,
  };
}

describe("Quran index", () => {
  beforeEach(resetLibrary);
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it("lists surahs and juz with the text dataset attribution", async () => {
    mockApi(quranRoutes());
    renderAt("#/quran");
    const link = await screen.findByRole("link", { name: /1\. Synthetic Surah/ });
    expect(link).toHaveAttribute("href", "#/quran/1");
    expect(screen.getByRole("link", { name: /Juz 1/ })).toHaveAttribute("href", "#/quran/juz/1");
    expect(screen.getByText(/Synthetic text dataset/)).toHaveTextContent("License: Synthetic licence");
  });

  it("shows an honest empty state when no Quran text is published", async () => {
    mockApi(quranRoutes({ "GET /quran/surahs/": { dataset: null, results: [] } }));
    renderAt("#/quran");
    expect(await screen.findByText("No Quran text has been published yet.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Surahs" })).not.toBeInTheDocument();
  });

  it("offers to resume at the saved verse with the percentage read", async () => {
    mockApi(quranRoutes({
      "GET /auth/session": { user: reader, csrf_token: "test-csrf" },
      "GET /library/progress/": { results: [{ kind: "quran", position_key: "quran:1:2", updated_at: "2026-01-01T00:00:00Z", percent: 12.345 }] },
    }));
    renderAt("#/quran");
    const resume = await screen.findByRole("link", { name: "Resume at 1:2" });
    expect(resume).toHaveAttribute("href", "#/quran/1?verse=2");
    expect(screen.getByText("12.3% of the Quran read")).toBeInTheDocument();
  });
});

describe("Quran reader", () => {
  beforeEach(resetLibrary);
  afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it("renders Uthmani text right-to-left with verse identifiers and translator attribution", async () => {
    const api = mockApi(quranRoutes());
    renderAt("#/quran/1");
    const article = await screen.findByRole("article", { name: "Verse 1:2" });
    const arabic = within(article).getByText("نص تجريبي 2");
    expect(arabic).toHaveAttribute("dir", "rtl");
    expect(arabic).toHaveAttribute("lang", "ar");
    expect(arabic).toHaveClass("quran-text");
    expect(within(article).getByText("synthetic verse 2 (en.synthetic)")).toBeInTheDocument();
    expect(within(article).getByText("— Synthetic Translator")).toBeInTheDocument();
    expect(screen.getByText(/First synthetic edition/)).toHaveTextContent("Synthetic Press, First synthetic edition, 2000 · License: Synthetic translation licence");
    const [request] = api.find("GET", "/quran/surahs/1/verses/");
    expect(request.params.get("translations")).toBe("en.synthetic");
    expect(request.params.get("page")).toBe("1");
  });

  it("requests the chosen translations in order and shows them side by side", async () => {
    const user = userEvent.setup();
    const api = mockApi(quranRoutes());
    renderAt("#/quran/1");
    await screen.findByRole("article", { name: "Verse 1:1" });
    await user.click(screen.getByRole("checkbox", { name: /Penerjemah Sintetis/ }));
    const article = await screen.findByRole("article", { name: "Verse 1:1" });
    await within(article).findByText("synthetic verse 1 (id.synthetic)");
    expect(api.find("GET", "/quran/surahs/1/verses/").at(-1).params.get("translations")).toBe("en.synthetic,id.synthetic");
    expect(within(article).getByText("synthetic verse 1 (id.synthetic)").parentElement.parentElement).toHaveClass("md:grid-cols-2");
    expect(JSON.parse(localStorage.getItem("library.translations"))).toEqual(["en.synthetic", "id.synthetic"]);
  });

  it("applies the Arabic font size and line spacing settings", async () => {
    mockApi(quranRoutes());
    renderAt("#/quran/1");
    const arabic = await screen.findByText("نص تجريبي 1");
    fireEvent.change(screen.getByRole("slider", { name: /Arabic text size/ }), { target: { value: "44" } });
    fireEvent.change(screen.getByRole("slider", { name: /Line spacing/ }), { target: { value: "2.8" } });
    expect(arabic).toHaveStyle({ fontSize: "44px", lineHeight: "2.8" });
  });

  it("shows an empty state when a surah has no published verses", async () => {
    mockApi(quranRoutes({ "GET /quran/surahs/1/verses/": page([]) }));
    renderAt("#/quran/1");
    expect(await screen.findByText("No verses have been published for this surah yet.")).toBeInTheDocument();
  });

  it("loads further pages on request", async () => {
    const user = userEvent.setup();
    const api = mockApi(quranRoutes({
      "GET /quran/surahs/1/verses/": ({ params }) => params.get("page") === "1"
        ? { count: 3, next: "http://backend/api/v1/quran/surahs/1/verses/?page=2", previous: null, results: [verse(1), verse(2)] }
        : { count: 3, next: null, previous: "x", results: [verse(3)] },
    }));
    renderAt("#/quran/1");
    await user.click(await screen.findByRole("button", { name: "Load more verses" }));
    expect(await screen.findByRole("article", { name: "Verse 1:3" })).toBeInTheDocument();
    expect(api.find("GET", "/quran/surahs/1/verses/").map((c) => c.params.get("page"))).toEqual(["1", "2"]);
    expect(screen.queryByRole("button", { name: "Load more verses" })).not.toBeInTheDocument();
  });

  it("copies Arabic, translation and reference", async () => {
    const user = userEvent.setup();
    mockApi(quranRoutes());
    renderAt("#/quran/1");
    await user.click(await screen.findByRole("button", { name: "Copy verse 1:2" }));
    expect(await navigator.clipboard.readText()).toBe("نص تجريبي 2\n\nsynthetic verse 2 (en.synthetic) (Synthetic Translator)\n\nQuran 1:2");
    expect(screen.getByText("Verse 1:2 copied.")).toBeInTheDocument();
  });

  it("shares with the Web Share API, or copies the verse link when it is unavailable", async () => {
    const user = userEvent.setup();
    mockApi(quranRoutes());
    renderAt("#/quran/1");
    await user.click(await screen.findByRole("button", { name: "Share verse 1:2" }));
    expect(await navigator.clipboard.readText()).toBe(`${window.location.origin}/library.html#/quran/1/2`);
    expect(screen.getByText("Link to 1:2 copied.")).toBeInTheDocument();

    const share = vi.fn().mockResolvedValue();
    Object.defineProperty(navigator, "share", { value: share, configurable: true });
    try {
      await user.click(screen.getByRole("button", { name: "Share verse 1:3" }));
      expect(share).toHaveBeenCalledWith({ title: "Quran 1:3", url: `${window.location.origin}/library.html#/quran/1/3` });
    } finally {
      delete navigator.share;
    }
  });

  it("asks guests to sign in instead of bookmarking", async () => {
    const user = userEvent.setup();
    const api = mockApi(quranRoutes());
    renderAt("#/quran/1");
    await screen.findByRole("button", { name: "Sign in" });
    await user.click(within(await screen.findByRole("article", { name: "Verse 1:1" })).getByRole("button", { name: "Bookmark" }));
    expect(screen.getByRole("dialog", { name: "Welcome back" })).toBeInTheDocument();
    expect(screen.getByText("Sign in to save bookmarks.")).toBeInTheDocument();
    expect(api.find("POST", "/library/bookmarks/")).toHaveLength(0);
  });

  it("bookmarks a verse for a signed-in reader", async () => {
    const user = userEvent.setup();
    const api = mockApi(quranRoutes({
      "GET /auth/session": { user: reader, csrf_token: "test-csrf" },
      "POST /library/bookmarks/": reply(201, { id: 5, target_key: "quran:1:1", kind: "quran_verse", collection: null, note: "", label: "Synthetic Surah 1:1" }),
    }));
    renderAt("#/quran/1");
    await screen.findByRole("button", { name: "Sign out" });
    const article = await screen.findByRole("article", { name: "Verse 1:1" });
    await user.click(within(article).getByRole("button", { name: "Bookmark" }));
    expect(await within(article).findByRole("button", { name: "Bookmarked" })).toBeInTheDocument();
    const [request] = api.find("POST", "/library/bookmarks/");
    expect(request.body).toEqual({ target_key: "quran:1:1", collection: null, note: "" });
    expect(request.headers["X-CSRFToken"]).toBe("test-csrf");
  });

  it("saves the reading position once, after the reader settles on a verse", async () => {
    const observers = [];
    vi.stubGlobal("IntersectionObserver", class {
      constructor(callback) { this.callback = callback; this.targets = []; observers.push(this); }
      observe(target) { this.targets.push(target); }
      disconnect() {}
    });
    const api = mockApi(quranRoutes({
      "GET /auth/session": { user: reader, csrf_token: "test-csrf" },
      "PUT /library/progress/quran/": { kind: "quran", position_key: "quran:1:2", percent: 50 },
    }));
    renderAt("#/quran/1");
    await screen.findByRole("button", { name: "Sign out" });
    await screen.findByRole("article", { name: "Verse 1:3" });
    await waitFor(() => expect(observers.at(-1)?.targets).toHaveLength(3));
    const observer = observers.at(-1);
    vi.useFakeTimers();
    act(() => observer.callback([{ isIntersecting: true, target: observer.targets[0] }]));
    act(() => vi.advanceTimersByTime(1000));
    act(() => observer.callback([{ isIntersecting: false, target: observer.targets[0] }, { isIntersecting: true, target: observer.targets[1] }]));
    act(() => vi.advanceTimersByTime(1999));
    expect(api.find("PUT", "/library/progress/quran/")).toHaveLength(0);
    act(() => vi.advanceTimersByTime(1));
    const puts = api.find("PUT", "/library/progress/quran/");
    expect(puts).toHaveLength(1);
    expect(puts[0].body).toEqual({ position_key: "quran:1:2" });
  });

  it("hides the page chrome in focus mode", async () => {
    const user = userEvent.setup();
    mockApi(quranRoutes());
    renderAt("#/quran/1");
    await user.click(await screen.findByRole("button", { name: "Focus mode" }));
    expect(screen.queryByRole("navigation", { name: "Primary" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Reading settings" })).not.toBeInTheDocument();
    expect(screen.getByRole("article", { name: "Verse 1:1" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.getByRole("navigation", { name: "Primary" })).toBeInTheDocument();
  });
});

describe("Verse page", () => {
  beforeEach(resetLibrary);
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  const tafsirWork = { slug: "synthetic-tafsir", title: "Synthetic Tafsir", author: "Synthetic Author", edition: "Synthetic edition 2", language: "ar", license: "Synthetic tafsir licence", attribution: "Synthetic tafsir attribution", dataset };
  const routes = (extra = {}) => quranRoutes({
    "GET /quran/verses/1/2/": { ...verse(2, ["en.synthetic"]), surah_info: { number: 1, name_ar: "نص تجريبي", transliteration: "Synthetic Surah" }, tafsir_works: ["synthetic-tafsir"], dataset },
    "GET /tafsir/works/": { results: [tafsirWork] },
    "GET /tafsir/entries/": { results: [{ key: "tafsir:synthetic-tafsir:1:2-3", work: { slug: "synthetic-tafsir", title: "Synthetic Tafsir", author: "Synthetic Author", edition: "Synthetic edition 2", language: "ar" }, surah: 1, verse_start: 2, verse_end: 3, volume: 4, page: 56, text_original: "نص تجريبي للتفسير", text_translation: "synthetic tafsir translation" }] },
    "GET /xref/": { key: "quran:1:2", results: [
      { subject_key: "quran:1:2", predicate: "related_verse", object_key: "quran:1:3", direction: "outgoing", provenance: "source", status: "accepted", provenance_detail: "", dataset },
      { subject_key: "hadith:synthetic:7", predicate: "hadith_cites_verse", object_key: "quran:1:2", direction: "incoming", provenance: "editorial", status: "accepted", provenance_detail: "", dataset: null },
      { subject_key: "quran:1:2", predicate: "verse_mentions_topic", object_key: "topic:synthetic-topic", direction: "outgoing", provenance: "ai_inferred", status: "proposed", provenance_detail: "", dataset: null },
    ] },
    ...extra,
  });

  it("shows tafsir with work, author, edition, volume and page", async () => {
    const api = mockApi(routes());
    renderAt("#/quran/1/2");
    const entry = await screen.findByRole("article", { name: "Synthetic Tafsir on 1:2" });
    expect(within(entry).getByText("By Synthetic Author · Edition: Synthetic edition 2 · Volume 4 · Page 56")).toBeInTheDocument();
    expect(within(entry).getByText("نص تجريبي للتفسير")).toBeInTheDocument();
    expect(within(entry).getByText("synthetic tafsir translation")).toBeInTheDocument();
    expect(within(entry).getByRole("link", { name: "1:3" })).toHaveAttribute("href", "#/quran/1/3");
    expect(within(entry).getByRole("button", { name: "Bookmark tafsir" })).toBeInTheDocument();
    expect(within(entry).getByText(/Tafsir source/)).toHaveTextContent("Synthetic tafsir licence");
    const [request] = api.find("GET", "/tafsir/entries/");
    expect(request.params.get("verse")).toBe("1:2");
    expect(request.params.get("works")).toBe("synthetic-tafsir");
  });

  it("says so when no tafsir is published for the verse", async () => {
    mockApi(routes({ "GET /quran/verses/1/2/": { ...verse(2), surah_info: { number: 1 }, tafsir_works: [], dataset } }));
    renderAt("#/quran/1/2");
    expect(await screen.findByText("No tafsir has been published for this verse yet.")).toBeInTheDocument();
  });

  it("labels cross-references by provenance and keeps AI suggestions distinct", async () => {
    mockApi(routes());
    renderAt("#/quran/1/2");
    const panel = (await screen.findByRole("heading", { name: "Cross-references" })).parentElement;
    await within(panel).findByRole("link", { name: "Quran 1:3" });
    for (const label of ["Stated in the source", "Editorial metadata", "AI suggestion — not reviewed"]) {
      expect(within(panel).getByRole("heading", { name: label })).toBeInTheDocument();
    }
    expect(within(panel).getByRole("link", { name: "Quran 1:3" })).toHaveAttribute("href", "#/quran/1/3");
    expect(within(panel).getByRole("link", { name: "Hadith synthetic 7" })).toHaveAttribute("href", "#/hadith/synthetic/7");
    const ai = within(panel).getByRole("link", { name: "Topic: synthetic-topic" }).closest("li");
    expect(ai).toHaveAttribute("data-provenance", "ai_inferred");
    expect(ai).toHaveClass("border-dashed");
    expect(within(ai).getByText("AI suggestion — not reviewed")).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: "Quran 1:3" }).closest("li")).not.toHaveClass("border-dashed");
    expect(within(panel).getByText(/have not been reviewed/)).toBeInTheDocument();
  });

  it("shows a not-found state for a verse that is not published", async () => {
    mockApi(routes({ "GET /quran/verses/1/2/": reply(404, { detail: "Not found." }) }));
    renderAt("#/quran/1/2");
    expect(await screen.findByText("This verse is not available in the published data.")).toBeInTheDocument();
  });
});

describe("Quran search", () => {
  beforeEach(resetLibrary);
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it("searches with the query and translation and links each result", async () => {
    const api = mockApi(quranRoutes({
      "GET /quran/search/": page([{ key: "quran:1:2", surah: 1, number: 2, text_uthmani: "نص تجريبي 2", translation: { identifier: "en.synthetic", text: "synthetic verse 2" }, match: "translation" }]),
    }));
    renderAt("#/search?q=synthetic&translation=en.synthetic");
    expect(await screen.findByRole("link", { name: "1:2" })).toHaveAttribute("href", "#/quran/1/2");
    expect(screen.getByText("Matched the translation")).toBeInTheDocument();
    const [request] = api.find("GET", "/quran/search/");
    expect(request.params.get("q")).toBe("synthetic");
    expect(request.params.get("translation")).toBe("en.synthetic");
  });

  it("does not send queries shorter than two characters", async () => {
    const api = mockApi(quranRoutes());
    renderAt("#/search?q=a");
    expect(await screen.findByText("Enter at least 2 characters to search.")).toBeInTheDocument();
    expect(api.find("GET", "/quran/search/")).toHaveLength(0);
  });
});
