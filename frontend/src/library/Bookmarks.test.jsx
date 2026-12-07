import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, page, reader, renderAt, reply, resetLibrary } from "./test-utils";

describe("Bookmarks", () => {
  let collections;
  let bookmarks;
  let api;

  function signedIn() {
    api = mockApi({
      "GET /auth/session": { user: reader, csrf_token: "test-csrf" },
      "GET /library/collections/": () => ({ results: collections }),
      "POST /library/collections/": ({ body }) => { collections.push({ id: 2, created_at: "2026-01-02T00:00:00Z", description: "", ...body }); return reply(201, collections.at(-1)); },
      "PATCH /library/collections/1/": ({ body }) => Object.assign(collections[0], body),
      "DELETE /library/collections/1/": () => { collections = collections.filter((c) => c.id !== 1); return reply(204); },
      "GET /library/bookmarks/": () => page(bookmarks),
      "PATCH /library/bookmarks/5/": ({ body }) => ({ ...bookmarks[0], ...body }),
      "DELETE /library/bookmarks/5/": () => reply(204),
    });
  }

  beforeEach(() => {
    resetLibrary();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    collections = [{ id: 1, name: "Synthetic study", description: "", created_at: "2026-01-01T00:00:00Z" }];
    bookmarks = [{ id: 5, target_key: "quran:1:2", kind: "quran_verse", collection: null, note: "First synthetic note", label: "Synthetic Surah 1:2", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" }];
  });
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it("keeps bookmarks private to signed-in readers", async () => {
    const user = userEvent.setup();
    const guest = mockApi();
    renderAt("#/bookmarks");
    await user.click(await within(screen.getByRole("main")).findByRole("button", { name: "Sign in" }));
    expect(screen.getByRole("dialog", { name: "Welcome back" })).toBeInTheDocument();
    expect(guest.calls.some((c) => c.path.startsWith("/library/"))).toBe(false);
  });

  it("lists bookmarks with labels linking to the source and offers exports", async () => {
    signedIn();
    renderAt("#/bookmarks");
    expect(await screen.findByRole("link", { name: "Synthetic Surah 1:2" })).toHaveAttribute("href", "#/quran/1/2");
    expect(screen.getByText("First synthetic note")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Export JSON" })).toHaveAttribute("href", "/api/v1/library/bookmarks/export/?format=json");
    expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute("href", "/api/v1/library/bookmarks/export/?format=csv");
    expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute("download");
  });

  it("creates, renames and deletes collections", async () => {
    const user = userEvent.setup();
    signedIn();
    renderAt("#/bookmarks");
    await user.type(await screen.findByRole("textbox", { name: "New collection" }), "Synthetic evening");
    await user.click(screen.getByRole("button", { name: "Create" }));
    expect(await screen.findByRole("button", { name: "Rename Synthetic evening" })).toBeInTheDocument();
    expect(api.find("POST", "/library/collections/")[0].body).toEqual({ name: "Synthetic evening" });

    await user.click(screen.getByRole("button", { name: "Rename Synthetic study" }));
    const name = screen.getByRole("textbox", { name: "New name for Synthetic study" });
    await user.clear(name);
    await user.type(name, "Synthetic morning");
    await user.click(screen.getByRole("button", { name: "Save name" }));
    expect(await screen.findByRole("button", { name: "Rename Synthetic morning" })).toBeInTheDocument();
    expect(api.find("PATCH", "/library/collections/1/")[0].body).toEqual({ name: "Synthetic morning" });

    await user.click(screen.getByRole("button", { name: "Delete Synthetic morning" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Delete Synthetic morning" })).not.toBeInTheDocument());
    expect(window.confirm).toHaveBeenCalled();
    expect(api.find("DELETE", "/library/collections/1/")).toHaveLength(1);
  });

  it("edits a note, moves a bookmark to a collection and deletes it", async () => {
    const user = userEvent.setup();
    signedIn();
    renderAt("#/bookmarks");
    await user.click(await screen.findByRole("button", { name: "Edit note for Synthetic Surah 1:2" }));
    const note = screen.getByRole("textbox", { name: "Note for Synthetic Surah 1:2" });
    await user.clear(note);
    await user.type(note, "Revised synthetic note");
    await user.click(screen.getByRole("button", { name: "Save note" }));
    expect(await screen.findByText("Revised synthetic note")).toBeInTheDocument();
    expect(api.find("PATCH", "/library/bookmarks/5/")[0].body).toEqual({ note: "Revised synthetic note" });

    await user.selectOptions(screen.getByRole("combobox", { name: "Collection for Synthetic Surah 1:2" }), "Synthetic study");
    await waitFor(() => expect(api.find("PATCH", "/library/bookmarks/5/")).toHaveLength(2));
    expect(api.find("PATCH", "/library/bookmarks/5/")[1].body).toEqual({ collection: 1 });

    await user.click(screen.getByRole("button", { name: "Delete bookmark Synthetic Surah 1:2" }));
    await waitFor(() => expect(screen.queryByRole("link", { name: "Synthetic Surah 1:2" })).not.toBeInTheDocument());
    expect(api.find("DELETE", "/library/bookmarks/5/")).toHaveLength(1);
  });

  it("searches and filters by type and collection", async () => {
    const user = userEvent.setup();
    signedIn();
    renderAt("#/bookmarks");
    await screen.findByRole("link", { name: "Synthetic Surah 1:2" });
    await user.type(screen.getByRole("searchbox", { name: "Search notes and labels" }), "synthetic");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Type" }), "hadith");
    await user.selectOptions(screen.getByRole("combobox", { name: "Collection" }), "Synthetic study");
    await waitFor(() => expect(Object.fromEntries(api.find("GET", "/library/bookmarks/").at(-1).params)).toEqual({ q: "synthetic", kind: "hadith", collection: "1", page: "1" }));
  });

  it("shows an empty state when there are no bookmarks", async () => {
    bookmarks = [];
    signedIn();
    renderAt("#/bookmarks");
    expect(await screen.findByText(/No bookmarks yet/)).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Collections" })).getByText("Synthetic study")).toBeInTheDocument();
  });
});
