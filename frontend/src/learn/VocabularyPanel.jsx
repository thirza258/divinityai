import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api";
import { withQuery } from "../shared/useSession";
import { qualityFor } from "./logic";
import { t } from "../shared/i18n";

function SignInPrompt({ message, onSignIn }) {
  return (
    <section className="border border-dune-200 bg-white p-6 space-y-2 max-w-2xl">
      <h2 className="text-lg font-semibold">{t("signInToTrack", "Sign in to track vocabulary")}</h2>
      <p className="text-sm text-dune-700">{message}</p>
      <button type="button" className="account-button account-primary" onClick={onSignIn}>{t("signIn", "Sign in")}</button>
    </section>
  );
}

function ReviewCard({ entry, onReview, busy }) {
  const item = entry.item;
  const translation = item.translation_en || item.translation_id;
  const state = entry.queue_state || entry.review?.state;
  return (
    <article className="border border-dune-200 bg-white p-4 space-y-2">
      <div className="flex items-center justify-between gap-2 text-xs text-dune-600">
        <span className="uppercase tracking-wide">{state === "new" ? "New word" : "Due review"}</span>
        {entry.review?.interval_days != null && <span>interval {entry.review.interval_days}d</span>}
      </div>
      <p className="arabic text-4xl text-right" dir="rtl">{item.arabic}</p>
      {item.transliteration && <p className="text-sm text-dune-600 text-center">{item.transliteration}</p>}
      <p className="text-center font-semibold">{translation || "—"}</p>
      {item.root && <p className="text-xs text-center text-dune-600">Root: <span dir="rtl">{item.root}</span></p>}
      {item.example_ar && (
        <div className="border-t border-dune-200 pt-2">
          <p className="arabic text-lg text-right" dir="rtl">{item.example_ar}</p>
          {item.example_translation && <p className="text-xs text-dune-600 mt-1">{item.example_translation}</p>}
        </div>
      )}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-1 pt-2">
        {[["again", "Again"], ["hard", "Hard"], ["good", "Good"], ["easy", "Easy"]].map(([key, label]) => (
          <button
            key={key} type="button" className="account-button"
            disabled={busy} onClick={() => onReview(item, qualityFor(key))}
          >
            {label}
          </button>
        ))}
      </div>
    </article>
  );
}

export default function VocabularyPanel({ user, sessionState, onSignIn, onError }) {
  const [language, setLanguage] = useState("ar-en");
  const [queue, setQueue] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [decks, setDecks] = useState([]);
  const [selectedDeck, setSelectedDeck] = useState(null);
  const [deckItems, setDeckItems] = useState([]);
  const [newDeck, setNewDeck] = useState({ name: "", language: "ar-en" });
  const [newItem, setNewItem] = useState({ arabic: "", transliteration: "", translation_en: "", translation_id: "", root: "" });

  const loadQueue = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const data = await apiRequest(withQuery("/learning/vocabulary/daily", { language, limit: 10 }));
      setQueue(data.items || []);
      setSummary(data.summary || null);
    } catch (err) {
      onError(err.message);
    } finally {
      setLoading(false);
    }
  }, [user, language, onError]);

  const loadDecks = useCallback(async () => {
    if (!user) return;
    try {
      const data = await apiRequest("/learning/vocabulary/decks");
      setDecks(data.results || []);
    } catch (err) {
      onError(err.message);
    }
  }, [user, onError]);

  useEffect(() => { loadQueue(); }, [loadQueue]);
  useEffect(() => { loadDecks(); }, [loadDecks]);
  useEffect(() => {
    if (!selectedDeck) { setDeckItems([]); return; }
    apiRequest(`/learning/vocabulary/decks/${selectedDeck.id}/items?page_size=100`).then(
      (data) => setDeckItems(data.results || []),
      (err) => onError(err.message),
    );
  }, [selectedDeck, onError]);

  async function review(item, quality) {
    setBusy(true);
    try {
      const data = await apiRequest("/learning/vocabulary/review", {
        method: "POST", body: { item: item.id, quality },
      });
      setQueue((current) => current.filter((entry) => entry.item.id !== item.id));
      setSummary(data.summary || null);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function createDeck(event) {
    event.preventDefault();
    try {
      const deck = await apiRequest("/learning/vocabulary/decks", {
        method: "POST", body: newDeck,
      });
      setDecks((current) => [deck, ...current]);
      setNewDeck({ name: "", language });
      setSelectedDeck(deck);
    } catch (err) {
      onError(err.message);
    }
  }

  async function addItem(event) {
    event.preventDefault();
    if (!selectedDeck) return;
    try {
      const item = await apiRequest(`/learning/vocabulary/decks/${selectedDeck.id}/items`, {
        method: "POST", body: newItem,
      });
      setDeckItems((current) => [...current, item]);
      setNewItem({ arabic: "", transliteration: "", translation_en: "", translation_id: "", root: "" });
    } catch (err) {
      onError(err.message);
    }
  }

  if (sessionState === "loading") return <p role="status">Loading account…</p>;
  if (!user) {
    return (
      <SignInPrompt
        message={t("vocabReviewNote", "Vocabulary review, spaced repetition and personal decks are tied to your account.")}
        onSignIn={onSignIn}
      />
    );
  }

  return (
    <div className="space-y-4">
      <section className="border border-dune-200 bg-white p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">{t("dailyReview", "Daily review")}</h2>
          <div className="flex items-center gap-2 text-sm">
            <label>
              Language
              <select
                value={language} onChange={(event) => setLanguage(event.target.value)}
                className="ml-2 border border-dune-300 bg-white px-2 py-1"
              >
                <option value="ar-en">Arabic → English</option>
                <option value="ar-id">Arabic → Indonesian</option>
              </select>
            </label>
            <button type="button" className="account-button" onClick={loadQueue} disabled={loading}>
              Reload queue
            </button>
          </div>
        </div>
        {summary && (
          <p className="text-sm text-dune-700">
            {summary.due_now} due · {summary.new_items} new · {summary.reviewed_items} reviewed · {summary.lapses} lapses
          </p>
        )}
        {loading ? <p role="status" className="text-sm">Loading words…</p> : null}
        {!loading && !queue.length ? (
          <p className="text-sm text-dune-600">
            {t(
              "noWordsDue",
              "No words are due right now. Reviewing a card schedules it with spaced repetition; new starter words appear here automatically.",
            )}
          </p>
        ) : (
          <div className="grid md:grid-cols-2 gap-3">
            {queue.map((entry) => (
              <ReviewCard key={entry.item.id} entry={entry} onReview={review} busy={busy} />
            ))}
          </div>
        )}
        <p className="text-xs text-dune-500">
          {t("scheduleAid", "The schedule is a study aid. It does not certify mastery or pronunciation.")}
        </p>
      </section>

      <section className="border border-dune-200 bg-white p-4 space-y-3">
        <h2 className="font-semibold">{t("decks", "Decks")}</h2>
        <div className="grid md:grid-cols-[260px_minmax(0,1fr)] gap-3 items-start">
          <div>
            <ul className="space-y-1">
              {decks.map((deck) => (
                <li key={deck.id}>
                  <button
                    type="button" onClick={() => setSelectedDeck(deck)}
                    className={`w-full text-left p-2 border text-sm ${
                      selectedDeck?.id === deck.id ? "border-islam-400 bg-islam-50" : "border-transparent hover:border-dune-300"
                    }`}
                  >
                    <span className="block font-semibold">{deck.name}</span>
                    <span className="block text-xs text-dune-600">
                      {deck.language} · {deck.item_count} words{deck.is_starter ? " · starter" : ""}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            <form onSubmit={createDeck} className="mt-3 space-y-1 text-sm border-t border-dune-200 pt-3">
              <input
                required value={newDeck.name} placeholder="New deck name"
                onChange={(event) => setNewDeck({ ...newDeck, name: event.target.value })}
                className="w-full border border-dune-300 bg-white px-2 py-1"
              />
              <select
                value={newDeck.language} onChange={(event) => setNewDeck({ ...newDeck, language: event.target.value })}
                className="w-full border border-dune-300 bg-white px-2 py-1"
              >
                <option value="ar-en">Arabic → English</option>
                <option value="ar-id">Arabic → Indonesian</option>
              </select>
              <button type="submit" className="account-button">Create deck</button>
            </form>
          </div>

          <div className="min-w-0">
            {selectedDeck ? (
              <>
                <h3 className="font-semibold mb-2">{selectedDeck.name}</h3>
                <ul className="space-y-1 max-h-80 overflow-y-auto">
                  {deckItems.map((item) => (
                    <li key={item.id} className="border border-dune-200 p-2 text-sm flex flex-wrap gap-2 items-center">
                      <span className="arabic text-xl" dir="rtl">{item.arabic}</span>
                      <span className="flex-1">{item.translation_en || item.translation_id}</span>
                      {item.root && <span className="text-xs text-dune-600">root {item.root}</span>}
                    </li>
                  ))}
                </ul>
                {!selectedDeck.is_starter && (
                  <form onSubmit={addItem} className="mt-3 grid md:grid-cols-2 gap-2 text-sm">
                    <input
                      required value={newItem.arabic} placeholder="Arabic word" dir="auto"
                      onChange={(event) => setNewItem({ ...newItem, arabic: event.target.value })}
                      className="border border-dune-300 bg-white px-2 py-1 arabic text-lg"
                    />
                    <input
                      value={newItem.root} placeholder="Root (optional)"
                      onChange={(event) => setNewItem({ ...newItem, root: event.target.value })}
                      className="border border-dune-300 bg-white px-2 py-1"
                    />
                    <input
                      value={newItem.transliteration} placeholder="Transliteration"
                      onChange={(event) => setNewItem({ ...newItem, transliteration: event.target.value })}
                      className="border border-dune-300 bg-white px-2 py-1"
                    />
                    <input
                      value={selectedDeck.language === "ar-id" ? newItem.translation_id : newItem.translation_en}
                      placeholder="Translation"
                      onChange={(event) => setNewItem({
                        ...newItem,
                        [selectedDeck.language === "ar-id" ? "translation_id" : "translation_en"]: event.target.value,
                      })}
                      className="border border-dune-300 bg-white px-2 py-1"
                    />
                    <button type="submit" className="account-button md:col-span-2">Add word</button>
                  </form>
                )}
              </>
            ) : <p className="text-sm text-dune-600">{t("noDecks", "Select a deck to view its words.")}</p>}
          </div>
        </div>
      </section>
    </div>
  );
}