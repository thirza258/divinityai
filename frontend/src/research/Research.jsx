import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api";
import AccountDialog from "../AccountDialog";
import AppHeader from "../shared/AppHeader";
import { t } from "../shared/i18n";
import { useSession } from "../shared/useSession";
import WorkspaceView from "./WorkspaceView";
import { formatCounts } from "./logic";

function Notice({ kind = "info", children }) {
  if (!children) return null;
  const className = kind === "error"
    ? "account-error"
    : kind === "success"
      ? "border border-islam-300 bg-islam-50 text-islam-800 p-3 text-sm"
      : "border border-dune-300 bg-dune-50 text-dune-800 p-3 text-sm";
  return <p role={kind === "error" ? "alert" : "status"} className={className}>{children}</p>;
}

const EMPTY_FORM = { title: "", question: "", description: "" };

export default function Research() {
  const { user, setUser, state, signOut } = useSession();
  const [accountMode, setAccountMode] = useState(null);
  const [workspaces, setWorkspaces] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [showCreate, setShowCreate] = useState(false);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadWorkspaces = useCallback(async () => {
    if (!user) {
      setWorkspaces([]);
      return;
    }
    setLoading(true);
    try {
      const data = await apiRequest("/research/workspaces/");
      const results = data.results || [];
      setWorkspaces(results);
      setSelectedId((current) => (
        current && results.some((workspace) => workspace.id === current) ? current : results[0]?.id || null
      ));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => { loadWorkspaces(); }, [loadWorkspaces]);

  async function createWorkspace(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const workspace = await apiRequest("/research/workspaces/", { method: "POST", body: form });
      setForm(EMPTY_FORM);
      setShowCreate(false);
      setNotice(t("workspaceCreated", "Workspace created. Add a research question and start a task when you are ready."));
      await loadWorkspaces();
      setSelectedId(workspace.id);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleSignOut() {
    try {
      await signOut();
      setSelectedId(null);
      setWorkspaces([]);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <AppHeader
        section="research"
        user={user}
        sessionState={state}
        onSignIn={() => setAccountMode("login")}
        onSignOut={handleSignOut}
      />
      <main className="max-w-7xl w-full mx-auto px-4 py-6 flex-1">
        <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
          <div>
            <h1 className="text-2xl font-bold">{t("researchWorkspace", "Research workspace")}</h1>
            <p className="text-sm text-dune-700">
              {t(
                "researchDescription",
                "Plan a question, inspect retrieved evidence, compare documented passages and export a citation-audited report. Workspaces are private unless you share or publish them.",
              )}
            </p>
          </div>
          {user && (
            <button type="button" className="account-button account-primary" onClick={() => setShowCreate((value) => !value)}>
              {showCreate ? t("closeWorkspace", "Close") : t("newWorkspaceBtn", "+ New workspace")}
            </button>
          )}
        </div>

        <Notice kind="error">{error}</Notice>
        <Notice kind="success">{notice}</Notice>

        {state === "loading" && <p role="status">{t("loadingAccount", "Loading your account…")}</p>}
        {state === "ready" && !user && (
          <section className="border border-dune-200 bg-white p-6 space-y-3 max-w-2xl">
            <h2 className="text-lg font-semibold">{t("signInResearch", "Sign in to use research workspaces")}</h2>
            <p className="text-sm text-dune-700">
              {t(
                "researchWorkspacesDesc",
                "Research workspaces keep your question, evidence, annotations and reports private. The Quran and Hadith library remains available without an account.",
              )}
            </p>
            <div className="flex gap-2">
              <button type="button" className="account-button account-primary" onClick={() => setAccountMode("login")}>
                {t("signIn", "Sign in")}
              </button>
              <a href="/library.html#/quran" className="account-button inline-block">Browse the library</a>
            </div>
          </section>
        )}

        {showCreate && user && (
          <form onSubmit={createWorkspace} className="border border-dune-200 bg-white p-4 mb-4 space-y-3">
            <div className="grid md:grid-cols-2 gap-3">
              <label className="text-sm font-semibold">
                {t("researchTitleField", "Title")}
                <input
                  required maxLength={200} value={form.title}
                  onChange={(event) => setForm({ ...form, title: event.target.value })}
                  className="mt-1 w-full border border-dune-300 bg-white px-3 py-2 font-normal"
                  placeholder={t("researchPlaceholder", "e.g. Patience in the Quran")}
                />
              </label>
              <label className="text-sm font-semibold">
                {t("researchQuestion", "Research question")}
                <input
                  value={form.question}
                  onChange={(event) => setForm({ ...form, question: event.target.value })}
                  className="mt-1 w-full border border-dune-300 bg-white px-3 py-2 font-normal"
                  placeholder="What does the Quran say about patience?"
                />
              </label>
            </div>
            <label className="text-sm font-semibold block">
              {t("researchDescriptionField", "Description")}
              <textarea
                rows={2} value={form.description}
                onChange={(event) => setForm({ ...form, description: event.target.value })}
                className="mt-1 w-full border border-dune-300 bg-white px-3 py-2 font-normal"
              />
            </label>
            <button type="submit" className="account-button account-primary" disabled={busy}>
              {busy ? "Creating…" : t("createWorkspaceBtn", "Create workspace")}
            </button>
          </form>
        )}

        {user && (
          <div className="grid lg:grid-cols-[280px_minmax(0,1fr)] gap-4 items-start">
            <aside className="border border-dune-200 bg-white p-3 space-y-1">
              <h2 className="text-xs uppercase tracking-wide text-dune-600 font-semibold px-1">{t("workspaces", "Workspaces")}</h2>
              {loading && <p role="status" className="text-sm p-1">Loading…</p>}
              {!loading && !workspaces.length && <p className="text-sm p-1 text-dune-600">{t("noWorkspaces", "No workspaces yet.")}</p>}
              <ul className="space-y-1">
                {workspaces.map((workspace) => (
                  <li key={workspace.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedId(workspace.id)}
                      aria-current={workspace.id === selectedId ? "true" : undefined}
                      className={`w-full text-left p-2 border ${
                        workspace.id === selectedId
                          ? "border-islam-400 bg-islam-50"
                          : "border-transparent hover:border-dune-300"
                      }`}
                    >
                      <span className="block font-semibold text-sm">{workspace.title}</span>
                      <span className="block text-xs text-dune-600">
                        {workspace.visibility} · {formatCounts(workspace.counts)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </aside>

            {selectedId ? (
              <WorkspaceView
                key={selectedId}
                workspaceId={selectedId}
                user={user}
                onChanged={loadWorkspaces}
                onDeleted={() => { setSelectedId(null); loadWorkspaces(); }}
              />
            ) : (
              <section className="border border-dune-200 bg-white p-6 text-sm text-dune-700">
                Create a workspace to begin. A research task retrieves published sources, shows every step,
                audits citations and produces a report you can edit and export.
              </section>
            )}
          </div>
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