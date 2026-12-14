import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api";
import { t } from "../shared/i18n";
import { quizPayload, referenceHref } from "./logic";

export default function QuizzesPanel({ user, onSignIn, onError }) {
  const [quizzes, setQuizzes] = useState([]);
  const [selectedSlug, setSelectedSlug] = useState(null);
  const [detail, setDetail] = useState(null);
  const [answers, setAnswers] = useState({});
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);

  const loadQuizzes = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiRequest("/learning/quizzes");
      const results = data.results || [];
      setQuizzes(results);
      setSelectedSlug((current) => (
        current && results.some((quiz) => quiz.slug === current) ? current : results[0]?.slug || null
      ));
    } catch (err) {
      onError(err.message);
    } finally {
      setLoading(false);
    }
  }, [onError]);

  useEffect(() => { loadQuizzes(); }, [loadQuizzes]);

  useEffect(() => {
    if (!selectedSlug) { setDetail(null); return; }
    setResult(null);
    setAnswers({});
    apiRequest(`/learning/quizzes/${selectedSlug}`).then(
      setDetail,
      (err) => onError(err.message),
    );
  }, [selectedSlug, onError]);

  async function submit(event) {
    event.preventDefault();
    if (!user) { onSignIn(); return; }
    setBusy(true);
    try {
      const data = await apiRequest(`/learning/quizzes/${selectedSlug}/submit`, {
        method: "POST", body: { answers: quizPayload(answers) },
      });
      setResult(data);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid lg:grid-cols-[280px_minmax(0,1fr)] gap-4 items-start">
      <aside className="border border-dune-200 bg-white p-3">
        <h2 className="font-semibold text-sm uppercase tracking-wide text-dune-600">{t("quizzes", "Quizzes")}</h2>
        {loading && <p role="status" className="text-sm">Loading…</p>}
        {!loading && !quizzes.length && <p className="text-sm text-dune-600">{t("noQuizzes", "No reviewed quizzes are available yet.")}</p>}
        <ul className="space-y-1">
          {quizzes.map((quiz) => (
            <li key={quiz.slug}>
              <button
                type="button" onClick={() => setSelectedSlug(quiz.slug)}
                className={`w-full text-left p-2 border text-sm ${
                  quiz.slug === selectedSlug ? "border-islam-400 bg-islam-50" : "border-transparent hover:border-dune-300"
                }`}
              >
                <span className="block font-semibold">{quiz.title}</span>
                <span className="block text-xs text-dune-600">
                  {quiz.question_count} questions · pass {quiz.passing_score}%
                </span>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <section className="border border-dune-200 bg-white p-4 min-w-0 space-y-3">
        {!detail ? <p className="text-sm text-dune-600">{t("selectQuiz", "Select a quiz.")}</p> : (
          <>
            <div>
              <h2 className="text-xl font-bold">{detail.quiz.title}</h2>
              <p className="text-sm text-dune-700">{detail.quiz.description}</p>
              <p className="text-xs text-dune-600 mt-1">
                {t("quizEducational", "Reviewed answer keys only. This is an educational check, not a religious certification.")}
              </p>
            </div>

            {!detail.questions.length ? (
              <p className="text-sm text-dune-700">{detail.detail}</p>
            ) : result ? (
              <div className="space-y-3">
                <div className={`p-3 border text-sm font-semibold ${
                  result.passed
                    ? "border-islam-300 bg-islam-50 text-islam-800"
                    : "border-gold-300 bg-gold-50 text-gold-800"
                }`}>
                  Score {result.score}% ({result.correct}/{result.total}) — {result.passed ? "passed" : "not passed"}.
                  {t("passingScore", "Passing score is {score}%.", { score: result.passing_score })}
                </div>
                <ol className="space-y-3">
                  {result.results.map((item, index) => (
                    <li key={item.question} className={`border p-3 text-sm ${item.correct ? "border-islam-300" : "border-red-300"}`}>
                      <p className="font-semibold">{index + 1}. {item.prompt}</p>
                      <p className="mt-1">
                        Your answer: <strong>{item.choices[item.selected_index] ?? "No answer"}</strong>
                        {!item.correct && (
                          <> · Correct answer: <strong>{item.choices[item.correct_index]}</strong></>
                        )}
                      </p>
                      {item.explanation && <p className="mt-1 text-dune-700">{item.explanation}</p>}
                      {item.references?.length > 0 && (
                        <p className="mt-1 text-xs text-dune-600">
                          References:{" "}
                          {item.references.map((reference, referenceIndex) => {
                            const href = referenceHref(reference);
                            return (
                              <span key={`${reference}-${referenceIndex}`}>
                                {href ? <a href={href} className="underline mr-2">{reference}</a> : <span className="mr-2">{reference}</span>}
                              </span>
                            );
                          })}
                        </p>
                      )}
                    </li>
                  ))}
                </ol>
                <button
                  type="button" className="account-button"
                  onClick={() => { setResult(null); setAnswers({}); }}
                >
                  {t("retakeQuiz", "Retake quiz")}
                </button>
              </div>
            ) : (
              <form onSubmit={submit} className="space-y-4">
                {detail.questions.map((question, index) => (
                  <fieldset key={question.id} className="border border-dune-200 p-3">
                    <legend className="font-semibold px-1">{index + 1}. {question.prompt}</legend>
                    <div className="space-y-1 mt-2">
                      {question.choices.map((choice, choiceIndex) => (
                        <label key={choiceIndex} className="flex items-start gap-2 text-sm">
                          <input
                            type="radio" name={`question-${question.id}`}
                            checked={answers[question.id] === choiceIndex}
                            onChange={() => setAnswers({ ...answers, [question.id]: choiceIndex })}
                          />
                          <span>{choice}</span>
                        </label>
                      ))}
                    </div>
                  </fieldset>
                ))}
                <div className="flex flex-wrap items-center gap-2">
                  <button type="submit" className="account-button account-primary" disabled={busy}>
                    {busy ? "Scoring…" : user ? t("submitAnswers", "Submit answers") : t("signInSubmit", "Sign in to submit")}
                  </button>
                  <span className="text-xs text-dune-600">
                    {t("answered", "Answered {answered}/{total}", { answered: Object.keys(answers).length, total: detail.questions.length })}
                  </span>
                </div>
              </form>
            )}
          </>
        )}
      </section>
    </div>
  );
}