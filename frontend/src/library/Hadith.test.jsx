import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { dataset, mockApi, page, renderAt, reply, resetLibrary } from "./test-utils";

const collections = { results: [{ slug: "synthetic", name_en: "Synthetic Collection", name_ar: "نص تجريبي", book_count: 1, hadith_count: 2 }] };
const summary = (number, gradings = []) => ({
  key: `hadith:synthetic:${number}`, collection: "synthetic", book: "1", chapter: "2", hadith_number: String(number),
  text_ar: "نص تجريبي", translation: { language: "en", translator: "Synthetic Translator", text: `synthetic hadith ${number}` },
  gradings, narrator: "Synthetic Narrator",
});
const detail = (overrides = {}) => ({
  key: "hadith:synthetic:7", collection: { slug: "synthetic", name_en: "Synthetic Collection", name_ar: "نص تجريبي" },
  book: { number: 1, name_en: "Synthetic Book", name_ar: "نص تجريبي" }, chapter: { number: 2, title_en: "Synthetic Chapter", title_ar: "نص تجريبي" },
  hadith_number: "7", alternate_numbers: { "scheme-a": "7a" }, text_ar: "نص تجريبي للحديث", narrator: "Synthetic Narrator",
  isnad: "synthetic isnad", source_edition: "Synthetic edition", translations: [{ language: "en", translator: "Synthetic Translator", text: "synthetic hadith 7" }],
  gradings: [{ grade: "synthetic-grade", grading_authority: "Synthetic Authority", source: "Synthetic grading source" }], dataset,
  ...overrides,
});

function routes(extra = {}) {
  return {
    "GET /hadith/collections/": collections,
    "GET /hadith/collections/synthetic/books/": { results: [{ number: 1, name_en: "Synthetic Book", name_ar: "نص تجريبي", hadith_count: 2 }] },
    "GET /hadith/collections/synthetic/books/1/chapters/": { results: [{ number: 2, title_en: "Synthetic Chapter", title_ar: "نص تجريبي" }] },
    "GET /hadith/": page([summary(7), summary(8, [{ grade: "synthetic-grade", grading_authority: "Synthetic Authority" }])]),
    "GET /xref/": { key: "hadith:synthetic:7", results: [] },
    ...extra,
  };
}

describe("Hadith explorer", () => {
  beforeEach(resetLibrary);
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it("shows an honest empty state when no collection is published", async () => {
    const api = mockApi(routes({ "GET /hadith/collections/": { results: [] } }));
    renderAt("#/hadith");
    expect(await screen.findByText("No hadith collections have been published yet.")).toBeInTheDocument();
    expect(api.find("GET", "/hadith/")).toHaveLength(0);
  });

  it("browses collection, book and chapter through links", async () => {
    const api = mockApi(routes());
    renderAt("#/hadith?collection=synthetic&book=1");
    const chapters = await screen.findByRole("navigation", { name: "Chapters" });
    expect(within(chapters).getByRole("link", { name: "2. Synthetic Chapter" })).toHaveAttribute("href", "#/hadith?collection=synthetic&book=1&chapter=2");
    expect(within(screen.getByRole("navigation", { name: "Books" })).getByRole("link", { name: "1. Synthetic Book" })).toHaveAttribute("aria-current", "page");
    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(breadcrumb).getByRole("link", { name: "Synthetic Collection" })).toHaveAttribute("href", "#/hadith?collection=synthetic");
    await waitFor(() => expect(api.find("GET", "/hadith/")).toHaveLength(1));
    const params = api.find("GET", "/hadith/")[0].params;
    expect(params.get("collection")).toBe("synthetic");
    expect(params.get("book")).toBe("1");
  });

  it("sends the chosen filters as request parameters", async () => {
    const user = userEvent.setup();
    const api = mockApi(routes());
    renderAt("#/hadith");
    await screen.findByText("synthetic hadith 7");
    await user.selectOptions(screen.getByRole("combobox", { name: "Collection" }), "synthetic");
    await user.type(screen.getByRole("textbox", { name: "Hadith number" }), "7");
    await user.type(screen.getByRole("searchbox", { name: "Text search" }), "synthetic text");
    await user.type(screen.getByRole("textbox", { name: "Narrator" }), "Synthetic Narrator");
    await user.type(screen.getByRole("textbox", { name: "Grade" }), "synthetic-grade");
    await user.type(screen.getByRole("textbox", { name: "Topic (slug)" }), "synthetic-topic");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    await waitFor(() => expect(api.find("GET", "/hadith/")).toHaveLength(2));
    const params = Object.fromEntries(api.find("GET", "/hadith/")[1].params);
    expect(params).toEqual({ collection: "synthetic", number: "7", q: "synthetic text", narrator: "Synthetic Narrator", grade: "synthetic-grade", topic: "synthetic-topic", page: "1" });
    expect(window.location.hash).toBe("#/hadith?collection=synthetic&number=7&q=synthetic+text&narrator=Synthetic+Narrator&grade=synthetic-grade&topic=synthetic-topic");
  });

  it("never implies a grading the dataset does not record", async () => {
    mockApi(routes());
    renderAt("#/hadith");
    const ungraded = (await screen.findByText("synthetic hadith 7")).closest("li");
    expect(within(ungraded).getByText("No grading recorded in this dataset")).toBeInTheDocument();
    const graded = screen.getByText("synthetic hadith 8").closest("li");
    expect(within(graded).getByText(/graded by Synthetic Authority/)).toBeInTheDocument();
    expect(within(graded).queryByText("No grading recorded in this dataset")).not.toBeInTheDocument();
  });
});

describe("Hadith detail", () => {
  beforeEach(resetLibrary);
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it("shows the full reference, isnad, gradings with authority and the dataset", async () => {
    mockApi(routes({ "GET /hadith/synthetic/7/": detail() }));
    renderAt("#/hadith/synthetic/7");
    expect(await screen.findByRole("heading", { name: "Synthetic Collection 7" })).toBeInTheDocument();
    expect(screen.getByText("1. Synthetic Book · نص تجريبي")).toBeInTheDocument();
    expect(screen.getByText("2. Synthetic Chapter · نص تجريبي")).toBeInTheDocument();
    expect(screen.getByText("scheme-a: 7a")).toBeInTheDocument();
    expect(screen.getByText("synthetic isnad")).toBeInTheDocument();
    expect(screen.getByText("Synthetic edition")).toBeInTheDocument();
    expect(screen.getByText("نص تجريبي للحديث")).toHaveAttribute("dir", "rtl");
    expect(screen.getByText("— Synthetic Translator (en)")).toBeInTheDocument();
    const grading = screen.getByRole("heading", { name: "Grading" }).parentElement;
    expect(grading).toHaveTextContent("synthetic-grade — graded by Synthetic Authority (Synthetic grading source)");
    expect(screen.getByText(/Hadith dataset: Synthetic text dataset/)).toHaveTextContent("License: Synthetic licence");
    expect(screen.getByRole("button", { name: "Bookmark" })).toBeInTheDocument();
    expect(await screen.findByText("No cross-references are recorded for this item.")).toBeInTheDocument();
  });

  it("states plainly when no grading is recorded", async () => {
    mockApi(routes({ "GET /hadith/synthetic/7/": detail({ gradings: [], isnad: "" }) }));
    renderAt("#/hadith/synthetic/7");
    const grading = (await screen.findByRole("heading", { name: "Grading" })).parentElement;
    expect(grading).toHaveTextContent("No grading recorded in this dataset");
    expect(screen.queryByRole("heading", { name: /isnad/ })).not.toBeInTheDocument();
  });

  it("shows a not-found state for an unpublished hadith", async () => {
    mockApi(routes({ "GET /hadith/synthetic/7/": reply(404, { detail: "Not found." }) }));
    renderAt("#/hadith/synthetic/7");
    expect(await screen.findByText("This hadith is not available in the published data.")).toBeInTheDocument();
  });
});
