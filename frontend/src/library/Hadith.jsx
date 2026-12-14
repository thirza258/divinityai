import { useState } from "react";
import { t } from "../shared/i18n";
import { hashWith, keyToHref } from "./routes";
import { useApi, usePaged, withParams } from "./hooks";
import { formatAlternateNumbers } from "./format";
import CrossReferences from "./CrossReferences";
import { Attribution, BookmarkButton, Breadcrumbs, Empty, ErrorMessage, Loading, RequestState } from "./ui";

const FILTERS = ["collection", "book", "chapter", "number", "q", "narrator", "grade", "topic"];
const enc = encodeURIComponent;

// An empty list is stated plainly: absence of a grading says nothing about authenticity.
function Gradings({ gradings, detailed = false }) {
  if (!gradings?.length) return <p className="text-sm italic text-dune-700">No grading recorded in this dataset</p>;
  return (
    <ul className="text-sm space-y-1">
      {gradings.map((g, i) => (
        <li key={i}>
          <span className="font-semibold">{g.grade}</span>
          {" — graded by "}{g.grading_authority || "an authority not named in this dataset"}
          {detailed && g.source && <span className="text-dune-700"> ({g.source})</span>}
        </li>
      ))}
    </ul>
  );
}

function Filters({ filters, collections, books, chapters }) {
  const [form, setForm] = useState(filters);
  const set = (name) => (event) => setForm({ ...form, [name]: event.target.value });
  const sameCollection = form.collection === filters.collection;
  const input = (name, label, props = {}) => (
    <label className="account-label">{label}<input className="account-input" value={form[name]} onChange={set(name)} {...props} /></label>
  );
  return (
    <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 border border-dune-300 bg-dune-50 p-4" onSubmit={(event) => { event.preventDefault(); window.location.hash = hashWith("/hadith", form); }}>
      <label className="account-label">Collection
        <select className="account-input" value={form.collection} onChange={(event) => setForm({ ...form, collection: event.target.value, book: "", chapter: "" })}>
          <option value="">All collections</option>
          {collections.map((c) => <option key={c.slug} value={c.slug}>{c.name_en}</option>)}
        </select>
      </label>
      <label className="account-label">Book
        <select className="account-input" value={form.book} disabled={!sameCollection || !books.length} onChange={(event) => setForm({ ...form, book: event.target.value, chapter: "" })}>
          <option value="">All books</option>
          {sameCollection && books.map((b) => <option key={b.number} value={b.number}>{b.number}. {b.name_en}</option>)}
        </select>
      </label>
      <label className="account-label">Chapter
        <select className="account-input" value={form.chapter} disabled={!sameCollection || form.book !== filters.book || !chapters.length} onChange={set("chapter")}>
          <option value="">All chapters</option>
          {sameCollection && form.book === filters.book && chapters.map((c) => <option key={c.number} value={c.number}>{c.number}. {c.title_en}</option>)}
        </select>
      </label>
      {input("number", "Hadith number")}
      {input("q", "Text search", { type: "search", dir: "auto" })}
      {input("narrator", "Narrator", { dir: "auto" })}
      {input("grade", "Grade")}
      {input("topic", "Topic (slug)")}
      <div className="flex items-end gap-2 sm:col-span-2 lg:col-span-4">
        <button type="submit" className="account-button account-primary">Apply filters</button>
        <a href="#/hadith" className="account-button no-underline">Clear filters</a>
      </div>
    </form>
  );
}

function Summary({ item, collectionName }) {
  return (
    <li className="border border-dune-300 bg-dune-50 p-4 space-y-2 min-w-0">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <a href={keyToHref(item.key)} className="font-bold text-islam-800 underline underline-offset-4">{collectionName || item.collection} {item.hadith_number}</a>
        <span className="text-xs text-dune-700">{[item.book && `Book ${item.book}`, item.chapter && `Chapter ${item.chapter}`].filter(Boolean).join(" · ")}</span>
      </div>
      {item.narrator && <p className="text-sm text-dune-700">Narrator: <span dir="auto">{item.narrator}</span></p>}
      {item.text_ar && <p dir="rtl" lang="ar" className="arabic line-clamp-3">{item.text_ar}</p>}
      {item.translation && <p dir="auto" lang={item.translation.language} className="line-clamp-3 break-words">{item.translation.text} <span className="text-xs text-dune-700">— {item.translation.translator}</span></p>}
      <Gradings gradings={item.gradings} />
    </li>
  );
}

function Browse({ title, items, render }) {
  if (!items.length) return null;
  return (
    <nav aria-label={title}>
      <h2 className="font-semibold text-islam-800 mb-2">{title}</h2>
      <ul className="space-y-1 text-sm max-h-80 overflow-y-auto">{items.map(render)}</ul>
    </nav>
  );
}

export function HadithExplorer({ query }) {
  const filters = Object.fromEntries(FILTERS.map((name) => [name, query[name] || ""]));
  const { collection, book } = filters;
  const collections = useApi("/hadith/collections/");
  const books = useApi(collection ? `/hadith/collections/${enc(collection)}/books/` : null);
  const chapters = useApi(collection && book ? `/hadith/collections/${enc(collection)}/books/${enc(book)}/chapters/` : null);
  const list = collections.data?.results || [];
  const bookList = books.data?.results || [];
  const chapterList = chapters.data?.results || [];
  const results = usePaged(list.length ? withParams("/hadith/", filters) : null);
  const current = list.find((c) => c.slug === collection);
  const names = Object.fromEntries(list.map((c) => [c.slug, c.name_en]));
  const link = (params, label, active) => <a href={hashWith("/hadith", params)} aria-current={active ? "page" : undefined} className={`underline-offset-4 hover:underline ${active ? "font-semibold text-islam-800" : ""}`}>{label}</a>;

  const crumbs = [["Hadith", "#/hadith"]];
  if (collection) crumbs.push([current?.name_en || collection, hashWith("/hadith", { collection })]);
  if (book) crumbs.push([`Book ${book}`, hashWith("/hadith", { collection, book })]);
  if (filters.chapter) crumbs.push([`Chapter ${filters.chapter}`]);

  let body;
  if (collections.loading) body = <Loading>Loading collections…</Loading>;
  else if (collections.error) body = <ErrorMessage error={collections.error}>Hadith collections could not be loaded.</ErrorMessage>;
  else if (!list.length) body = <Empty>No hadith collections have been published yet.</Empty>;
  else body = (
    <div className="grid gap-6 md:grid-cols-[16rem_minmax(0,1fr)]">
      <aside className="space-y-4 min-w-0">
        <Browse title="Collections" items={list} render={(c) => <li key={c.slug}>{link({ collection: c.slug }, `${c.name_en} (${c.hadith_count})`, c.slug === collection)}</li>} />
        {books.error && <ErrorMessage error={books.error}>Books could not be loaded.</ErrorMessage>}
        <Browse title="Books" items={bookList} render={(b) => <li key={b.number}>{link({ collection, book: b.number }, `${b.number}. ${b.name_en}`, String(b.number) === book)}</li>} />
        {chapters.error && <ErrorMessage error={chapters.error}>Chapters could not be loaded.</ErrorMessage>}
        <Browse title="Chapters" items={chapterList} render={(c) => <li key={c.number}>{link({ collection, book, chapter: c.number }, `${c.number}. ${c.title_en}`, String(c.number) === filters.chapter)}</li>} />
      </aside>
      <div className="space-y-4 min-w-0">
        <Filters key={JSON.stringify(filters)} filters={filters} collections={list} books={bookList} chapters={chapterList} />
        {results.loading ? <Loading>Loading hadith…</Loading>
          : results.error ? <ErrorMessage error={results.error}>Hadith could not be loaded.</ErrorMessage>
          : !results.items.length ? <Empty>No hadith match these filters.</Empty>
          : (
            <>
              <p className="text-sm text-dune-700" aria-live="polite">{results.count} hadith found</p>
              <ul className="space-y-3">{results.items.map((item) => <Summary key={item.key} item={item} collectionName={names[item.collection]} />)}</ul>
              {results.moreError && <ErrorMessage error={results.moreError}>More hadith could not be loaded.</ErrorMessage>}
              {results.hasNext && <button type="button" className="account-button w-full" disabled={results.loadingMore} onClick={results.loadMore}>{results.loadingMore ? "Loading…" : "Load more hadith"}</button>}
            </>
          )}
      </div>
    </div>
  );

  return (
    <div className="space-y-4">
      <Breadcrumbs items={crumbs} />
      <h1 className="text-2xl font-bold text-islam-800">{t("navHadith", "Hadith")}</h1>
      {body}
    </div>
  );
}

export function HadithDetail({ collection, number }) {
  const result = useApi(`/hadith/${enc(collection)}/${enc(number)}/`);
  const h = result.data;
  const crumbs = [["Hadith", "#/hadith"], [h?.collection?.name_en || collection, hashWith("/hadith", { collection })]];
  if (h?.book) crumbs.push([`Book ${h.book.number}`, hashWith("/hadith", { collection, book: h.book.number })]);
  if (h?.chapter) crumbs.push([`Chapter ${h.chapter.number}`, hashWith("/hadith", { collection, book: h.book?.number, chapter: h.chapter.number })]);
  crumbs.push([`Hadith ${number}`]);
  const alternate = formatAlternateNumbers(h?.alternate_numbers);
  const row = (label, value) => value ? <div className="min-w-0"><dt className="text-xs font-semibold uppercase tracking-wide text-dune-700">{label}</dt><dd dir="auto" className="break-words">{value}</dd></div> : null;

  return (
    <div className="space-y-6">
      <Breadcrumbs items={crumbs} />
      <h1 className="text-2xl font-bold text-islam-800">{h?.collection?.name_en || collection} {h?.hadith_number || number}</h1>
      <RequestState result={result} notFound="This hadith is not available in the published data." />
      {h && (
        <>
          <dl className="grid gap-3 sm:grid-cols-2 border border-dune-300 bg-dune-50 p-4">
            {row("Collection", [h.collection?.name_en, h.collection?.name_ar].filter(Boolean).join(" · "))}
            {row("Book", h.book && `${h.book.number}. ${[h.book.name_en, h.book.name_ar].filter(Boolean).join(" · ")}`)}
            {row("Chapter", h.chapter && `${h.chapter.number}. ${[h.chapter.title_en, h.chapter.title_ar].filter(Boolean).join(" · ")}`)}
            {row("Hadith number", h.hadith_number)}
            {row("Other numbering", alternate)}
            {row("Narrator", h.narrator)}
            {row("Source edition", h.source_edition)}
          </dl>
          <div className="flex flex-wrap gap-2"><BookmarkButton targetKey={h.key} /></div>
          {h.isnad && (
            <section aria-labelledby="isnad-heading">
              <h2 id="isnad-heading" className="font-semibold text-islam-800">Chain of narration (isnad)</h2>
              <p dir="auto" className="arabic">{h.isnad}</p>
            </section>
          )}
          <section aria-labelledby="text-heading" className="space-y-3">
            <h2 id="text-heading" className="font-semibold text-islam-800">Text</h2>
            {h.text_ar && <p dir="rtl" lang="ar" className="arabic text-2xl leading-loose">{h.text_ar}</p>}
            {(h.translations || []).map((t, i) => (
              <div key={i} className="border-l-4 border-gold-500 pl-3">
                <p dir="auto" lang={t.language} className="break-words">{t.text}</p>
                <p className="text-xs text-dune-700 mt-1">— {t.translator} ({t.language})</p>
              </div>
            ))}
          </section>
          <section aria-labelledby="grading-heading">
            <h2 id="grading-heading" className="font-semibold text-islam-800 mb-2">Grading</h2>
            <Gradings gradings={h.gradings} detailed />
          </section>
          <Attribution dataset={h.dataset} label="Hadith dataset" />
          <CrossReferences targetKey={h.key} />
        </>
      )}
    </div>
  );
}
