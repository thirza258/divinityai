import { useApi, useLibrary } from "./hooks";
import { SearchForm } from "./Search";
import { Attribution, Breadcrumbs, Empty, ErrorMessage, Loading } from "./ui";

function Resume({ surahs }) {
  const progress = useApi("/library/progress/");
  const entry = progress.data?.results?.find((p) => p.kind === "quran");
  if (!entry?.position_key) return null;
  const [, surah, verse] = entry.position_key.split(":");
  const name = surahs.find((s) => String(s.number) === surah)?.transliteration;
  return (
    <p className="border border-gold-500 bg-gold-50 p-3 flex flex-wrap items-center gap-x-3 gap-y-1">
      <a href={`#/quran/${surah}?verse=${verse}`} className="font-semibold text-islam-800 underline underline-offset-4">Resume at {surah}:{verse}</a>
      {name && <span className="text-dune-700">{name}</span>}
      {typeof entry.percent === "number" && <span className="text-dune-700">{entry.percent.toFixed(1)}% of the Quran read</span>}
    </p>
  );
}

export default function QuranIndex() {
  const { user } = useLibrary();
  const surahs = useApi("/quran/surahs/");
  const juz = useApi("/quran/juz/");
  const list = surahs.data?.results || [];

  let body;
  if (surahs.loading) body = <Loading>Loading surahs…</Loading>;
  else if (surahs.error) body = <ErrorMessage error={surahs.error}>The surah list could not be loaded.</ErrorMessage>;
  else if (!list.length) body = <Empty>No Quran text has been published yet.</Empty>;
  else body = (
    <>
      {user && <Resume surahs={list} />}
      <SearchForm />
      <section aria-labelledby="surahs-heading">
        <h2 id="surahs-heading" className="text-xl font-semibold text-islam-800 mb-3">Surahs</h2>
        <ol className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {list.map((s) => (
            <li key={s.number}>
              <a href={`#/quran/${s.number}`} className="flex items-center justify-between gap-3 border border-dune-300 bg-dune-50 p-3 hover:border-gold-500 min-w-0">
                <span className="min-w-0">
                  <span className="font-semibold text-islam-800">{s.number}. {s.transliteration}</span>
                  <span className="block text-xs text-dune-700">{s.translation} · {s.verse_count} verses · {s.revelation_type}</span>
                </span>
                <span dir="rtl" lang="ar" className="arabic text-xl">{s.name_ar}</span>
              </a>
            </li>
          ))}
        </ol>
      </section>
      <section aria-labelledby="juz-heading">
        <h2 id="juz-heading" className="text-xl font-semibold text-islam-800 mb-3">Juz</h2>
        {juz.loading ? <Loading /> : juz.error ? <ErrorMessage error={juz.error}>The juz list could not be loaded.</ErrorMessage> : (
          <ol className="grid gap-2 grid-cols-2 sm:grid-cols-3 lg:grid-cols-5">
            {(juz.data?.results || []).map((j) => (
              <li key={j.juz}>
                <a href={`#/quran/juz/${j.juz}`} className="block border border-dune-300 bg-dune-50 p-3 hover:border-gold-500">
                  <span className="font-semibold text-islam-800">Juz {j.juz}</span>
                  <span className="block text-xs text-dune-700">{j.start_key?.replace("quran:", "")} – {j.end_key?.replace("quran:", "")}</span>
                </a>
              </li>
            ))}
          </ol>
        )}
      </section>
      <Attribution dataset={surahs.data?.dataset} label="Quran text" />
    </>
  );

  return (
    <div className="space-y-6">
      <Breadcrumbs items={[["Quran"]]} />
      <h1 className="text-2xl font-bold text-islam-800">The Quran</h1>
      {body}
    </div>
  );
}
