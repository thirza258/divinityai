import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, page, renderAt, resetLibrary, surahList, translationList, verse } from "./test-utils";

const routes = {
  "GET /quran/surahs/": surahList,
  "GET /quran/juz/": { results: [] },
  "GET /quran/translations/": translationList,
  "GET /quran/reciters/": { results: [] },
  "GET /quran/surahs/1/verses/": page([verse(1)]),
  "GET /hadith/collections/": { results: [] },
};

describe("Library shell", () => {
  beforeEach(resetLibrary);
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it("links to every section and marks the current one", async () => {
    mockApi(routes);
    renderAt("#/hadith");
    const nav = screen.getByRole("navigation", { name: "Primary" });
    expect(within(nav).getByRole("link", { name: "Home" })).toHaveAttribute("href", "/");
    expect(within(nav).getByRole("link", { name: "Quran" })).toHaveAttribute("href", "#/quran");
    expect(within(nav).getByRole("link", { name: "Bookmarks" })).toHaveAttribute("href", "#/bookmarks");
    expect(within(nav).getByRole("link", { name: "AI Q&A" })).toHaveAttribute("href", "/chat.html");
    expect(within(nav).getByRole("link", { name: "Hadith" })).toHaveAttribute("aria-current", "page");
    expect(await screen.findByText("No hadith collections have been published yet.")).toBeInTheDocument();
  });

  it("follows hash changes from the surah list to the reader", async () => {
    const user = userEvent.setup();
    mockApi(routes);
    renderAt("#/quran");
    await user.click(await screen.findByRole("link", { name: /1\. Synthetic Surah/ }));
    expect(await screen.findByRole("heading", { name: "Synthetic Surah (1)" })).toBeInTheDocument();
    expect(await screen.findByRole("article", { name: "Verse 1:1" })).toBeInTheDocument();
    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(breadcrumb).getByRole("link", { name: "Quran" })).toHaveAttribute("href", "#/quran");
    await act(async () => { window.location.hash = "#/quran"; });
    expect(await screen.findByRole("heading", { name: "The Quran" })).toBeInTheDocument();
  });

  it("shows a not-found view for unknown routes", () => {
    mockApi(routes);
    renderAt("#/elsewhere");
    expect(screen.getByText(/This page does not exist/)).toBeInTheDocument();
  });

  it("follows the system colour scheme until the reader picks a theme, then remembers it", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("matchMedia", vi.fn(() => ({ matches: true })));
    mockApi(routes);
    renderAt("#/quran");
    expect(document.documentElement).toHaveClass("dark");
    await user.click(screen.getByRole("button", { name: "Switch to light theme" }));
    expect(document.documentElement).not.toHaveClass("dark");
    expect(JSON.parse(localStorage.getItem("library.theme"))).toBe("light");
    await user.click(screen.getByRole("button", { name: "Switch to dark theme" }));
    expect(document.documentElement).toHaveClass("dark");
    expect(JSON.parse(localStorage.getItem("library.theme"))).toBe("dark");
  });

  it("shows sign-in for guests and the account name with sign-out for readers", async () => {
    const user = userEvent.setup();
    mockApi({ ...routes, "GET /auth/session": { user: { id: 1, name: "Test Reader" }, csrf_token: "test-csrf" }, "POST /auth/logout": { user: null, csrf_token: "next" } });
    renderAt("#/quran");
    await user.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.queryByText("Test Reader")).not.toBeInTheDocument();
  });
});
