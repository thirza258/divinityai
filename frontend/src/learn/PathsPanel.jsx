import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api";
import Markdown from "../shared/Markdown";
import { t } from "../shared/i18n";
import { referenceHref } from "./logic";

export default function PathsPanel({ user, onSignIn, onError }) {
  const [paths, setPaths] = useState([]);
  const [selectedSlug, setSelectedSlug] = useState(null);
  const [detail, setDetail] = useState(null);
  const [selectedLessonId, setSelectedLessonId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);

  const loadPaths = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiRequest("/learning/paths?page_size=100");
      const results = data.results || [];
      setPaths(results);
      setSelectedSlug((current) => (
        current && results.some((path) => path.slug === current) ? current : results[0]?.slug || null
      ));
    } catch (err) {
      onError(err.message);
    } finally {
      setLoading(false);
    }
  }, [onError]);

  useEffect(() => { loadPaths(); }, [loadPaths]);

  useEffect(() => {
    if (!selectedSlug) { setDetail(null); return; }
    apiRequest(`/learning/paths/${selectedSlug}`).then(
      (data) => {
        setDetail(data);
        const firstIncomplete = data.lessons.find((lesson) => !lesson.completed) || data.lessons[0];
        setSelectedLessonId(firstIncomplete?.id || null);
      },
      (err) => onError(err.message),
    );
  }, [selectedSlug, onError]);

  async function completeLesson(lesson) {
    if (!user) { onSignIn(); return; }
    setBusy(true);
    try {
      const data = await apiRequest(`/learning/lessons/${lesson.id}/complete`, { method: "POST" });
      setDetail((current) => current ? {
        ...current,
        path: data.path,
        lessons: current.lessons.map((item) => item.id === lesson.id ? { ...item, completed: true } : item),
      } : current);
      await loadPaths();
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const lesson = detail?.lessons.find((item) => item.id === selectedLessonId) || null;

  return (
    <div className="grid lg:grid-cols-[300px_minmax(0,1fr)] gap-4 items-start">
      <aside className="space-y-3">
        <section className="border border-dune-200 bg-white p-3">
          <h2 className="font-semibold text-sm uppercase tracking-wide text-dune-600">{t("learningPaths", "Learning paths")}</h2>
          {loading && <p role="status" className="text-sm">Loading…</p>}
          {!loading && !paths.length && (
            <p className="text-sm text-dune-600">{t("noPaths", "No learning paths are published yet.")}</p>
          )}
          <ul className="space-y-1">
            {paths.map((path) => (
              <li key={path.slug}>
                <button
                  type="button" onClick={() => setSelectedSlug(path.slug)}
                  className={`w-full text-left p-2 border text-sm ${
                    path.slug === selectedSlug ? "border-islam-400 bg-islam-50" : "border-transparent hover:border-dune-300"
                  }`}
                >
                  <span className="block font-semibold">{path.title}</span>
                  <span className="block text-xs text-dune-600">
                    {path.level} · {path.completed_lessons}/{path.lessons_count} lessons · {path.percent}%
                  </span>
                  <span className="block h-1 bg-dune-200 mt-1" aria-hidden="true">
                    <span className="block h-1 bg-islam-600" style={{ width: `${Math.min(path.percent, 100)}%` }} />
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      </aside>

      <section className="border border-dune-200 bg-white p-4 min-w-0 space-y-3">
        {detail ? (
          <>
            <div>
              <h2 className="text-xl font-bold">{detail.path.title}</h2>
              <p className="text-sm text-dune-700">{detail.path.description}</p>
              <p className="text-xs text-dune-600 mt-1">
                {detail.path.level} · {detail.path.category} · {detail.path.completed_lessons}/{detail.path.lessons_count} lessons complete
              </p>
              {detail.path.source_note && <p className="text-xs text-dune-600 mt-1">{detail.path.source_note}</p>}
            </div>

            <nav className="flex flex-wrap gap-1" aria-label="Lessons">
              {detail.lessons.map((item) => (
                <button
                  key={item.id} type="button" onClick={() => setSelectedLessonId(item.id)}
                  aria-current={item.id === selectedLessonId ? "page" : undefined}
                  className={`account-button ${item.id === selectedLessonId ? "account-primary" : ""}`}
                >
                  {item.completed ? "✓ " : ""}{item.order}. {item.title}
                </button>
              ))}
            </nav>

            {lesson ? (
              <article className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-lg font-bold">{lesson.title}</h3>
                  <span className="text-xs text-dune-600">{lesson.estimated_minutes} min</span>
                </div>
                <Markdown text={lesson.content_md} />
                {lesson.references?.length > 0 && (
                  <div>
                    <h4 className="font-semibold text-sm">References</h4>
                    <ul className="list-disc pl-5 text-sm">
                      {lesson.references.map((reference) => {
                        const href = referenceHref(reference);
                        return (
                          <li key={reference}>
                            {href ? <a href={href} className="underline text-islam-800">{reference}</a> : reference}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                )}
                <div className="flex flex-wrap items-center gap-2">
                  {lesson.completed ? (
                    <span className="text-sm text-islam-700 font-semibold">Lesson completed</span>
                  ) : (
                    <button type="button" className="account-button account-primary" disabled={busy} onClick={() => completeLesson(lesson)}>
                      {user ? t("markComplete", "Mark lesson complete") : t("signInProgress", "Sign in to track progress")}
                    </button>
                  )}
                </div>
              </article>
            ) : <p className="text-sm text-dune-600">Select a lesson.</p>}
          </>
        ) : <p className="text-sm text-dune-600">Select a learning path.</p>}
      </section>
    </div>
  );
}