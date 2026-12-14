import { useState } from "react";
import { t } from "../shared/i18n";
import { MAX_TRANSLATIONS } from "./hooks";
import { formatVerseCopy, verseDomId, verseShareUrl, webUrl } from "./format";
import { BookmarkButton, ErrorMessage } from "./ui";

const COLUMNS = { 2: "md:grid-cols-2", 3: "md:grid-cols-3" };

function VerseActions({ verse, onPlay, showDetailLink }) {
  const [status, setStatus] = useState("");
  const ref = `${verse.surah}:${verse.number}`;

  async function copyText(text, done) {
    try {
      await navigator.clipboard.writeText(text);
      setStatus(done);
    } catch {
      setStatus("Copy failed. Select the text to copy it manually.");
    }
  }

  async function share() {
    const url = verseShareUrl(verse.surah, verse.number);
    if (!navigator.share) return copyText(url, `Link to ${ref} copied.`);
    try {
      await navigator.share({ title: `Quran ${ref}`, url });
    } catch (error) {
      if (error?.name !== "AbortError") copyText(url, `Link to ${ref} copied.`);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button type="button" className="account-button" aria-label={`Copy verse ${ref}`} onClick={() => copyText(formatVerseCopy(verse), `Verse ${ref} copied.`)}>Copy</button>
      <button type="button" className="account-button" aria-label={`Share verse ${ref}`} onClick={share}>{t("shareLabel", "Share")}</button>
      {onPlay && <button type="button" className="account-button" aria-label={`Play verse ${ref}`} onClick={() => onPlay(verse.number)}>Play</button>}
      <BookmarkButton targetKey={verse.key} />
      {showDetailLink && <a href={`#/quran/${verse.surah}/${verse.number}`} className="text-sm underline underline-offset-4 text-islam-800">Tafsir &amp; references</a>}
      <span role="status" className="text-xs text-dune-700">{status}</span>
    </div>
  );
}

export function Verse({ verse, prefs, playing = false, onPlay, showDetailLink = true }) {
  const translations = verse.translations || [];
  return (
    <article
      id={verseDomId(verse.key)}
      data-key={verse.key}
      aria-label={`Verse ${verse.surah}:${verse.number}`}
      aria-current={playing ? "true" : undefined}
      className={`border p-4 min-w-0 ${playing ? "border-gold-500 bg-gold-50 ring-2 ring-gold-500" : "border-dune-300 bg-dune-50"}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-bold text-islam-800">{verse.surah}:{verse.number}</span>
        <VerseActions verse={verse} onPlay={onPlay} showDetailLink={showDetailLink} />
      </div>
      <p dir="rtl" lang="ar" className="quran-text text-dune-900 mt-3" style={{ fontSize: `${prefs.fontSize}px`, lineHeight: prefs.lineHeight }}>
        {verse.text_uthmani}
      </p>
      {translations.length > 0 && (
        <div className={`mt-3 grid gap-4 grid-cols-1 ${COLUMNS[translations.length] || ""}`}>
          {translations.map((t) => (
            <div key={t.identifier} className="min-w-0">
              <p dir="auto" lang={t.language} className="text-dune-900 leading-relaxed break-words">{t.text}</p>
              <p className="text-xs text-dune-700 mt-1">— {t.translator}</p>
            </div>
          ))}
        </div>
      )}
    </article>
  );
}

export function TranslationPicker({ choice }) {
  if (choice.error) return <ErrorMessage error={choice.error}>Translations could not be loaded.</ErrorMessage>;
  if (choice.loading) return null;
  if (!choice.available.length) return <p className="text-sm text-dune-700">No translations have been published yet.</p>;
  return (
    <fieldset className="min-w-0">
      <legend className="font-semibold text-islam-800">Translations (up to {MAX_TRANSLATIONS})</legend>
      <ul className="mt-2 space-y-2">
        {choice.available.map((t) => {
          const checked = choice.chosen.includes(t.identifier);
          const url = webUrl(t.source_url);
          return (
            <li key={t.identifier} className="text-sm">
              <label className="flex items-start gap-2">
                <input type="checkbox" className="mt-1" checked={checked} disabled={!checked && choice.chosen.length >= MAX_TRANSLATIONS} onChange={() => choice.toggle(t.identifier)} />
                <span>
                  <span className="font-semibold">{t.translator}</span> ({t.language})
                  <span className="block text-xs text-dune-700">
                    {[t.publisher, t.edition, t.publication_year].filter(Boolean).join(", ")}
                    {t.license && ` · License: ${t.license}`}
                    {url && <> · <a href={url} target="_blank" rel="noopener noreferrer" className="underline">Source</a></>}
                  </span>
                </span>
              </label>
            </li>
          );
        })}
      </ul>
    </fieldset>
  );
}

export function ReadingSettings({ prefs }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="account-label">Arabic text size ({prefs.fontSize}px)
        <input type="range" className="block w-full mt-1" min={20} max={60} step={2} value={prefs.fontSize} onChange={(e) => prefs.setFontSize(Number(e.target.value))} />
      </label>
      <label className="account-label">Line spacing ({prefs.lineHeight})
        <input type="range" className="block w-full mt-1" min={1.6} max={3.2} step={0.2} value={prefs.lineHeight} onChange={(e) => prefs.setLineHeight(Number(e.target.value))} />
      </label>
    </div>
  );
}
