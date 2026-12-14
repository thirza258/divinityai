import { useState } from "react";
import { API_BASE, apiRequest } from "../api";
import { t } from "../shared/i18n";
import { BOOKMARK_KINDS } from "./format";
import { keyToHref } from "./routes";
import { useApi, useLibrary, usePaged, withParams } from "./hooks";
import { Breadcrumbs, Empty, ErrorMessage, Loading } from "./ui";

const EXPORT_URL = `${API_BASE}/api/v1/library/bookmarks/export/`;

function CollectionRow({ collection, onRename, onDelete }) {
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(collection.name);
  if (editing) {
    return (
      <li>
        <form className="flex flex-wrap gap-2" onSubmit={(event) => { event.preventDefault(); onRename(collection, name.trim()); setEditing(false); }}>
          <input className="account-input flex-1 min-w-0" aria-label={`New name for ${collection.name}`} value={name} onChange={(e) => setName(e.target.value)} required maxLength={100} />
          <button type="submit" className="account-button account-primary">Save name</button>
          <button type="button" className="account-button" onClick={() => setEditing(false)}>Cancel</button>
        </form>
      </li>
    );
  }
  return (
    <li className="flex flex-wrap items-center justify-between gap-2">
      <span className="font-semibold min-w-0 break-words">{collection.name}</span>
      <span className="flex gap-2">
        <button type="button" className="account-button" aria-label={`Rename ${collection.name}`} onClick={() => setEditing(true)}>Rename</button>
        <button type="button" className="account-button" aria-label={`Delete ${collection.name}`} onClick={() => onDelete(collection)}>Delete</button>
      </span>
    </li>
  );
}

function BookmarkRow({ bookmark, collections, onChange, onDelete }) {
  const [editing, setEditing] = useState(false);
  const [note, setNote] = useState(bookmark.note || "");
  const label = bookmark.label || bookmark.target_key;
  const href = keyToHref(bookmark.target_key);
  return (
    <li className="border border-dune-300 bg-dune-50 p-4 space-y-2 min-w-0">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        {href ? <a href={href} className="font-bold text-islam-800 underline underline-offset-4">{label}</a> : <span className="font-bold">{label}</span>}
        <span className="text-xs text-dune-700">{BOOKMARK_KINDS[bookmark.kind] || bookmark.kind} · saved {new Date(bookmark.created_at).toLocaleDateString()}</span>
      </div>
      {editing ? (
        <form className="space-y-2" onSubmit={(event) => { event.preventDefault(); onChange(bookmark, { note }); setEditing(false); }}>
          <textarea className="account-input" rows={3} aria-label={`Note for ${label}`} value={note} onChange={(e) => setNote(e.target.value)} />
          <div className="flex gap-2">
            <button type="submit" className="account-button account-primary">Save note</button>
            <button type="button" className="account-button" onClick={() => { setNote(bookmark.note || ""); setEditing(false); }}>Cancel</button>
          </div>
        </form>
      ) : (
        <p dir="auto" className="text-sm whitespace-pre-line break-words">{bookmark.note || <span className="italic text-dune-700">No note</span>}</p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {!editing && <button type="button" className="account-button" aria-label={`Edit note for ${label}`} onClick={() => setEditing(true)}>Edit note</button>}
        <label className="text-sm flex items-center gap-2">Collection
          <select className="account-input mt-0 w-auto" aria-label={`Collection for ${label}`} value={bookmark.collection ?? ""} onChange={(e) => onChange(bookmark, { collection: e.target.value ? Number(e.target.value) : null })}>
            <option value="">{t("none", "None")}</option>
            {collections.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <button type="button" className="account-button" aria-label={`Delete bookmark ${label}`} onClick={() => onDelete(bookmark)}>Delete</button>
      </div>
    </li>
  );
}

function Manager() {
  const [revision, setRevision] = useState(0);
  const [newName, setNewName] = useState("");
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState({ q: "", kind: "", collection: "" });
  const [error, setError] = useState("");
  const collectionsResult = useApi("/library/collections/", revision);
  const collections = Array.isArray(collectionsResult.data) ? collectionsResult.data : collectionsResult.data?.results || [];
  const bookmarks = usePaged(withParams("/library/bookmarks/", filters), revision);

  async function run(action) {
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err.message);
    }
  }

  const createCollection = (event) => {
    event.preventDefault();
    run(async () => {
      await apiRequest("/library/collections/", { method: "POST", body: { name: newName.trim() } });
      setNewName("");
      setRevision((r) => r + 1);
    });
  };
  const renameCollection = (collection, name) => run(async () => {
    await apiRequest(`/library/collections/${collection.id}/`, { method: "PATCH", body: { name } });
    setRevision((r) => r + 1);
  });
  const deleteCollection = (collection) => {
    if (!window.confirm(`Delete the collection “${collection.name}”?`)) return;
    run(async () => {
      await apiRequest(`/library/collections/${collection.id}/`, { method: "DELETE" });
      if (filters.collection === String(collection.id)) setFilters({ ...filters, collection: "" });
      setRevision((r) => r + 1);
    });
  };
  const changeBookmark = (bookmark, change) => run(async () => {
    const updated = await apiRequest(`/library/bookmarks/${bookmark.id}/`, { method: "PATCH", body: change });
    bookmarks.update((items) => items.map((b) => b.id === bookmark.id ? updated : b));
  });
  const deleteBookmark = (bookmark) => {
    if (!window.confirm(`Delete the bookmark for ${bookmark.label || bookmark.target_key}?`)) return;
    run(async () => {
      await apiRequest(`/library/bookmarks/${bookmark.id}/`, { method: "DELETE" });
      bookmarks.update((items) => items.filter((b) => b.id !== bookmark.id));
    });
  };

  return (
    <div className="grid gap-6 md:grid-cols-[18rem_minmax(0,1fr)]">
      <section aria-labelledby="collections-heading" className="space-y-3 min-w-0">
        <h2 id="collections-heading" className="text-xl font-semibold text-islam-800">Collections</h2>
        <form className="flex flex-wrap items-end gap-2" onSubmit={createCollection}>
          <label className="account-label flex-1 min-w-0">New collection
            <input className="account-input" value={newName} onChange={(e) => setNewName(e.target.value)} required maxLength={100} />
          </label>
          <button type="submit" className="account-button account-primary">Create</button>
        </form>
        {collectionsResult.loading ? <Loading /> : collectionsResult.error ? <ErrorMessage error={collectionsResult.error}>Collections could not be loaded.</ErrorMessage>
          : !collections.length ? <p className="text-sm text-dune-700">No collections yet.</p>
          : <ul className="space-y-2">{collections.map((c) => <CollectionRow key={`${c.id}:${c.name}`} collection={c} onRename={renameCollection} onDelete={deleteCollection} />)}</ul>}
      </section>

      <section aria-labelledby="bookmarks-heading" className="space-y-3 min-w-0">
        <h2 id="bookmarks-heading" className="text-xl font-semibold text-islam-800">Saved items</h2>
        <div className="flex flex-wrap items-end gap-2">
          <form role="search" className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); setFilters({ ...filters, q: search.trim() }); }}>
            <label className="account-label">Search notes and labels
              <input className="account-input" type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
            </label>
            <button type="submit" className="account-button">{t("landingSearch", "Search")}</button>
          </form>
          <label className="account-label">Type
            <select className="account-input" value={filters.kind} onChange={(e) => setFilters({ ...filters, kind: e.target.value })}>
              <option value="">All types</option>
              {Object.entries(BOOKMARK_KINDS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label className="account-label">Collection
            <select className="account-input" value={filters.collection} onChange={(e) => setFilters({ ...filters, collection: e.target.value })}>
              <option value="">All collections</option>
              {collections.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </label>
        </div>
        <p className="text-sm flex flex-wrap gap-3">
          <span>Export all bookmarks:</span>
          <a href={`${EXPORT_URL}?format=json`} download className="underline">Export JSON</a>
          <a href={`${EXPORT_URL}?format=csv`} download className="underline">Export CSV</a>
        </p>
        {error && <p role="alert" className="account-error">{error}</p>}
        {bookmarks.loading ? <Loading>Loading bookmarks…</Loading>
          : bookmarks.error ? <ErrorMessage error={bookmarks.error}>Bookmarks could not be loaded.</ErrorMessage>
          : !bookmarks.items.length ? <Empty>{filters.q || filters.kind || filters.collection ? "No bookmarks match these filters." : "No bookmarks yet. Use Bookmark on a verse, hadith or tafsir entry to save it here."}</Empty>
          : (
            <>
              <ul className="space-y-3">{bookmarks.items.map((b) => <BookmarkRow key={b.id} bookmark={b} collections={collections} onChange={changeBookmark} onDelete={deleteBookmark} />)}</ul>
              {bookmarks.moreError && <ErrorMessage error={bookmarks.moreError}>More bookmarks could not be loaded.</ErrorMessage>}
              {bookmarks.hasNext && <button type="button" className="account-button w-full" disabled={bookmarks.loadingMore} onClick={bookmarks.loadMore}>{bookmarks.loadingMore ? "Loading…" : "Load more bookmarks"}</button>}
            </>
          )}
      </section>
    </div>
  );
}

export default function Bookmarks() {
  const { user, requireSignIn } = useLibrary();
  return (
    <div className="space-y-4">
      <Breadcrumbs items={[["Bookmarks"]]} />
      <h1 className="text-2xl font-bold text-islam-800">Bookmarks</h1>
      <p className="text-sm text-dune-700">Your bookmarks, notes and collections are private to your account.</p>
      {user ? <Manager /> : (
        <div className="border border-dune-300 bg-dune-50 p-4 space-y-3">
          <p>Sign in to see and manage your bookmarks.</p>
          <button type="button" className="account-button account-primary" onClick={requireSignIn}>{t("signIn", "Sign in")}</button>
        </div>
      )}
    </div>
  );
}
