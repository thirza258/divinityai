import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api";
import { verseHref } from "./logic";
import { t } from "../shared/i18n";

function SignInPrompt({ onSignIn }) {
  return (
    <section className="border border-dune-200 bg-white p-6 space-y-2 max-w-2xl">
      <h2 className="text-lg font-semibold">Sign in to track memorization</h2>
      <p className="text-sm text-dune-700">
        Memorization plans and review scheduling are stored privately in your account.
      </p>
      <button type="button" className="account-button account-primary" onClick={onSignIn}>{t("signIn", "Sign in")}</button>
    </section>
  );
}

const STATUS_STYLE = {
  new: "border-dune-300 bg-dune-100 text-dune-700",
  learning: "border-gold-300 bg-gold-50 text-gold-800",
  review: "border-islam-300 bg-islam-50 text-islam-800",
  mastered: "border-islam-500 bg-islam-100 text-islam-900",
};

export default function MemorizationPanel({ user, sessionState, onSignIn, onError }) {
  const [plans, setPlans] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [plan, setPlan] = useState(null);
  const [verses, setVerses] = useState([]);
  const [form, setForm] = useState({
    title: "", surah_number: 1, verse_start: 1, verse_end: 7, daily_target: 3,
  });
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);

  const loadPlans = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const data = await apiRequest("/learning/memorization/plans?page_size=100");
      const results = data.results || [];
      setPlans(results);
      setSelectedId((current) => (
        current && results.some((item) => item.id === current) ? current : results[0]?.id || null
      ));
    } catch (err) {
      onError(err.message);
    } finally {
      setLoading(false);
    }
  }, [user, onError]);

  const loadPlan = useCallback(async (id) => {
    if (!id) { setPlan(null); setVerses([]); return; }
    try {
      const [detail, verseData] = await Promise.all([
        apiRequest(`/learning/memorization/plans/${id}`),
        apiRequest(`/learning/memorization/plans/${id}/verses?page_size=100`),
      ]);
      setPlan(detail);
      setVerses(verseData.results || []);
    } catch (err) {
      onError(err.message);
    }
  }, [onError]);

  useEffect(() => { loadPlans(); }, [loadPlans]);
  useEffect(() => { loadPlan(selectedId); }, [selectedId, loadPlan]);

  async function createPlan(event) {
    event.preventDefault();
    setBusy(true);
    try {
      const created = await apiRequest("/learning/memorization/plans", { method: "POST", body: form });
      await loadPlans();
      setSelectedId(created.id);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function review(verseNumber, result) {
    setBusy(true);
    try {
      const data = await apiRequest(`/learning/memorization/plans/${selectedId}/review`, {
        method: "POST", body: { verse_number: verseNumber, result },
      });
      setVerses((current) => current.map((verse) => (
        verse.verse_number === verseNumber ? { ...verse, ...data.verse } : verse
      )));
      setPlan((current) => current ? { ...current, summary: data.summary } : current);
      setPlans((current) => current.map((item) => (
        item.id === selectedId ? { ...item, summary: data.summary } : item
      )));
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (sessionState === "loading") return <p role="status">Loading account…</p>;
  if (!user) return <SignInPrompt onSignIn={onSignIn} />;

  return (
    <div className="grid lg:grid-cols-[280px_minmax(0,1fr)] gap-4 items-start">
      <div className="space-y-3">
        <section className="border border-dune-200 bg-white p-3">
          <h2 className="font-semibold text-sm uppercase tracking-wide text-dune-600">Your plans</h2>
          {loading && <p role="status" className="text-sm">Loading…</p>}
          {!loading && !plans.length && <p className="text-sm text-dune-600">No memorization plans yet.</p>}
          <ul className="space-y-1">
            {plans.map((item) => (
              <li key={item.id}>
                <button
                  type="button" onClick={() => setSelectedId(item.id)}
                  className={`w-full text-left p-2 border text-sm ${
                    item.id === selectedId ? "border-islam-400 bg-islam-50" : "border-transparent hover:border-dune-300"
                  }`}
                >
                  <span className="block font-semibold">{item.title}</span>
                  <span className="block text-xs text-dune-600">
                    Surah {item.surah_number}:{item.verse_start}–{item.verse_end} ·{" "}
                    {item.summary?.percent ?? 0}% mastered
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>

        <form onSubmit={createPlan} className="border border-dune-200 bg-white p-3 space-y-2 text-sm">
          <h2 className="font-semibold">New memorization plan</h2>
          <input
            required value={form.title} placeholder="Plan title"
            onChange={(event) => setForm({ ...form, title: event.target.value })}
            className="w-full border border-dune-300 bg-white px-2 py-1"
          />
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs font-semibold">
              Surah (1–114)
              <input
                type="number" min={1} max={114} value={form.surah_number}
                onChange={(event) => setForm({ ...form, surah_number: Number(event.target.value) })}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-1 font-normal"
              />
            </label>
            <label className="text-xs font-semibold">
              Daily target
              <input
                type="number" min={1} max={50} value={form.daily_target}
                onChange={(event) => setForm({ ...form, daily_target: Number(event.target.value) })}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-1 font-normal"
              />
            </label>
            <label className="text-xs font-semibold">
              First verse
              <input
                type="number" min={1} value={form.verse_start}
                onChange={(event) => setForm({ ...form, verse_start: Number(event.target.value) })}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-1 font-normal"
              />
            </label>
            <label className="text-xs font-semibold">
              Last verse
              <input
                type="number" min={1} value={form.verse_end}
                onChange={(event) => setForm({ ...form, verse_end: Number(event.target.value) })}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-1 font-normal"
              />
            </label>
          </div>
          <button type="submit" className="account-button account-primary" disabled={busy}>
            Create plan
          </button>
        </form>
      </div>

      <section className="border border-dune-200 bg-white p-4 min-w-0 space-y-3">
        {plan ? (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-lg font-bold">{plan.title}</h2>
                <p className="text-sm text-dune-700">
                  Surah {plan.surah_number}, verses {plan.verse_start}–{plan.verse_end}
                </p>
              </div>
              <a href={verseHref(plan.surah_number, plan.verse_start)} className="account-button inline-block">
                Open in Quran reader
              </a>
            </div>
            <p className="text-sm text-dune-700">
              {plan.summary?.mastered ?? 0}/{plan.summary?.total ?? 0} mastered ·{" "}
              {plan.summary?.weak ?? 0} weak · {plan.summary?.due_now ?? 0} due
            </p>
            <ol className="space-y-2">
              {verses.map((verse) => (
                <li key={verse.verse_number} className="border border-dune-200 p-3">
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <span className={`inline-block px-1.5 py-0.5 border text-xs font-semibold ${STATUS_STYLE[verse.status] || STATUS_STYLE.new}`}>
                      {verse.status}
                    </span>
                    <a href={verseHref(plan.surah_number, verse.verse_number)} className="font-semibold text-islam-800 underline">
                      Verse {plan.surah_number}:{verse.verse_number}
                    </a>
                    <span className="text-xs text-dune-600">
                      reviews {verse.review_count} · lapses {verse.lapses}
                    </span>
                  </div>
                  {verse.text_uthmani ? (
                    <p className="arabic text-2xl text-right mt-2" dir="rtl">{verse.text_uthmani}</p>
                  ) : (
                    <p className="text-xs text-dune-500 mt-1">
                      Verse text is not available in this deployment; open the Quran reader to read it.
                    </p>
                  )}
                  <div className="flex flex-wrap gap-1 mt-2">
                    {[["again", "Again"], ["good", "Good"], ["easy", "Easy"]].map(([key, label]) => (
                      <button
                        key={key} type="button" className="account-button" disabled={busy}
                        onClick={() => review(verse.verse_number, key)}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </li>
              ))}
            </ol>
            <p className="text-xs text-dune-500">
              This tracker is an assistive practice aid. It does not certify recitation accuracy — have your
              recitation reviewed by a qualified teacher.
            </p>
          </>
        ) : <p className="text-sm text-dune-600">Create or select a plan to begin.</p>}
      </section>
    </div>
  );
}