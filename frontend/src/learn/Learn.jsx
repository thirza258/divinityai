import { useState } from "react";
import AccountDialog from "../AccountDialog";
import AppHeader from "../shared/AppHeader";
import { useSession } from "../shared/useSession";
import { t } from "../shared/i18n";
import ArabicPanel from "./ArabicPanel";
import VocabularyPanel from "./VocabularyPanel";
import MemorizationPanel from "./MemorizationPanel";
import PathsPanel from "./PathsPanel";
import QuizzesPanel from "./QuizzesPanel";

export default function Learn() {
  const TABS = [
    ["arabic", t("tabArabic", "Arabic tools")],
    ["vocabulary", t("tabVocabulary", "Vocabulary")],
    ["memorization", t("tabMemorization", "Memorization")],
    ["paths", t("tabPaths", "Learning paths")],
    ["quizzes", t("tabQuizzes", "Quizzes")],
  ];
  const { user, setUser, state, signOut } = useSession();
  const [accountMode, setAccountMode] = useState(null);
  const [tab, setTab] = useState("arabic");
  const [error, setError] = useState("");

  async function handleSignOut() {
    try { await signOut(); } catch (err) { setError(err.message); }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <AppHeader
        section="learn"
        user={user}
        sessionState={state}
        onSignIn={() => setAccountMode("login")}
        onSignOut={handleSignOut}
      />
      <main className="max-w-6xl w-full mx-auto px-4 py-6 flex-1">
        <div className="mb-4">
          <h1 className="text-2xl font-bold">{t("learnTitle", "Arabic & Islamic learning")}</h1>
          <p className="text-sm text-dune-700">
            {t(
              "learnDescription",
              "Use computational Arabic analysis, review vocabulary, track memorization and follow reviewed learning paths. Analysis and quizzes are aids, not religious rulings or recitation certification.",
            )}
          </p>
        </div>
        {error && <p role="alert" className="account-error mb-3">{error}</p>}

        <nav className="flex flex-wrap gap-1 mb-4" aria-label="Learning sections">
          {TABS.map(([key, label]) => (
            <button
              key={key} type="button" onClick={() => setTab(key)}
              aria-current={tab === key ? "page" : undefined}
              className={`account-button ${tab === key ? "account-primary" : ""}`}
            >
              {label}
            </button>
          ))}
        </nav>

        {tab === "arabic" && <ArabicPanel onError={setError} />}
        {tab === "vocabulary" && (
          <VocabularyPanel user={user} sessionState={state} onSignIn={() => setAccountMode("login")} onError={setError} />
        )}
        {tab === "memorization" && (
          <MemorizationPanel user={user} sessionState={state} onSignIn={() => setAccountMode("login")} onError={setError} />
        )}
        {tab === "paths" && (
          <PathsPanel user={user} onSignIn={() => setAccountMode("login")} onError={setError} />
        )}
        {tab === "quizzes" && (
          <QuizzesPanel user={user} onSignIn={() => setAccountMode("login")} onError={setError} />
        )}
      </main>

      {accountMode && (
        <AccountDialog
          user={null}
          initialMode={accountMode}
          onClose={() => setAccountMode(null)}
          onAccount={(nextUser) => { setUser(nextUser); setAccountMode(null); }}
        />
      )}
    </div>
  );
}