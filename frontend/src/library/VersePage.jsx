import { useState } from "react";
import { useApi, useReadingPrefs, useTranslationChoice, withParams } from "./hooks";
import CrossReferences from "./CrossReferences";
import { TranslationPicker, Verse } from "./Verse";
import { Attribution, BookmarkButton, Breadcrumbs, Empty, ErrorMessage, Loading, RequestState } from "./ui";

function TafsirEntry({ entry, work }) {
  const start = entry.verse_start;
  const end = entry.verse_end;
  return (
    <article aria-label={`${entry.work.title} on ${entry.surah}:${start}`} className="border border-dune-300 bg-dune-50 p-4 space-y-3 min-w-0">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="font-semibold text-islam-800">{entry.work.title}</h3>
          <p className="text-sm text-dune-700">
            {[entry.work.author && `By ${entry.work.author}`, entry.work.edition && `Edition: ${entry.work.edition}`, entry.volume != null && entry.volume !== "" && `Volume ${entry.volume}`, entry.page != null && entry.page !== "" && `Page ${entry.page}`].filter(Boolean).join(" · ")}
          </p>
          <p className="text-sm">
            Covers <a className="underline" href={`#/quran/${entry.surah}/${start}`}>{entry.surah}:{start}</a>
            {end !== start && <>–<a className="underline" href={`#/quran/${entry.surah}/${end}`}>{entry.surah}:{end}</a></>}
          </p>
        </div>
        <BookmarkButton targetKey={entry.key} label="Bookmark tafsir" />
      </header>
      <div>
        <h4 className="text-xs font-semibold uppercase tracking-wide text-dune-700">Original text</h4>
        <p dir="auto" className="arabic whitespace-pre-line">{entry.text_original}</p>
      </div>
      {entry.text_translation && (
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-dune-700">Translation</h4>
          <p dir="auto" className="whitespace-pre-line break-words">{entry.text_translation}</p>
        </div>
      )}
      {work && <Attribution dataset={work.dataset} label={`Tafsir source${work.license ? ` (license: ${work.license})` : ""}`} />}
      {work?.attribution && <p className="text-xs text-dune-700">{work.attribution}</p>}
    </article>
  );
}

function Tafsir({ surah, verse, slugs }) {
  const works = useApi(slugs.length ? "/tafsir/works/" : null);
  const [chosen, setChosen] = useState(slugs.slice(0, 1));
  const entries = useApi(chosen.length ? withParams("/tafsir/entries/", { verse: `${surah}:${verse}`, works: chosen.join(",") }) : null);
  const bySlug = Object.fromEntries((works.data?.results || []).map((w) => [w.slug, w]));

  let body;
  if (!slugs.length) body = <Empty>No tafsir has been published for this verse yet.</Empty>;
  else body = (
    <>
      <fieldset>
        <legend className="text-sm font-semibold text-dune-800">Show tafsir works</legend>
        <div className="flex flex-wrap gap-x-4 gap-y-2 mt-2">
          {slugs.map((slug) => (
            <label key={slug} className="text-sm flex items-center gap-2">
              <input type="checkbox" checked={chosen.includes(slug)} onChange={() => setChosen(chosen.includes(slug) ? chosen.filter((s) => s !== slug) : [...chosen, slug])} />
              {bySlug[slug] ? `${bySlug[slug].title}${bySlug[slug].author ? ` — ${bySlug[slug].author}` : ""}` : slug}
            </label>
          ))}
        </div>
      </fieldset>
      {!chosen.length ? <p className="text-sm text-dune-700">Choose a tafsir work to read.</p>
        : entries.loading ? <Loading />
        : entries.error ? <ErrorMessage error={entries.error}>Tafsir could not be loaded.</ErrorMessage>
        : !entries.data?.results?.length ? <Empty>No tafsir entry covers this verse in the chosen works.</Empty>
        : entries.data.results.map((entry) => <TafsirEntry key={entry.key} entry={entry} work={bySlug[entry.work.slug]} />)}
    </>
  );

  return (
    <section aria-labelledby="tafsir-heading" className="space-y-3">
      <h2 id="tafsir-heading" className="text-xl font-semibold text-islam-800">Tafsir</h2>
      <p className="text-xs text-dune-700">Tafsir is shown exactly as published in the credited editions. Nothing here is generated.</p>
      {body}
    </section>
  );
}

export default function VersePage({ surah, verse }) {
  const choice = useTranslationChoice();
  const prefs = useReadingPrefs();
  const result = useApi(choice.ids === null ? null : withParams(`/quran/verses/${surah}/${verse}/`, { translations: choice.ids }));
  const data = result.data;
  const name = data?.surah_info?.transliteration || `Surah ${surah}`;

  return (
    <div className="space-y-6">
      <Breadcrumbs items={[["Quran", "#/quran"], [`${name} (${surah})`, `#/quran/${surah}`], [`${surah}:${verse}`]]} />
      <h1 className="text-2xl font-bold text-islam-800">{name} {surah}:{verse}</h1>
      {choice.ids === null ? <Loading /> : <RequestState result={result} notFound="This verse is not available in the published data." />}
      {data && (
        <>
          <Verse verse={data} prefs={prefs} showDetailLink={false} />
          <nav aria-label="Verse navigation" className="flex flex-wrap justify-between gap-2 text-sm">
            {verse > 1 ? <a className="underline" href={`#/quran/${surah}/${verse - 1}`}>Previous verse</a> : <span />}
            <a className="underline" href={`#/quran/${surah}?verse=${verse}`}>Read in context</a>
            <a className="underline" href={`#/quran/${surah}/${verse + 1}`}>Next verse</a>
          </nav>
          <details className="border border-dune-300 bg-dune-50 p-3">
            <summary className="cursor-pointer text-sm font-semibold">Choose translations</summary>
            <div className="mt-3"><TranslationPicker choice={choice} /></div>
          </details>
          <Attribution dataset={data.dataset} label="Quran text" />
          <Tafsir surah={surah} verse={verse} slugs={data.tafsir_works || []} />
          <CrossReferences targetKey={data.key} />
        </>
      )}
      {result.error?.status === 404 && <p className="text-sm"><a className="underline" href={`#/quran/${surah}`}>Back to the surah</a></p>}
    </div>
  );
}
