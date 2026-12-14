import { useState } from "react";
import { t } from "../shared/i18n";
import { hashWith, keyToHref } from "./routes";
import { useApi, usePaged, withParams } from "./hooks";
import { Breadcrumbs, Empty, ErrorMessage, Loading } from "./ui";

// Submitting navigates to #/search?..., so results are shareable and Back works.
export function SearchForm({ initial = {}, translations = null }) {
  const [form, setForm] = useState({ q: initial.q || "", translation: initial.translation || "", surah: initial.surah || "" });
  const set = (name) => (event) => setForm({ ...form, [name]: event.target.value });
  return (
    <form role="search" className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); window.location.hash = hashWith("/search", { ...form, q: form.q.trim() }); }}>
      <label className="account-label flex-1 min-w-48">Search the Quran
        <input className="account-input" type="search" dir="auto" value={form.q} onChange={set("q")} placeholder="Arabic or translation text" required minLength={2} />
      </label>
      {translations && <>
        <label className="account-label">In translation
          <select className="account-input" value={form.translation} onChange={set("translation")}>
            <option value="">Arabic text only</option>
            {translations.map((t) => <option key={t.identifier} value={t.identifier}>{t.translator} ({t.language})</option>)}
          </select>
        </label>
        <label className="account-label">Surah
          <input className="account-input w-24" type="number" min={1} max={114} value={form.surah} onChange={set("surah")} />
        </label>
      </>}
      <button type="submit" className="account-button account-primary">{t("landingSearch", "Search")}</button>
    </form>
  );
}

const MATCH = { arabic: "Matched the Arabic text", translation: "Matched the translation" };

export default function Search({ query }) {
  const q = (query.q || "").trim();
  const translations = useApi("/quran/translations/");
  const results = usePaged(q.length >= 2 ? withParams("/quran/search/", { q, translation: query.translation, surah: query.surah }) : null);

  let body = null;
  if (q && q.length < 2) body = <Empty>Enter at least 2 characters to search.</Empty>;
  else if (results.loading) body = <Loading>Searching…</Loading>;
  else if (results.error) body = <ErrorMessage error={results.error}>The search could not be completed.</ErrorMessage>;
  else if (q && !results.items.length) body = <Empty>No verses matched “{q}”.</Empty>;
  else if (q) body = (
    <>
      <p className="text-sm text-dune-700" aria-live="polite">{results.count} {results.count === 1 ? "verse" : "verses"} found</p>
      <ul className="space-y-3">
        {results.items.map((item) => (
          <li key={item.key} className="border border-dune-300 bg-dune-50 p-4 min-w-0">
            <div className="flex flex-wrap justify-between gap-2 text-sm">
              <a href={keyToHref(item.key)} className="font-bold text-islam-800 underline underline-offset-4">{item.surah}:{item.number}</a>
              <span className="text-dune-700">{MATCH[item.match] || ""}</span>
            </div>
            <p dir="rtl" lang="ar" className="quran-text text-2xl leading-loose mt-2">{item.text_uthmani}</p>
            {item.translation && <p dir="auto" className="mt-2 break-words">{item.translation.text} <span className="text-xs text-dune-700">({item.translation.identifier})</span></p>}
          </li>
        ))}
      </ul>
      {results.moreError && <ErrorMessage error={results.moreError}>More results could not be loaded.</ErrorMessage>}
      {results.hasNext && <button type="button" className="account-button w-full" disabled={results.loadingMore} onClick={results.loadMore}>{results.loadingMore ? "Loading…" : "Load more results"}</button>}
    </>
  );

  return (
    <div className="space-y-4">
      <Breadcrumbs items={[["Quran", "#/quran"], ["Search"]]} />
      <h1 className="text-2xl font-bold text-islam-800">Search the Quran</h1>
      <SearchForm initial={query} translations={translations.data?.results || []} />
      {body}
    </div>
  );
}
