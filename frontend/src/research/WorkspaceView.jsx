import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api";
import Markdown from "../shared/Markdown";
import { t } from "../shared/i18n";
import { formatDate } from "../shared/useSession";
import {
  STEP_STATUS, TASK_STATUS, budgetPayload, parseSubQuestions,
  planText, reportExportHref, shortExcerpt,
} from "./logic";

function Notice({ kind = "info", children }) {
  if (!children) return null;
  const className = kind === "error"
    ? "account-error"
    : kind === "success"
      ? "border border-islam-300 bg-islam-50 text-islam-800 p-3 text-sm"
      : "border border-dune-300 bg-dune-50 text-dune-800 p-3 text-sm";
  return <p role={kind === "error" ? "alert" : "status"} className={className}>{children}</p>;
}

const STATUS_STYLE = {
  completed: "bg-islam-50 text-islam-800 border-islam-300",
  running: "bg-gold-50 text-gold-800 border-gold-300",
  failed: "bg-red-50 text-red-800 border-red-300",
  cancelled: "bg-dune-100 text-dune-700 border-dune-300",
  awaiting_plan: "bg-gold-50 text-gold-800 border-gold-300",
  ready: "bg-islam-50 text-islam-800 border-islam-300",
  pending: "bg-dune-100 text-dune-700 border-dune-300",
};

function Status({ value }) {
  return (
    <span className={`inline-block px-1.5 py-0.5 border text-xs font-semibold ${STATUS_STYLE[value] || STATUS_STYLE.pending}`}>
      {TASK_STATUS[value] || STEP_STATUS[value] || value}
    </span>
  );
}

function Section({ title, children, actions }) {
  return (
    <section className="border border-dune-200 bg-white p-4 space-y-3 min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">{title}</h3>
        {actions}
      </div>
      {children}
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Tasks                                                               */
/* ------------------------------------------------------------------ */

function TaskDetail({ workspace, task, isOwner, onTaskChanged, onError, onReportCreated }) {
  const [scope, setScope] = useState(task.plan?.scope || "");
  const [subQuestions, setSubQuestions] = useState(planText(task.plan));
  const [busy, setBusy] = useState(false);
  const editable = ["awaiting_plan", "ready"].includes(task.status);

  useEffect(() => {
    setScope(task.plan?.scope || "");
    setSubQuestions(planText(task.plan));
  }, [task.id, task.plan]);

  async function savePlan() {
    setBusy(true);
    try {
      const updated = await apiRequest(`/research/workspaces/${workspace.id}/tasks/${task.id}/`, {
        method: "PATCH",
        body: { plan: { scope, sub_questions: parseSubQuestions(subQuestions) } },
      });
      onTaskChanged(updated);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function start() {
    setBusy(true);
    try {
      const updated = await apiRequest(`/research/workspaces/${workspace.id}/tasks/${task.id}/start/`, {
        method: "POST",
      });
      onTaskChanged(updated);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    setBusy(true);
    try {
      const updated = await apiRequest(`/research/workspaces/${workspace.id}/tasks/${task.id}/cancel/`, {
        method: "POST",
      });
      onTaskChanged(updated);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function openReport() {
    setBusy(true);
    try {
      const report = await apiRequest(`/research/workspaces/${workspace.id}/tasks/${task.id}/report/`, {
        method: "POST",
      });
      onReportCreated(report);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Status value={task.status} />
        <span className="text-xs text-dune-600">
          {task.usage?.sources != null && `${task.usage.sources} sources · `}
          {task.usage?.llm_calls != null && `${task.usage.llm_calls} model calls · `}
          {task.usage?.seconds != null && `${task.usage.seconds}s`}
        </span>
        <span className="flex-1" />
        {editable && isOwner && (
          <button type="button" className="account-button" onClick={savePlan} disabled={busy}>
            Save plan
          </button>
        )}
        {editable && isOwner && (
          <button type="button" className="account-button account-primary" onClick={start} disabled={busy}>
            Approve plan &amp; start
          </button>
        )}
        {task.status === "running" && isOwner && (
          <button type="button" className="account-button" onClick={cancel} disabled={busy}>Cancel</button>
        )}
        {task.status === "completed" && (
          <button type="button" className="account-button" onClick={openReport} disabled={busy}>
            Open report
          </button>
        )}
      </div>

      {task.question && <p className="text-sm"><strong>Question:</strong> {task.question}</p>}
      {task.error && <Notice kind="error">{task.error}</Notice>}

      <div className="grid md:grid-cols-2 gap-3">
        <div className="space-y-2">
          <label className="block text-sm font-semibold">
            Scope
            <textarea
              rows={4} value={scope} readOnly={!editable}
              onChange={(event) => setScope(event.target.value)}
              className="mt-1 w-full border border-dune-300 bg-white px-3 py-2 font-normal"
            />
          </label>
          <label className="block text-sm font-semibold">
            Sub-questions (one per line, max 6)
            <textarea
              rows={6} value={subQuestions} readOnly={!editable}
              onChange={(event) => setSubQuestions(event.target.value)}
              className="mt-1 w-full border border-dune-300 bg-white px-3 py-2 font-normal"
            />
          </label>
          <p className="text-xs text-dune-600">
            Sub-questions steer retrieval only; they never become evidence. Budget:{" "}
            {task.budget?.max_seconds}s, {task.budget?.max_llm_calls} model calls, {task.budget?.max_sources} sources.
          </p>
        </div>
        <div className="space-y-2">
          <h4 className="text-sm font-semibold">Research steps</h4>
          <ol className="space-y-1">
            {(task.steps || []).map((step) => (
              <li key={step.index} className="border border-dune-200 p-2 text-sm">
                <div className="flex items-center gap-2">
                  <Status value={step.status} />
                  <span className="font-medium">{step.label}</span>
                </div>
                {step.detail && Object.keys(step.detail).length > 0 && (
                  <pre className="mt-1 text-xs text-dune-600 whitespace-pre-wrap break-words">
                    {JSON.stringify(step.detail, null, 1).slice(0, 600)}
                  </pre>
                )}
              </li>
            ))}
          </ol>
        </div>
      </div>

      {task.result?.draft && (
        <Section title="Draft synthesis">
          <p className="text-xs text-dune-600">
            Mode: {task.result.draft_mode === "model" ? "AI-assisted synthesis" : "extractive summary"}. This is a draft,
            not a ruling.
          </p>
          <Markdown text={task.result.draft} />
          {task.result.audit?.limitations?.length > 0 && (
            <div>
              <h4 className="text-sm font-semibold mt-2">Evidence limitations</h4>
              <ul className="list-disc pl-5 text-sm space-y-1">
                {task.result.audit.limitations.map((item, index) => <li key={index}>{item}</li>)}
              </ul>
            </div>
          )}
        </Section>
      )}
    </div>
  );
}

function TasksPanel({ workspace, tasks, refresh, setTasks, isOwner, onError, onReportCreated }) {
  const [question, setQuestion] = useState(workspace.question || "");
  const [selectedId, setSelectedId] = useState(tasks[0]?.id || null);
  const [detail, setDetail] = useState(null);
  const [busy, setBusy] = useState(false);
  const [budgets, setBudgets] = useState({
    maxSeconds: 120, maxLlmCalls: 4, maxSources: 24, maxSubquestions: 4,
  });

  const loadDetail = useCallback(async (id) => {
    if (!id) { setDetail(null); return; }
    try {
      const task = await apiRequest(`/research/workspaces/${workspace.id}/tasks/${id}/`);
      setDetail(task);
      setTasks((current) => current.map((item) => (item.id === task.id ? task : item)));
    } catch (err) {
      onError(err.message);
    }
  }, [workspace.id, setTasks, onError]);

  useEffect(() => {
    if (!selectedId && tasks.length) setSelectedId(tasks[0].id);
  }, [tasks, selectedId]);

  useEffect(() => { loadDetail(selectedId); }, [selectedId, loadDetail]);

  useEffect(() => {
    if (!detail || detail.status !== "running") return undefined;
    const timer = setInterval(() => loadDetail(detail.id), 1500);
    return () => clearInterval(timer);
  }, [detail, loadDetail]);

  async function createTask(event) {
    event.preventDefault();
    setBusy(true);
    try {
      const task = await apiRequest(`/research/workspaces/${workspace.id}/tasks/`, {
        method: "POST",
        body: { question, budget: budgetPayload(budgets) },
      });
      setTasks((current) => [task, ...current]);
      setSelectedId(task.id);
      setDetail(task);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function handleTaskChanged(task) {
    setDetail(task);
    setTasks((current) => current.map((item) => (item.id === task.id ? task : item)));
    if (task.status === "completed") refresh();
  }

  return (
    <div className="space-y-3">
      {isOwner && (
        <form onSubmit={createTask} className="border border-dune-200 bg-white p-4 space-y-3">
          <h3 className="font-semibold">New research task</h3>
          <label className="block text-sm font-semibold">
            Question
            <textarea
              required minLength={5} rows={2} value={question}
              onChange={(event) => setQuestion(event.target.value)}
              className="mt-1 w-full border border-dune-300 bg-white px-3 py-2 font-normal"
            />
          </label>
          <details className="text-sm">
            <summary className="cursor-pointer font-semibold">Budget limits</summary>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2">
              {[
                ["maxSeconds", "Max seconds", 300],
                ["maxLlmCalls", "Model calls", 12],
                ["maxSources", "Max sources", 40],
                ["maxSubquestions", "Sub-questions", 6],
              ].map(([key, label, max]) => (
                <label key={key} className="block text-xs font-semibold">
                  {label}
                  <input
                    type="number" min={1} max={max} value={budgets[key]}
                    onChange={(event) => setBudgets({ ...budgets, [key]: event.target.value })}
                    className="mt-1 w-full border border-dune-300 bg-white px-2 py-1 font-normal"
                  />
                </label>
              ))}
            </div>
          </details>
          <button type="submit" className="account-button account-primary" disabled={busy}>
            {busy ? "Creating plan…" : "Create plan for approval"}
          </button>
        </form>
      )}

      <div className="grid lg:grid-cols-[260px_minmax(0,1fr)] gap-3 items-start">
        <div className="border border-dune-200 bg-white p-2">
          <h3 className="text-xs uppercase tracking-wide text-dune-600 font-semibold p-1">Tasks</h3>
          {!tasks.length && <p className="text-sm p-2 text-dune-600">No research tasks yet.</p>}
          <ul className="space-y-1">
            {tasks.map((task) => (
              <li key={task.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(task.id)}
                  className={`w-full text-left p-2 border text-sm ${
                    task.id === selectedId ? "border-islam-400 bg-islam-50" : "border-transparent hover:border-dune-300"
                  }`}
                >
                  <span className="block font-medium">{shortExcerpt(task.question, 70)}</span>
                  <span className="block text-xs text-dune-600"><Status value={task.status} /> {formatDate(task.created_at)}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
        <div className="border border-dune-200 bg-white p-4 min-w-0">
          {detail ? (
            <TaskDetail
              workspace={workspace}
              task={detail}
              isOwner={isOwner}
              onTaskChanged={handleTaskChanged}
              onError={onError}
              onReportCreated={onReportCreated}
            />
          ) : (
            <p className="text-sm text-dune-600">Select a task to inspect its plan, steps and result.</p>
          )}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Sources                                                             */
/* ------------------------------------------------------------------ */

function SourcesPanel({ workspace, sources, refresh, onError }) {
  const [form, setForm] = useState({
    kind: "quran", label: "", reference: "", snippet: "", source_key: "",
  });
  const [busy, setBusy] = useState(false);

  async function add(event) {
    event.preventDefault();
    setBusy(true);
    try {
      await apiRequest(`/research/workspaces/${workspace.id}/sources/`, {
        method: "POST",
        body: {
          kind: form.kind,
          label: form.label || form.reference || "Attached source",
          reference: form.reference,
          source_key: form.source_key,
          snippet: form.snippet,
          provenance: "user",
        },
      });
      setForm({ ...form, label: "", reference: "", snippet: "", source_key: "" });
      await refresh();
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(id) {
    try {
      await apiRequest(`/research/workspaces/${workspace.id}/sources/${id}/`, { method: "DELETE" });
      await refresh();
    } catch (err) {
      onError(err.message);
    }
  }

  return (
    <div className="space-y-3">
      <Section title="Attach a source">
        <form onSubmit={add} className="grid md:grid-cols-4 gap-2 text-sm">
          <label className="font-semibold">
            Kind
            <select
              value={form.kind} onChange={(event) => setForm({ ...form, kind: event.target.value })}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
            >
              {["quran", "hadith", "tafsir", "dictionary", "external", "note"].map((kind) => (
                <option key={kind} value={kind}>{kind}</option>
              ))}
            </select>
          </label>
          <label className="font-semibold">
            Label
            <input
              value={form.label} onChange={(event) => setForm({ ...form, label: event.target.value })}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              placeholder="e.g. Quran 2:153"
            />
          </label>
          <label className="font-semibold">
            Reference
            <input
              value={form.reference} onChange={(event) => setForm({ ...form, reference: event.target.value })}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              placeholder="Q 2:153 or URL"
            />
          </label>
          <label className="font-semibold">
            Canonical key
            <input
              value={form.source_key} onChange={(event) => setForm({ ...form, source_key: event.target.value })}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              placeholder="quran:2:153 (optional)"
            />
          </label>
          <label className="font-semibold md:col-span-3">
            Excerpt
            <textarea
              rows={2} value={form.snippet}
              onChange={(event) => setForm({ ...form, snippet: event.target.value })}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <div className="flex items-end">
            <button type="submit" className="account-button account-primary" disabled={busy}>
              {busy ? "Adding…" : "Attach source"}
            </button>
          </div>
        </form>
        <p className="text-xs text-dune-600">
          Attached sources are user-supplied excerpts. They are labelled as such and never modify canonical text.
        </p>
      </Section>

      <Section title={`${t("sourcesLabel", "Sources")} (${sources.length})`}>
        {!sources.length && <p className="text-sm text-dune-600">No sources attached yet. Running a research task attaches retrieved passages automatically.</p>}
        <ul className="space-y-2">
          {sources.map((source) => (
            <li key={source.id} className="border border-dune-200 p-3 text-sm">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <span className="inline-block px-1.5 py-0.5 border border-dune-300 bg-dune-100 text-xs uppercase">{source.kind}</span>
                  <strong className="ml-2">{source.label}</strong>
                  {source.reference && <span className="ml-2 text-dune-600">{source.reference}</span>}
                </div>
                <button type="button" className="account-button" onClick={() => remove(source.id)}>Remove</button>
              </div>
              {source.snippet && (
                <p className="mt-2 text-dune-700 whitespace-pre-wrap break-words" dir="auto">
                  {shortExcerpt(source.snippet, 500)}
                </p>
              )}
              <p className="mt-1 text-xs text-dune-500">Provenance: {source.provenance}</p>
            </li>
          ))}
        </ul>
      </Section>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Notes                                                               */
/* ------------------------------------------------------------------ */

function NotesPanel({ workspace, notes, refresh, onError }) {
  const [form, setForm] = useState({ note: "", quote: "", source_key: "", tags: "" });
  const [busy, setBusy] = useState(false);

  async function add(event) {
    event.preventDefault();
    setBusy(true);
    try {
      await apiRequest(`/research/workspaces/${workspace.id}/notes/`, {
        method: "POST",
        body: {
          note: form.note,
          quote: form.quote,
          source_key: form.source_key,
          tags: form.tags.split(",").map((tag) => tag.trim()).filter(Boolean),
        },
      });
      setForm({ note: "", quote: "", source_key: "", tags: "" });
      await refresh();
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function toggleResolved(note) {
    try {
      await apiRequest(`/research/workspaces/${workspace.id}/notes/${note.id}/`, {
        method: "PATCH", body: { resolved: !note.resolved },
      });
      await refresh();
    } catch (err) {
      onError(err.message);
    }
  }

  async function remove(note) {
    try {
      await apiRequest(`/research/workspaces/${workspace.id}/notes/${note.id}/`, { method: "DELETE" });
      await refresh();
    } catch (err) {
      onError(err.message);
    }
  }

  return (
    <div className="space-y-3">
      <Section title="Add an annotation">
        <form onSubmit={add} className="space-y-2 text-sm">
          <label className="block font-semibold">
            {t("note", "Note")}
            <textarea
              required rows={3} value={form.note}
              onChange={(event) => setForm({ ...form, note: event.target.value })}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <div className="grid md:grid-cols-3 gap-2">
            <label className="font-semibold">
              Highlight/quote
              <input
                value={form.quote} onChange={(event) => setForm({ ...form, quote: event.target.value })}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              />
            </label>
            <label className="font-semibold">
              Linked source key
              <input
                value={form.source_key} onChange={(event) => setForm({ ...form, source_key: event.target.value })}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
                placeholder="quran:2:153"
              />
            </label>
            <label className="font-semibold">
              Tags (comma separated)
              <input
                value={form.tags} onChange={(event) => setForm({ ...form, tags: event.target.value })}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              />
            </label>
          </div>
          <button type="submit" className="account-button account-primary" disabled={busy}>
            {busy ? "Saving…" : "Add note"}
          </button>
        </form>
      </Section>

      <Section title={`Notes (${notes.length})`}>
        {!notes.length && <p className="text-sm text-dune-600">No annotations yet.</p>}
        <ul className="space-y-2">
          {notes.map((note) => (
            <li key={note.id} className={`border p-3 text-sm ${note.resolved ? "border-islam-300 bg-islam-50" : "border-dune-200"}`}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <p className="whitespace-pre-wrap break-words flex-1">{note.note}</p>
                <div className="flex gap-1">
                  <button type="button" className="account-button" onClick={() => toggleResolved(note)}>
                    {note.resolved ? "Reopen" : "Mark resolved"}
                  </button>
                  <button type="button" className="account-button" onClick={() => remove(note)}>Delete</button>
                </div>
              </div>
              {note.quote && <blockquote className="mt-2 border-l-4 border-gold-400 pl-2 text-dune-700" dir="auto">{note.quote}</blockquote>}
              {note.source_key && <p className="mt-1 text-xs text-dune-500">Linked: {note.source_key}</p>}
              {note.tags?.length > 0 && (
                <p className="mt-1 text-xs text-dune-500">
                  {note.tags.map((tag) => <span key={tag} className="inline-block border border-dune-300 px-1 mr-1">{tag}</span>)}
                </p>
              )}
            </li>
          ))}
        </ul>
      </Section>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Reports                                                             */
/* ------------------------------------------------------------------ */

function ReportsPanel({ workspace, reports, refresh, initialReportId, onError }) {
  const [selectedId, setSelectedId] = useState(initialReportId || reports[0]?.id || null);
  const [report, setReport] = useState(null);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (initialReportId) setSelectedId(initialReportId);
  }, [initialReportId]);

  useEffect(() => {
    if (!selectedId) { setReport(null); return; }
    let active = true;
    apiRequest(`/research/reports/${workspace.id}/${selectedId}/`).then(
      (data) => {
        if (!active) return;
        setReport(data);
        setTitle(data.title);
        setContent(data.content_md);
      },
      (err) => { if (active) onError(err.message); },
    );
    return () => { active = false; };
  }, [selectedId, workspace.id, onError]);

  async function save() {
    setBusy(true);
    try {
      const updated = await apiRequest(`/research/reports/${workspace.id}/${selectedId}/`, {
        method: "PATCH", body: { title, content_md: content },
      });
      setReport(updated);
      setEditing(false);
      await refresh();
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!reports.length) {
    return (
      <Section title="Reports">
        <p className="text-sm text-dune-600">
          Complete a research task to generate a report. Reports include retrieved sources, evidence limitations
          and export metadata.
        </p>
      </Section>
    );
  }

  return (
    <div className="grid lg:grid-cols-[240px_minmax(0,1fr)] gap-3 items-start">
      <div className="border border-dune-200 bg-white p-2">
        <h3 className="text-xs uppercase tracking-wide text-dune-600 font-semibold p-1">Reports</h3>
        <ul className="space-y-1">
          {reports.map((item) => (
            <li key={item.id}>
              <button
                type="button" onClick={() => setSelectedId(item.id)}
                className={`w-full text-left p-2 border text-sm ${
                  item.id === selectedId ? "border-islam-400 bg-islam-50" : "border-transparent hover:border-dune-300"
                }`}
              >
                <span className="block font-medium">{item.title}</span>
                <span className="block text-xs text-dune-600">
                  {formatDate(item.generated_at)}{item.edited ? " · edited" : ""}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div className="border border-dune-200 bg-white p-4 min-w-0">
        {report ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" className="account-button" onClick={() => setEditing((value) => !value)}>
                {editing ? "Cancel editing" : "Edit report"}
              </button>
              <span className="text-xs text-dune-600">Export:</span>
              {["md", "docx", "pdf"].map((format) => (
                <a
                  key={format} className="account-button inline-block"
                  href={reportExportHref(workspace.id, report.id, format)}
                >
                  {format.toUpperCase()}
                </a>
              ))}
            </div>
            {editing ? (
              <div className="space-y-2">
                <input
                  value={title} onChange={(event) => setTitle(event.target.value)}
                  className="w-full border border-dune-300 bg-white px-3 py-2 font-semibold"
                />
                <textarea
                  rows={24} value={content} onChange={(event) => setContent(event.target.value)}
                  className="w-full border border-dune-300 bg-white px-3 py-2 font-mono text-sm"
                />
                <button type="button" className="account-button account-primary" onClick={save} disabled={busy}>
                  {busy ? "Saving…" : "Save report"}
                </button>
              </div>
            ) : (
              <>
                <h2 className="text-xl font-bold">{report.title}</h2>
                <p className="text-xs text-dune-600">
                  Generated {formatDate(report.generated_at)}{report.edited ? " · user-edited after generation" : ""}
                </p>
                <Markdown text={report.content_md} />
              </>
            )}
          </div>
        ) : <p className="text-sm text-dune-600">Select a report.</p>}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Comparison                                                          */
/* ------------------------------------------------------------------ */

function ComparePanel({ workspace, onError }) {
  const [question, setQuestion] = useState(workspace.question || "");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  async function compare(event) {
    event.preventDefault();
    setBusy(true);
    try {
      const data = await apiRequest(`/research/workspaces/${workspace.id}/comparison/`, {
        method: "POST", body: { question, max_sources: 16 },
      });
      setResult(data);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      <Section title="Compare documented passages">
        <form onSubmit={compare} className="flex flex-wrap gap-2 text-sm">
          <input
            required minLength={5} value={question} onChange={(event) => setQuestion(event.target.value)}
            className="flex-1 min-w-[240px] border border-dune-300 bg-white px-3 py-2"
            placeholder="Question or issue"
          />
          <button type="submit" className="account-button account-primary" disabled={busy}>
            {busy ? "Retrieving…" : "Retrieve and group"}
          </button>
        </form>
        <p className="text-xs text-dune-600">
          Passages are grouped by source. This is not a determination of scholarly positions, majority views or
          consensus. Where the corpus lacks a scholarly discussion, the response says so.
        </p>
      </Section>

      {result && (
        <Section title={`Retrieved groups (${result.evidence_count} passages)`}>
          <p className="text-sm text-dune-700">{result.note}</p>
          <p className="text-xs text-dune-600">{result.corpus_note}</p>
          <div className="space-y-3">
            {result.groups.map((group) => (
              <div key={group.source} className="border border-dune-200 p-3">
                <h4 className="font-semibold">{group.source} <span className="text-xs text-dune-500">({group.provenance.replace(/_/g, " ")})</span></h4>
                <ul className="space-y-2 mt-2">
                  {group.passages.map((passage) => (
                    <li key={passage.reference} className="text-sm">
                      <strong className="text-islam-800">{passage.reference}</strong>
                      {passage.text_ar && (
                        <p className="arabic text-lg mt-1" dir="rtl">{passage.text_ar}</p>
                      )}
                      {passage.text_en && <p className="text-dune-700">{passage.text_en}</p>}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </Section>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Workspace shell                                                     */
/* ------------------------------------------------------------------ */

export default function WorkspaceView({ workspaceId, user, onChanged, onDeleted }) {
  const [workspace, setWorkspace] = useState(null);
  const [tab, setTab] = useState("tasks");
  const [tasks, setTasks] = useState([]);
  const [sources, setSources] = useState([]);
  const [notes, setNotes] = useState([]);
  const [reports, setReports] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [editForm, setEditForm] = useState({ title: "", description: "", question: "" });
  const [shareEmail, setShareEmail] = useState("");
  const [initialReportId, setInitialReportId] = useState(null);

  const refreshTasks = useCallback(async () => {
    const data = await apiRequest(`/research/workspaces/${workspaceId}/tasks/`);
    setTasks(data.results || []);
  }, [workspaceId]);

  const refreshSources = useCallback(async () => {
    const data = await apiRequest(`/research/workspaces/${workspaceId}/sources/?page_size=100`);
    setSources(data.results || []);
  }, [workspaceId]);

  const refreshNotes = useCallback(async () => {
    const data = await apiRequest(`/research/workspaces/${workspaceId}/notes/?page_size=100`);
    setNotes(data.results || []);
  }, [workspaceId]);

  const refreshReports = useCallback(async () => {
    const data = await apiRequest(`/research/workspaces/${workspaceId}/reports/`);
    setReports(data.results || []);
  }, [workspaceId]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [workspaceData] = await Promise.all([
        apiRequest(`/research/workspaces/${workspaceId}/`),
        refreshTasks(), refreshSources(), refreshNotes(), refreshReports(),
      ]);
      setWorkspace(workspaceData);
      setEditForm({
        title: workspaceData.title,
        description: workspaceData.description || "",
        question: workspaceData.question || "",
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [workspaceId, refreshTasks, refreshSources, refreshNotes, refreshReports]);

  useEffect(() => { loadAll(); }, [loadAll]);
  useEffect(() => { setInitialReportId(null); setTab("tasks"); }, [workspaceId]);

  const isOwner = workspace && workspace.owner?.id === user.id;

  async function saveWorkspace(event) {
    event.preventDefault();
    setError("");
    try {
      const updated = await apiRequest(`/research/workspaces/${workspaceId}/`, {
        method: "PATCH", body: editForm,
      });
      setWorkspace(updated);
      setNotice("Workspace details saved.");
      onChanged?.();
    } catch (err) {
      setError(err.message);
    }
  }

  async function share(action) {
    setError("");
    try {
      const updated = await apiRequest(`/research/workspaces/${workspaceId}/share/`, {
        method: "POST", body: { email: shareEmail, action },
      });
      setWorkspace(updated);
      setShareEmail("");
      setNotice(action === "add" ? "Workspace shared." : "Access removed.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function togglePublish() {
    setError("");
    try {
      const updated = await apiRequest(`/research/workspaces/${workspaceId}/publish/`, {
        method: "POST", body: { published: workspace.visibility !== "public" },
      });
      setWorkspace(updated);
      setNotice(updated.visibility === "public" ? "Workspace published." : "Workspace unpublished.");
      onChanged?.();
    } catch (err) {
      setError(err.message);
    }
  }

  async function deleteWorkspace() {
    if (!window.confirm("Delete this workspace, its tasks, notes and reports? This cannot be undone.")) return;
    try {
      await apiRequest(`/research/workspaces/${workspaceId}/`, { method: "DELETE" });
      onDeleted?.();
    } catch (err) {
      setError(err.message);
    }
  }

  function handleReportCreated(report) {
    setInitialReportId(report.id);
    refreshReports();
    setTab("reports");
  }

  const TABS = [
    ["tasks", "Tasks"],
    ["sources", `${t("sourcesLabel", "Sources")} (${sources.length})`],
    ["notes", `Notes (${notes.length})`],
    ["reports", `Reports (${reports.length})`],
    ["compare", "Compare"],
  ];

  if (loading && !workspace) return <p role="status" className="text-sm">Loading workspace…</p>;
  if (!workspace) return <Notice kind="error">{error || "Workspace not found."}</Notice>;

  return (
    <section className="space-y-3 min-w-0">
      <header className="border border-dune-200 bg-white p-4 space-y-2">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-xl font-bold break-words">{workspace.title}</h2>
            <p className="text-xs text-dune-600">
              {workspace.visibility} · owner {workspace.owner.name} · {formatDate(workspace.updated_at)}
            </p>
          </div>
          {isOwner && (
            <div className="flex flex-wrap gap-1">
              <button type="button" className="account-button" onClick={() => setSettingsOpen((value) => !value)}>
                {settingsOpen ? "Close settings" : "Settings"}
              </button>
              <button type="button" className="account-button" onClick={togglePublish}>
                {workspace.visibility === "public" ? "Unpublish" : "Publish"}
              </button>
            </div>
          )}
        </div>
        {workspace.description && <p className="text-sm text-dune-700">{workspace.description}</p>}
        {workspace.question && <p className="text-sm"><strong>Question:</strong> {workspace.question}</p>}
        {workspace.shared_with?.length > 0 && (
          <p className="text-xs text-dune-600">
            Shared with: {workspace.shared_with.map((person) => person.name).join(", ")}
          </p>
        )}
        <Notice kind="error">{error}</Notice>
        <Notice kind="success">{notice}</Notice>

        {settingsOpen && isOwner && (
          <div className="border-t border-dune-200 pt-3 space-y-4">
            <form onSubmit={saveWorkspace} className="space-y-2 text-sm">
              <label className="block font-semibold">
                {t("researchTitleField", "Title")}
                <input
                  required value={editForm.title}
                  onChange={(event) => setEditForm({ ...editForm, title: event.target.value })}
                  className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
                />
              </label>
              <label className="block font-semibold">
                {t("researchQuestion", "Research question")}
                <input
                  value={editForm.question}
                  onChange={(event) => setEditForm({ ...editForm, question: event.target.value })}
                  className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
                />
              </label>
              <label className="block font-semibold">
                {t("researchDescriptionField", "Description")}
                <textarea
                  rows={2} value={editForm.description}
                  onChange={(event) => setEditForm({ ...editForm, description: event.target.value })}
                  className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
                />
              </label>
              <button type="submit" className="account-button account-primary">Save details</button>
            </form>
            <div className="text-sm space-y-2">
              <h3 className="font-semibold">Share with an account</h3>
              <div className="flex flex-wrap gap-2">
                <input
                  type="email" value={shareEmail} onChange={(event) => setShareEmail(event.target.value)}
                  placeholder="collaborator@example.com"
                  className="flex-1 min-w-[220px] border border-dune-300 bg-white px-2 py-2"
                />
                <button type="button" className="account-button" disabled={!shareEmail} onClick={() => share("add")}>Add</button>
                <button type="button" className="account-button" disabled={!shareEmail} onClick={() => share("remove")}>Remove</button>
              </div>
              <p className="text-xs text-dune-600">
                Shared users can read the workspace, its sources and reports, and can add annotations. Only the
                owner can run tasks, edit details or publish.
              </p>
            </div>
            <button type="button" className="account-button" style={{ borderColor: "#dc2626", color: "#991b1b" }} onClick={deleteWorkspace}>
              Delete workspace
            </button>
          </div>
        )}
      </header>

      <nav className="flex flex-wrap gap-1" aria-label="Workspace sections">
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

      {tab === "tasks" && (
        <TasksPanel
          workspace={workspace} tasks={tasks} refresh={refreshTasks} setTasks={setTasks}
          isOwner={isOwner} onError={setError} onReportCreated={handleReportCreated}
        />
      )}
      {tab === "sources" && (
        <SourcesPanel workspace={workspace} sources={sources} refresh={refreshSources} onError={setError} />
      )}
      {tab === "notes" && (
        <NotesPanel workspace={workspace} notes={notes} refresh={refreshNotes} onError={setError} />
      )}
      {tab === "reports" && (
        <ReportsPanel
          workspace={workspace} reports={reports} refresh={refreshReports}
          initialReportId={initialReportId} onError={setError}
        />
      )}
      {tab === "compare" && <ComparePanel workspace={workspace} onError={setError} />}
    </section>
  );
}