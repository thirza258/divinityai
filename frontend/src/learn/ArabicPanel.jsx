import { useEffect, useState } from "react";
import { apiRequest } from "../api";
import { withQuery } from "../shared/useSession";
import { confidencePercent, verseHref } from "./logic";

function Box({ title, children, actions }) {
  return (
    <section className="border border-dune-200 bg-white p-4 space-y-3 min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">{title}</h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

function DictionaryEntry({ entry }) {
  return (
    <li className="border border-dune-200 p-3 text-sm space-y-1">
      <p className="font-semibold" dir="rtl">{entry.word}</p>
      {entry.root && <p><strong>Root:</strong> <span dir="rtl">{entry.root}</span></p>}
      {entry.lemma && <p><strong>Lemma:</strong> <span dir="rtl">{entry.lemma}</span></p>}
      {entry.part_of_speech && <p><strong>Part of speech:</strong> {entry.part_of_speech}</p>}
      {entry.definitions?.length > 0 && (
        <ul className="list-disc pl-5">
          {entry.definitions.map((definition, index) => <li key={index}>{definition}</li>)}
        </ul>
      )}
      {entry.attribution && <p className="text-xs text-dune-500">{entry.attribution}</p>}
      {entry.dataset && <p className="text-xs text-dune-500">Dataset: {entry.dataset}</p>}
    </li>
  );
}

export default function ArabicPanel({ onError }) {
  const [word, setWord] = useState("");
  const [analysis, setAnalysis] = useState(null);
  const [rootQuery, setRootQuery] = useState("");
  const [rootData, setRootData] = useState(null);
  const [roots, setRoots] = useState([]);
  const [wordQuery, setWordQuery] = useState("");
  const [wordOccurrences, setWordOccurrences] = useState(null);
  const [busy, setBusy] = useState("");

  useEffect(() => {
    apiRequest("/learning/arabic/roots")
      .then((data) => setRoots(data.roots || []))
      .catch(() => {});
  }, []);

  async function analyze(event) {
    event.preventDefault();
    setBusy("analyze");
    try {
      const data = await apiRequest(withQuery("/learning/arabic/analyze", { word }));
      setAnalysis(data);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy("");
    }
  }

  async function exploreRoot(value, event) {
    event?.preventDefault();
    const root = (value ?? rootQuery).trim();
    if (!root) return;
    setRootQuery(root);
    setBusy("root");
    try {
      const data = await apiRequest(withQuery("/learning/arabic/roots", { root }));
      setRootData(data);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy("");
    }
  }

  async function searchWord(event) {
    event.preventDefault();
    setBusy("word");
    try {
      const data = await apiRequest(withQuery("/learning/arabic/word", { word: wordQuery }));
      setWordOccurrences(data);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="space-y-4">
      <Box title="Analyze an Arabic word">
        <form onSubmit={analyze} className="flex flex-wrap gap-2">
          <input
            required value={word} onChange={(event) => setWord(event.target.value)}
            placeholder="e.g. يكتب or كتاب" dir="auto"
            className="flex-1 min-w-[220px] border border-dune-300 bg-white px-3 py-2 arabic text-xl"
          />
          <button type="submit" className="account-button account-primary" disabled={busy === "analyze"}>
            {busy === "analyze" ? "Analyzing…" : "Analyze"}
          </button>
        </form>
        <p className="text-xs text-dune-600">
          Computational affix and root analysis. Multiple analyses are shown instead of a single judgement.
        </p>

        {analysis && (
          <div className="space-y-3">
            <div className="border border-dune-200 p-3">
              <p className="arabic text-3xl text-right" dir="rtl">{analysis.word}</p>
              <p className="text-xs text-dune-600">Normalized for search: {analysis.normalized || "—"}</p>
              {analysis.part_of_speech_hints?.length > 0 && (
                <ul className="list-disc pl-5 text-sm mt-2">
                  {analysis.part_of_speech_hints.map((hint) => <li key={hint}>{hint}</li>)}
                </ul>
              )}
            </div>

            {analysis.candidates?.length > 0 ? (
              <div>
                <h3 className="font-semibold text-sm">Candidate analyses</h3>
                <ul className="space-y-2 mt-1">
                  {analysis.candidates.map((candidate, index) => (
                    <li key={`${candidate.root}-${index}`} className="border border-dune-200 p-3 text-sm">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="arabic text-xl" dir="rtl">{candidate.root}</span>
                        <span className="text-xs text-dune-600">
                          stem {candidate.stem}
                          {candidate.prefix ? ` · prefix ${candidate.prefix}` : ""}
                          {candidate.suffix ? ` · suffix ${candidate.suffix}` : ""}
                        </span>
                        <span className="flex-1" />
                        <span className="text-xs font-semibold">{confidencePercent(candidate.confidence)}% heuristic confidence</span>
                      </div>
                      <div className="h-1 bg-dune-200 mt-1" aria-hidden="true">
                        <div className="h-1 bg-islam-600" style={{ width: `${confidencePercent(candidate.confidence)}%` }} />
                      </div>
                      {candidate.evidence?.length > 0 && (
                        <p className="text-xs text-dune-600 mt-1">{candidate.evidence.join(" · ")}</p>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ) : <p className="text-sm text-dune-600">No plausible analysis was generated for this input.</p>}

            {analysis.dictionary_matches?.length > 0 && (
              <div>
                <h3 className="font-semibold text-sm">Published dictionary matches</h3>
                <ul className="space-y-2 mt-1">
                  {analysis.dictionary_matches.map((entry, index) => <DictionaryEntry key={index} entry={entry} />)}
                </ul>
              </div>
            )}
            <ul className="text-xs text-dune-600 list-disc pl-5">
              {analysis.notes?.map((note) => <li key={note}>{note}</li>)}
            </ul>
            <p className="text-xs text-dune-500 italic">{analysis.disclaimer}</p>
          </div>
        )}
      </Box>

      <Box title="Root explorer">
        <form onSubmit={(event) => exploreRoot(rootQuery, event)} className="flex flex-wrap gap-2">
          <input
            value={rootQuery} onChange={(event) => setRootQuery(event.target.value)}
            placeholder="e.g. كتب or ك ت ب" dir="auto"
            className="flex-1 min-w-[220px] border border-dune-300 bg-white px-3 py-2 arabic text-xl"
          />
          <button type="submit" className="account-button account-primary" disabled={busy === "root"}>
            {busy === "root" ? "Searching…" : "Explore root"}
          </button>
        </form>
        {roots.length > 0 && (
          <div className="text-sm">
            <p className="text-dune-600 mb-1">Published roots in the dictionary:</p>
            <div className="flex flex-wrap gap-1 max-h-24 overflow-y-auto">
              {roots.map((root) => (
                <button key={root} type="button" className="account-button arabic" dir="rtl" onClick={() => exploreRoot(root)}>
                  {root}
                </button>
              ))}
            </div>
          </div>
        )}

        {rootData && (
          <div className="space-y-3">
            {!rootData.valid ? (
              <p className="text-sm text-dune-700">{rootData.note}</p>
            ) : (
              <>
                <h3 className="text-lg font-semibold">
                  Root <span className="arabic" dir="rtl">{rootData.display}</span>
                </h3>
                {rootData.dictionary_entries?.length > 0 ? (
                  <ul className="space-y-2">
                    {rootData.dictionary_entries.map((entry, index) => <DictionaryEntry key={index} entry={entry} />)}
                  </ul>
                ) : <p className="text-sm text-dune-600">No published dictionary entries matched this root.</p>}
                <div>
                  <h4 className="font-semibold text-sm">Quran occurrences ({rootData.quran_occurrences?.length || 0})</h4>
                  {rootData.occurrence_note && <p className="text-sm text-dune-600">{rootData.occurrence_note}</p>}
                  <ul className="space-y-2 mt-1">
                    {(rootData.quran_occurrences || []).map((occurrence) => (
                      <li key={occurrence.key} className="border border-dune-200 p-2 text-sm">
                        <a
                          href={verseHref(occurrence.surah, occurrence.verse)}
                          className="font-semibold text-islam-800 underline"
                        >
                          Quran {occurrence.surah}:{occurrence.verse}
                        </a>
                        <span className="text-dune-600"> · {occurrence.surah_name}</span>
                        <p className="arabic text-xl text-right mt-1" dir="rtl">{occurrence.text_uthmani}</p>
                      </li>
                    ))}
                  </ul>
                </div>
                <p className="text-xs text-dune-500 italic">{rootData.analysis_note}</p>
                <p className="text-xs text-dune-500 italic">{rootData.disclaimer}</p>
              </>
            )}
          </div>
        )}
      </Box>

      <Box title="Find a word in the Quran">
        <form onSubmit={searchWord} className="flex flex-wrap gap-2">
          <input
            required value={wordQuery} onChange={(event) => setWordQuery(event.target.value)}
            placeholder="Arabic word" dir="auto"
            className="flex-1 min-w-[220px] border border-dune-300 bg-white px-3 py-2 arabic text-xl"
          />
          <button type="submit" className="account-button" disabled={busy === "word"}>Search</button>
        </form>
        {wordOccurrences && (
          <div className="text-sm">
            {wordOccurrences.note && <p className="text-dune-600">{wordOccurrences.note}</p>}
            <ul className="space-y-2 mt-1">
              {(wordOccurrences.quran_occurrences || []).map((occurrence) => (
                <li key={occurrence.key} className="border border-dune-200 p-2">
                  <a href={verseHref(occurrence.surah, occurrence.verse)} className="font-semibold text-islam-800 underline">
                    Quran {occurrence.surah}:{occurrence.verse}
                  </a>
                  <span className="text-dune-600"> · {occurrence.surah_name}</span>
                  <p className="arabic text-xl text-right mt-1" dir="rtl">{occurrence.text_uthmani}</p>
                </li>
              ))}
            </ul>
          </div>
        )}
      </Box>
    </div>
  );
}