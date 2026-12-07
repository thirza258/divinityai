import { useEffect, useRef, useState } from "react";
import { apiRequest } from "../api";
import { useApi, useLibrary, usePaged, useReadingPrefs, useTranslationChoice, withParams } from "./hooks";
import { useRecitation } from "./useRecitation";
import { verseDomId } from "./format";
import { verseOf } from "./audio";
import RecitationControls from "./Recitation";
import { ReadingSettings, TranslationPicker, Verse } from "./Verse";
import { Attribution, Breadcrumbs, Empty, ErrorMessage, Loading } from "./ui";

const PAGE_SIZE = 50;
const PROGRESS_SAVE_DELAY_MS = 2000;

// Reads a surah (`surah`) or a juz (`juz`). `startVerse` (from #/quran/<s>?verse=<v>)
// loads pages until that verse is present, then scrolls to it.
export default function QuranReader({ surah = null, juz = null, startVerse = null }) {
  const { user, focus, setFocus } = useLibrary();
  const surahs = useApi("/quran/surahs/");
  const choice = useTranslationChoice();
  const prefs = useReadingPrefs();
  const player = useRecitation(surah);
  const base = surah ? `/quran/surahs/${surah}/verses/` : `/quran/juz/${juz}/verses/`;
  const verses = usePaged(choice.ids === null ? null : withParams(base, { translations: choice.ids, page_size: PAGE_SIZE }));
  const [readKey, setReadKey] = useState(null);
  const [progressFailed, setProgressFailed] = useState(false);
  const scrolled = useRef(null);

  const info = surah ? surahs.data?.results?.find((s) => s.number === surah) : null;
  const names = Object.fromEntries((surahs.data?.results || []).map((s) => [s.number, s.transliteration]));
  const title = surah ? (info ? `${info.transliteration} (${surah})` : `Surah ${surah}`) : `Juz ${juz}`;
  const playingKey = player.current?.key || null;
  const wantedVerse = playingKey ? verseOf(playingKey) : startVerse;
  const scrollKey = playingKey || (surah && startVerse ? `quran:${surah}:${startVerse}` : null);
  const lastLoaded = verses.items.at(-1)?.number ?? 0;
  const { hasNext, loading, loadingMore, loadMore } = verses;

  // Keep loading until the resumed or playing verse is on the page.
  useEffect(() => {
    if (surah && wantedVerse && wantedVerse > lastLoaded && hasNext && !loading && !loadingMore) loadMore();
  }, [surah, wantedVerse, lastLoaded, hasNext, loading, loadingMore, loadMore]);

  useEffect(() => {
    if (!scrollKey || scrolled.current === scrollKey) return;
    const element = document.getElementById(verseDomId(scrollKey));
    if (!element) return;
    scrolled.current = scrollKey;
    element.scrollIntoView({ block: "center" });
  }, [scrollKey, verses.items.length]);

  // The first verse in the top part of the viewport is the reading position.
  useEffect(() => {
    if (!user || typeof IntersectionObserver === "undefined") return undefined;
    const observer = new IntersectionObserver((entries) => {
      const visible = entries.find((entry) => entry.isIntersecting);
      if (visible) setReadKey(visible.target.dataset.key);
    }, { rootMargin: "0px 0px -60% 0px" });
    document.querySelectorAll("article[data-key]").forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, [user, verses.items.length]);

  // Debounced: only the position held for PROGRESS_SAVE_DELAY_MS is saved.
  useEffect(() => {
    if (!user || !readKey) return undefined;
    const timer = setTimeout(() => {
      apiRequest("/library/progress/quran/", { method: "PUT", body: { position_key: readKey } })
        .then(() => setProgressFailed(false), () => setProgressFailed(true));
    }, PROGRESS_SAVE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [user, readKey]);

  return (
    <div className="space-y-4">
      {!focus && <Breadcrumbs items={[["Quran", "#/quran"], [title]]} />}
      <header className="flex flex-wrap items-baseline justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold text-islam-800">{title}</h1>
          {info && <p className="text-dune-700"><span dir="rtl" lang="ar" className="arabic">{info.name_ar}</span> · {info.translation} · {info.verse_count} verses · {info.revelation_type}</p>}
        </div>
        {!focus && <button type="button" className="account-button" onClick={() => setFocus(true)}>Focus mode</button>}
      </header>

      {!focus && (
        <div className="grid gap-4 lg:grid-cols-2">
          <section aria-label="Reading settings" className="border border-dune-300 bg-dune-50 p-4 space-y-4 min-w-0">
            <TranslationPicker choice={choice} />
            <ReadingSettings prefs={prefs} />
          </section>
          {info && <RecitationControls key={info.verse_count} player={player} verseCount={info.verse_count} />}
        </div>
      )}
      {focus && player.current && <p role="status" className="text-sm text-dune-700">Playing {player.current.key.replace("quran:", "")}</p>}
      {progressFailed && <p className="text-xs text-dune-700">Your reading position could not be saved.</p>}

      {verses.loading || choice.ids === null ? <Loading>Loading verses…</Loading>
        : verses.error ? <ErrorMessage error={verses.error}>Verses could not be loaded.</ErrorMessage>
        : !verses.items.length ? <Empty>No verses have been published for this {surah ? "surah" : "juz"} yet.</Empty>
        : (
          <div className="space-y-3">
            {verses.items.map((verse, i) => (
              <div key={verse.key} className="space-y-3">
                {juz && verse.surah !== verses.items[i - 1]?.surah && <h2 className="text-lg font-semibold text-islam-800 pt-2">{names[verse.surah] || "Surah"} ({verse.surah})</h2>}
                <Verse verse={verse} prefs={prefs} playing={verse.key === playingKey} onPlay={surah && player.reciter ? player.playVerse : undefined} />
              </div>
            ))}
            {verses.moreError && <ErrorMessage error={verses.moreError}>More verses could not be loaded.</ErrorMessage>}
            {verses.hasNext && <button type="button" className="account-button w-full" disabled={verses.loadingMore} onClick={verses.loadMore}>{verses.loadingMore ? "Loading…" : "Load more verses"}</button>}
          </div>
        )}

      {!focus && (
        <nav aria-label="Surah navigation" className="flex justify-between gap-2 text-sm">
          {surah > 1 ? <a className="underline" href={`#/quran/${surah - 1}`}>Previous surah</a> : juz > 1 ? <a className="underline" href={`#/quran/juz/${juz - 1}`}>Previous juz</a> : <span />}
          {surah && surah < 114 ? <a className="underline" href={`#/quran/${surah + 1}`}>Next surah</a> : juz && juz < 30 ? <a className="underline" href={`#/quran/juz/${juz + 1}`}>Next juz</a> : <span />}
        </nav>
      )}
      <Attribution dataset={surahs.data?.dataset} label="Quran text" />
    </div>
  );
}
