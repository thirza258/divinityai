import { useState, useRef, useEffect, useCallback } from "react";
import { API_BASE, apiRequest } from "./api";
import AccountDialog from "./AccountDialog";
import HistoryPanel from "./HistoryPanel";
import MemoryDialog from "./MemoryDialog";
import LanguageSelect from "./shared/LanguageSelect";
import { t } from "./shared/i18n";

const APP_TITLE = import.meta.env.VITE_APP_TITLE || "DivinityAI";
const APP_SUBTITLE = import.meta.env.VITE_APP_SUBTITLE || "Quran & Hadith QA";

/* Abort queries that hang so the chat never gets stuck loading forever */
const QUERY_TIMEOUT_MS = 150_000;

/* ------------------------------------------------------------------ */
/* SVG decorative elements                                            */
/* ------------------------------------------------------------------ */

function Star() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" className="text-gold-500">
      <path d="M12 2l2.4 7.2h7.6l-6 4.8 2.4 7.2-6-4.8-6 4.8 2.4-7.2-6-4.8h7.6z" />
    </svg>
  );
}

function Crescent() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" className="text-gold-500">
      <path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c1.5 0 3-.3 4.3-.9-2.5-1.5-4.3-4.3-4.3-7.6s1.8-6.1 4.3-7.6C15 2.3 13.5 2 12 2z" />
    </svg>
  );
}

function Bismillah() {
  return (
    <span className="arabic text-2xl text-gold-500 select-none">
      ﷽
    </span>
  );
}

/* ------------------------------------------------------------------ */
/* Citation helper                                                     */
/* ------------------------------------------------------------------ */

function formatCitations(text) {
  const parts = text.split(/(\[Q\s+\d+:\d+\]|\[C\s+[^\]]+\])/g);
  return parts.map((part, i) => {
    if (part.match(/^\[(Q|C)\s/)) {
      return (
        <span
          key={i}
          className="inline-block bg-gold-100 text-gold-800 px-1.5 py-0.5 rounded text-xs font-semibold mx-0.5 border border-gold-300"
        >
          {part}
        </span>
      );
    }
    return <span key={i}>{part}</span>;
  });
}

// The model writes **bold** markdown; render it instead of showing asterisks.
// Odd split indices are the captured bold contents.
function formatMessage(text) {
  return text.split(/\*\*([^*\n]+?)\*\*/g).map((part, i) =>
    i % 2 === 1
      ? <strong key={i}>{formatCitations(part)}</strong>
      : <span key={i}>{formatCitations(part)}</span>
  );
}

/* ------------------------------------------------------------------ */
/* Verification panel                                                  */
/* ------------------------------------------------------------------ */

/* Built per render so t() sees the loaded locale */
const claimStatus = () => ({
  supported: [t("verificationSupported", "Supported by cited passage"), "bg-islam-50 text-islam-800 border-islam-300"],
  partially_supported: [t("verificationPartiallySupported", "Partially supported"), "bg-gold-50 text-gold-800 border-gold-300"],
  unsupported: [t("verificationUnsupported", "Not supported by retrieved passages"), "bg-red-50 text-red-800 border-red-300"],
  contradicted: [t("verificationContradicted", "Contradicted by a retrieved passage"), "bg-red-50 text-red-800 border-red-300"],
  interpretation: [t("verificationInterpretation", "Interpretation"), "bg-dune-100 text-dune-700 border-dune-300"],
  requires_scholarly_review: [t("verificationRequiresScholar", "Needs scholarly review"), "bg-gold-50 text-gold-800 border-gold-300"],
});

const differenceKind = () => ({
  genuine_disagreement: t("differenceGenuine", "The passages state different things on this point"),
  complementary: t("differenceComplementary", "The passages explain different aspects"),
  context_difference: t("differenceContext", "The passages address different situations"),
});

function Verification({ verification }) {
  const CLAIM_STATUS = claimStatus();
  const DIFFERENCE_KIND = differenceKind();
  const VERIFICATION_NOTE = t("verificationNote", "This is an automated check of the answer against the retrieved passages only. It is not a certification of religious correctness.");
  const claims = verification.claims || [];
  const groups = verification.contradictions || [];
  const counts = Object.entries(verification.summary || {}).filter(([status, count]) => count > 0 && CLAIM_STATUS[status]);
  const removed = claims.some((claim) => claim.status === "unsupported" || claim.status === "contradicted");
  return (
    <>
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer text-dune-500 font-semibold tracking-wide hover:text-dune-700">
          Verification ({verification.checked ? `${claims.length} ${claims.length === 1 ? "claim" : "claims"} checked` : "not completed"})
        </summary>
        <div className="mt-2 space-y-2">
          <p className="text-dune-500 italic">{VERIFICATION_NOTE}</p>
          {!verification.checked && <p className="text-dune-600">{t("verificationUnchecked", "The claims in this answer could not be checked automatically.")}</p>}
          {removed && <p className="text-dune-600">{t("verificationRemoved", "Claims marked not supported or contradicted were removed from the answer.")}</p>}
          {counts.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {counts.map(([status, count]) => (
                <span key={status} className={`px-1.5 py-0.5 border ${CLAIM_STATUS[status][1]}`}>
                  {CLAIM_STATUS[status][0]}: {count}
                </span>
              ))}
            </div>
          )}
          {claims.length > 0 && (
            <ul className="space-y-2 max-h-48 overflow-y-auto">
              {claims.map((claim, j) => (
                <li key={j} className="bg-dune-100 p-2 border border-dune-200">
                  <span className={`inline-block px-1.5 py-0.5 border font-semibold ${CLAIM_STATUS[claim.status]?.[1] || ""}`}>
                    {CLAIM_STATUS[claim.status]?.[0] || claim.status}
                  </span>
                  <div className="text-dune-700 mt-1">{formatMessage(claim.text)}</div>
                  {claim.reason && <div className="text-dune-500 mt-1">{claim.reason}</div>}
                </li>
              ))}
            </ul>
          )}
        </div>
      </details>

      {groups.length > 0 && (
        <details className="mt-2 text-xs">
          <summary className="cursor-pointer text-dune-500 font-semibold tracking-wide hover:text-dune-700">
            {t("retrievedDiffer", "Retrieved passages differ ({count})", { count: groups.length })}
          </summary>
          <div className="mt-2 space-y-2">
            <p className="text-dune-500 italic">
              {t("retrievedPassagesInfo", "These passages are listed as retrieved. This check does not decide between them. For guidance, consult a qualified scholar.")}
            </p>
            {groups.map((group) => (
              <div key={group.group_id} className="bg-dune-100 p-2 border border-dune-200">
                <div className="text-gold-700 font-semibold">{group.sources.join(" · ")}</div>
                {DIFFERENCE_KIND[group.kind] && <div className="text-dune-500">{DIFFERENCE_KIND[group.kind]}</div>}
                <div className="text-dune-700 mt-1">{group.summary}</div>
                {group.notes && <div className="text-dune-500 mt-1">{group.notes}</div>}
              </div>
            ))}
          </div>
        </details>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ */
/* App                                                                 */
/* ------------------------------------------------------------------ */

export default function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [language, setLanguage] = useState("en");
  const [health, setHealth] = useState(null);
  const [user, setUser] = useState(null);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [accountMode, setAccountMode] = useState(null);
  const [memoryOpen, setMemoryOpen] = useState(false);
  const [conversation, setConversation] = useState(null);
  const [historyRevision, setHistoryRevision] = useState(0);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyVisible, setHistoryVisible] = useState(false);
  const [accountBusy, setAccountBusy] = useState(false);
  const [accountError, setAccountError] = useState("");
  const [sessionRetry, setSessionRetry] = useState(0);
  const chatEnd = useRef(null);
  const queryController = useRef(null);
  const navigation = useRef(0);
  const userId = useRef(null);

  const updateAccount = useCallback((nextUser) => {
    if (userId.current !== (nextUser?.id ?? null)) {
      navigation.current += 1;
      queryController.current?.abort();
      setLoading(false);
      setHistoryLoading(false);
      setHistoryVisible(false);
      setMessages([]);
      setInput("");
      setConversation(null);
      setLanguage("en");
      setMemoryOpen(false);
      setAccountMode(null);
    }
    userId.current = nextUser?.id ?? null;
    setUser(nextUser);
    setAccountError("");
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const refreshSession = async () => {
      try {
        const data = await apiRequest("/auth/session", { signal: controller.signal });
        if (!controller.signal.aborted) updateAccount(data.user || null);
      } catch (err) {
        if (!controller.signal.aborted) setAccountError(`Could not load your account. ${err.message}`);
      } finally {
        if (!controller.signal.aborted) setSessionLoading(false);
      }
    };
    refreshSession();
    window.addEventListener("focus", refreshSession);
    return () => { controller.abort(); window.removeEventListener("focus", refreshSession); };
  }, [updateAccount, sessionRetry]);

  useEffect(() => () => queryController.current?.abort(), []);

  function newChat() {
    navigation.current += 1;
    setConversation(null);
    setMessages([]);
    setInput("");
  }

  async function openConversation(id) {
    const version = ++navigation.current;
    setHistoryLoading(true);
    setAccountError("");
    try {
      const data = await apiRequest(`/conversations/${id}`);
      if (version !== navigation.current) return;
      setConversation(data);
      setHistoryVisible(false);
      setLanguage(data.language);
      setInput("");
      setMessages(data.messages.map((message) => ({
        ...message.response, role: message.role, content: message.content,
        meta: message.response?.pipeline_meta || {},
      })));
    } catch (err) {
      if (version === navigation.current) setAccountError(err.message);
    } finally {
      if (version === navigation.current) setHistoryLoading(false);
    }
  }

  async function signOut() {
    setAccountBusy(true);
    try {
      await apiRequest("/auth/logout", { method: "POST" });
      updateAccount(null);
    } catch (err) { setAccountError(err.message); }
    finally { setAccountBusy(false); }
  }

  const scrollToBottom = useCallback(() => {
    chatEnd.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    if (messages.length > 0) scrollToBottom();
  }, [messages, scrollToBottom]);

  /* Poll health every 10 seconds */
  useEffect(() => {
    let mounted = true;

    const checkHealth = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/v1/health`);
        const data = await res.json();
        if (mounted) setHealth({ ...data, _fetchError: false });
      } catch {
        if (mounted) setHealth((prev) => ({ ...prev, status: "error", _fetchError: true }));
      }
    };

    checkHealth(); // immediate first check
    const interval = setInterval(checkHealth, 10000);
    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, []);

  const sendQuery = async (e) => {
    e.preventDefault();
    const query = input.trim();
    if (!query || loading || historyLoading || sessionLoading || accountBusy) return;

    const userMsg = { role: "user", content: query };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    const controller = new AbortController();
    queryController.current = controller;
    const version = navigation.current;

    try {
      const data = await apiRequest("/query", {
        method: "POST",
        body: {
          query, language, max_sources: 5,
          ...(user ? { save_history: true, conversation_id: conversation?.id || null } : {}),
        },
        signal: controller.signal,
        timeoutMs: QUERY_TIMEOUT_MS,
      });
      if (version !== navigation.current) return;
      if (data.conversation) {
        setConversation(data.conversation);
        setHistoryRevision((value) => value + 1);
      }

      const answer = typeof data.answer === "string" ? data.answer : "";
      const botMsg = {
        role: "assistant",
        content: answer || "Sorry — no answer was received. Please try again.",
        error: Boolean(data.error) || !answer,
        sources: data.sources || [],
        citations: data.citations || [],
        intent: data.intent || "general",
        safety: data.safety || {},
        verification: data.verification,
        meta: data.pipeline_meta || {},
      };
      setMessages((prev) => [...prev, botMsg]);
    } catch (err) {
      if (version !== navigation.current) return;
      if (err.status === 403) {
        setSessionRetry((value) => value + 1);
        setAccountError("Your session may have expired. Sign in again to continue saving chats.");
      }
      const detail =
        err.name === "AbortError" || err.name === "TimeoutError"
          ? "the request took too long and was cancelled. Please try again."
          : err.message || "please try again.";
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `Sorry, something went wrong: ${detail}`,
          error: true,
          unsaved: Boolean(user),
        },
      ]);
    } finally {
      if (version === navigation.current) setLoading(false);
    }
  };

  const controlsDisabled = loading || historyLoading || sessionLoading || accountBusy;

  return (
    <div className="min-h-screen flex flex-col bg-dune-100">
      {/* ============================================================ */}
      {/* TOP BANNER — Ornate 2000s religious style                     */}
      {/* ============================================================ */}
      <header className="banner-pattern text-white relative overflow-hidden">
        {/* Decorative border */}
        <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-transparent via-gold-500 to-transparent" />
        <div className="absolute inset-x-0 bottom-0 h-1 bg-gradient-to-r from-transparent via-gold-500 to-transparent" />

        <div className="max-w-4xl mx-auto px-4 py-6 text-center relative z-10">
          {/* Top row: stars */}
          <div className="flex items-center justify-center gap-4 mb-2">
            <Star />
            <Crescent />
            <span className="text-gold-300 text-sm tracking-[0.3em] font-semibold">
              بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ
            </span>
            <Crescent />
            <Star />
          </div>

          {/* Title */}
          <h1 className="text-4xl md:text-5xl font-bold tracking-wide mb-1 font-[Georgia] drop-shadow-lg">
            <a href="/" className="hover:text-gold-300 transition-colors">
              {APP_TITLE}
            </a>
          </h1>
          <p className="text-gold-300 text-sm tracking-[0.15em] font-[Georgia]">
            {t("appSubtitle", APP_SUBTITLE)}
          </p>

          {/* Bottom row: Bismillah */}
          <div className="mt-3">
            <Bismillah />
          </div>
        </div>

        {/* Decorative side banners */}
        <div className="absolute left-0 top-0 bottom-0 w-2 bg-gradient-to-b from-gold-500/20 via-gold-500/40 to-gold-500/20" />
        <div className="absolute right-0 top-0 bottom-0 w-2 bg-gradient-to-b from-gold-500/20 via-gold-500/40 to-gold-500/20" />
      </header>

      {/* ============================================================ */}
      {/* SUB-BANNER — Info bar                                         */}
      {/* ============================================================ */}
      <div className="bg-gradient-to-r from-islam-700 via-islam-600 to-islam-700 text-gold-100 px-4 py-2 text-center text-xs tracking-wide border-y border-gold-600/50">
        <div className="max-w-4xl mx-auto flex items-center justify-center gap-6 flex-wrap">
          <span className="flex items-center gap-1">
            <Star /> {t("sources", "Sources: Quran & Authentic Hadith")}
          </span>
          <span className="hidden sm:inline">•</span>
          <a href="/library.html#/quran" className="underline underline-offset-4 hover:text-white">Browse Quran &amp; Hadith</a>
          <span className="hidden sm:inline">•</span>
          <a href="/research.html" className="underline underline-offset-4 hover:text-white">{t("navResearch", "Research")}</a>
          <span className="hidden sm:inline">•</span>
          <a href="/learn.html" className="underline underline-offset-4 hover:text-white">{t("navLearn", "Learn")}</a>
          <span className="hidden sm:inline">•</span>
          <a href="/tools.html" className="underline underline-offset-4 hover:text-white">{t("navTools", "Tools")}</a>
          <span className="hidden sm:inline">•</span>
          <span>{t("notFatwa", "Not a fatwa-issuing system")}</span>
          <span className="hidden sm:inline">•</span>
          <span className="flex items-center gap-1">
            {t("headerAR_EN_ID", "AR / EN / ID")} <Crescent />
          </span>
        </div>
      </div>

      {/* ============================================================ */}
      {/* HEALTH STATUS BAR                                             */}
      {/* ============================================================ */}
      {health && (
        <div className={`px-4 py-1.5 text-center text-xs tracking-wide border-b ${
          health._fetchError || health.status === "error"
            ? "bg-red-50 border-red-300 text-red-800"
            : health.status === "degraded"
              ? "bg-gold-50 border-gold-300 text-gold-800"
              : "bg-islam-50 border-islam-300 text-islam-800"
        }`}>
          <div className="max-w-4xl mx-auto flex items-center justify-center gap-4 flex-wrap">
            {health._fetchError ? (
              <span className="font-semibold">⚠️ Backend unreachable — service may be down</span>
            ) : (
              <>
                {health.checks && Object.entries(health.checks).map(([name, info]) => {
                  const dot = info.status === "ok" ? "●" : info.status === "degraded" ? "●" : "○";
                  const color = info.status === "ok"
                    ? "text-green-600"
                    : info.status === "degraded"
                      ? "text-gold-500"
                      : "text-red-500";
                  const detail = info.latency_ms != null
                    ? `${info.latency_ms}ms`
                    : info.detail || "";
                  return (
                    <span key={name} className="flex items-center gap-1" title={`${name}: ${detail}`}>
                      <span className={`${color} text-base leading-none`}>{dot}</span>
                      <span className="opacity-70">{name}</span>
                    </span>
                  );
                })}
                {health.status === "error" && (
                  <span className="font-semibold text-red-700">⚠️ Some services unavailable</span>
                )}
                {health.status === "degraded" && (
                  <span className="text-gold-700">⚠️ Partial service</span>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* ============================================================ */}
      {/* CHAT AREA                                                     */}
      {/* ============================================================ */}
      <div className="max-w-7xl mx-auto w-full px-4 py-4 flex items-center justify-between gap-3 flex-wrap">
        <button type="button" className="account-button account-primary" disabled={controlsDisabled} onClick={newChat}>{t("newChat", "+ New chat")}</button>
        <div className="flex items-center gap-2 flex-wrap text-sm">
          <LanguageSelect />
          {sessionLoading ? <span role="status">{t("loadingAccount", "Loading account…")}</span> : user ? <>
            <span className="text-dune-700 mr-1">{user.name}</span>
            <button type="button" className="account-button lg:hidden" aria-expanded={historyVisible} aria-controls="chat-history-panel" disabled={controlsDisabled} onClick={() => setHistoryVisible((visible) => !visible)}>{t("history", "History")}</button>
            <button type="button" className="account-button" disabled={controlsDisabled} onClick={() => setMemoryOpen(true)}>{t("memory", "Memory")}</button>
            <button type="button" className="account-button" disabled={controlsDisabled} onClick={() => setAccountMode("profile")}>{t("account", "Account")}</button>
            <button type="button" className="account-button" disabled={controlsDisabled} onClick={signOut}>{accountBusy ? "Signing out…" : t("signOut", "Sign out")}</button>
          </> : <>
            <span className="text-dune-700 mr-1">{t("guestChat", "Guest chat · not saved")}</span>
            <button type="button" className="account-button" disabled={controlsDisabled} onClick={() => setAccountMode("login")}>{t("signIn", "Sign in")}</button>
            <button type="button" className="account-button account-primary" disabled={controlsDisabled} onClick={() => setAccountMode("register")}>{t("createAccount", "Create account")}</button>
          </>}
        </div>
      </div>
      {accountError && <div role="alert" className="account-error mx-4 mb-4">{accountError} <button type="button" className="underline" onClick={() => setSessionRetry((value) => value + 1)}>Refresh account</button></div>}
      <main className="flex-1 max-w-7xl mx-auto w-full px-4 pb-6 grid grid-cols-1 lg:grid-cols-[260px_minmax(0,1fr)] gap-6 items-start">
        <aside id="chat-history-panel" className={`bg-dune-200/40 border border-dune-300 p-4 min-w-0 ${historyVisible ? "" : "hidden lg:block"}`}>
          {user ? <HistoryPanel key={`${user.id}:${historyRevision}`} activeId={conversation?.id} revision={historyRevision} disabled={controlsDisabled}
            onOpen={openConversation}
            onRename={(updated) => setConversation((previous) => previous?.id === updated.id ? updated : previous)}
            onDelete={(id) => { if (conversation?.id === id) newChat(); }}
            onClear={newChat}
          /> : <>
            <h2 className="text-lg font-bold text-islam-800 mb-2">Chat history</h2>
            <p className="text-sm text-dune-700">Sign in to keep your conversations, revisit sources, and continue where you left off.</p>
            <p className="text-xs text-dune-700 mt-3">Guest conversations are temporary. New chats are saved after you sign in.</p>
          </>}
        </aside>
        <div className="min-w-0">
        <div className="flex justify-between items-center gap-2 text-sm text-dune-700 mb-4" aria-live="polite">
          <span className="font-semibold truncate">{historyLoading ? "Opening conversation…" : conversation?.title || "New conversation"}</span>
          {user && <span className="text-xs text-right">{loading ? "Saving after reply…" : messages.some((message) => message.unsaved) ? "Some messages may not be saved" : conversation ? "Saved to your account" : "History is on"}</span>}
        </div>
        {/* Chat container */}
        <div className="flex-1 geometric-border bg-[#fdf8f0] rounded-none overflow-hidden flex flex-col">
          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-4 chat-scroll min-h-[400px] max-h-[60vh]">
            {messages.length === 0 && (
              <div className="flex flex-col items-center justify-center h-full text-center text-dune-500 py-12">
                <div className="mb-4">
                  <Bismillah />
                </div>
                <div className="star-divider mb-4 w-48">
                  <Star />
                </div>
                <p className="text-lg font-[Georgia] text-dune-700 mb-2">
                  Welcome to {APP_TITLE}
                </p>
                <p className="text-sm max-w-md">
                  Ask any question about the Quran or Hadith.
                  Every answer is grounded in authentic sources
                  with verifiable citations.
                </p>
                <div className="mt-6 flex flex-wrap gap-2 justify-center">
                  {[
                    "What does the Quran say about patience?",
                    "Hadith about seeking knowledge",
                    "What is the ruling on zakat?",
                  ].map((q) => (
                    <button
                      key={q}
                      type="button"
                      className="text-xs px-3 py-1.5 bg-dune-200 text-dune-700 border border-dune-300 hover:bg-dune-300 transition-colors"
                      onClick={() => setInput(q)}
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg, i) => (
              <div
                key={i}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[85%] md:max-w-[75%] px-4 py-3 ${
                    msg.role === "user"
                      ? "bg-islam-600 text-white rounded-bl-lg rounded-tl-lg"
                      : msg.error
                        ? "bg-red-50 text-red-800 border border-red-300"
                        : "bg-dune-50 border border-dune-300 text-dune-900"
                  }`}
                >
                  {/* Role label */}
                  <div className="text-xs font-semibold mb-1 opacity-70 tracking-wide">
                    {msg.role === "user" ? "You" : APP_TITLE}
                  </div>

                  {/* Content */}
                  <div className="text-sm leading-relaxed whitespace-pre-wrap">
                    {msg.role === "assistant" && !msg.error
                      ? formatMessage(msg.content)
                      : msg.content}
                  </div>
                  {msg.unsaved && <p className="text-xs mt-2">This exchange may not be saved. Reopen chat history to check before retrying.</p>}

                  {/* Sources */}
                  {msg.sources?.length > 0 && (
                    <details className="mt-3 text-xs">
                      <summary className="cursor-pointer text-dune-500 font-semibold tracking-wide hover:text-dune-700">
                        {t("sourcesLabel", "Sources")} ({msg.sources.length})
                      </summary>
                      <div className="mt-2 space-y-2 max-h-48 overflow-y-auto">
                        {msg.sources.map((s, j) => (
                          <div
                            key={j}
                            className="bg-dune-100 p-2 border border-dune-200"
                          >
                            <div className="text-gold-700 font-semibold">
                              {s.source_tag}{" "}
                              <span className="text-dune-400">
                                ({s.verification_status})
                              </span>
                            </div>
                            {s.text_en && (
                              <div className="text-dune-600 mt-1">
                                {s.text_en.slice(0, 200)}
                                {s.text_en.length > 200 && "…"}
                              </div>
                            )}
                            {s.text_ar && (
                              <div className="arabic text-dune-700 mt-1 text-base">
                                {s.text_ar.slice(0, 200)}
                                {s.text_ar.length > 200 && "…"}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    </details>
                  )}

                  {/* Claim verification (absent on older saved messages) */}
                  {msg.verification && <Verification verification={msg.verification} />}

                  {/* Safety disclaimer */}
                  {msg.safety?.disclaimer && (
                    <div className="mt-2 text-xs bg-gold-50 border border-gold-300 text-gold-800 p-2 italic">
                      {msg.safety.disclaimer}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {/* Loading indicator */}
            {loading && (
              <div className="flex justify-start">
                <div className="bg-dune-50 border border-dune-300 px-4 py-3">
                  <div className="text-xs font-semibold mb-1 opacity-70 tracking-wide">
                    {APP_TITLE}
                  </div>
                  <div className="flex items-center gap-2 text-dune-500 text-sm">
                    <span className="animate-pulse-gold">Searching Quran & Hadith</span>
                    <span className="flex gap-1">
                      <span className="animate-pulse-gold inline-block w-1.5 h-1.5 bg-gold-500 rounded-full" style={{ animationDelay: "0s" }} />
                      <span className="animate-pulse-gold inline-block w-1.5 h-1.5 bg-gold-500 rounded-full" style={{ animationDelay: "0.3s" }} />
                      <span className="animate-pulse-gold inline-block w-1.5 h-1.5 bg-gold-500 rounded-full" style={{ animationDelay: "0.6s" }} />
                    </span>
                  </div>
                </div>
              </div>
            )}

            <div ref={chatEnd} />
          </div>

          {/* ======================================================== */}
          {/* INPUT AREA                                                */}
          {/* ======================================================== */}
          <div className="border-t-2 border-gold-500 bg-gradient-to-r from-islam-800 via-islam-700 to-islam-800 px-4 py-3">
            <form onSubmit={sendQuery} className="flex gap-2 max-w-3xl mx-auto">
              {/* Language selector */}
              <select
                aria-label="Answer language"
                value={language}
                disabled={controlsDisabled}
                onChange={(e) => setLanguage(e.target.value)}
                className="bg-islam-900 text-gold-200 border border-gold-600 px-2 py-2 text-xs font-semibold tracking-wide focus:outline-none focus:border-gold-400"
              >
                <option value="en">EN</option>
                <option value="ar">AR</option>
                <option value="id">ID</option>
              </select>

              {/* Input */}
              <input
                type="text"
                aria-label="Your question"
                maxLength={2000}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask about the Quran or Hadith..."
                className="flex-1 min-w-0 bg-[#fdf8f0] border border-gold-500 px-3 py-2 text-sm text-dune-900 placeholder-dune-400 focus:outline-none focus:ring-2 focus:ring-gold-500 font-[Georgia]"
                disabled={controlsDisabled}
                dir="auto"
              />

              {/* Submit */}
              <button
                type="submit"
                disabled={controlsDisabled || !input.trim()}
                className="bg-gold-500 hover:bg-gold-600 disabled:opacity-50 disabled:cursor-not-allowed text-islam-900 px-3 md:px-6 py-2 text-sm font-bold tracking-wide transition-colors border border-gold-600"
              >
                Ask
              </button>
            </form>
          </div>
        </div>
        </div>
      </main>

      {accountMode && <AccountDialog user={user} initialMode={accountMode} onClose={() => setAccountMode(null)} onAccount={updateAccount} />}
      {memoryOpen && user && <MemoryDialog user={user} onAccount={updateAccount} onClose={() => setMemoryOpen(false)} />}

      {/* ============================================================ */}
      {/* FOOTER — Ornate                                                */}
      {/* ============================================================ */}
      <footer className="banner-pattern text-gold-200 text-center py-4 text-xs tracking-wide border-t-2 border-gold-600/50 relative">
        <div className="absolute inset-x-0 top-0 h-0.5 bg-gradient-to-r from-transparent via-gold-500 to-transparent" />
        <div className="flex items-center justify-center gap-3 mb-1">
          <Star />
          <span className="tracking-[0.2em] font-semibold">
            {APP_TITLE}
          </span>
          <Star />
        </div>
        <p className="text-gold-400/70">
          {t("landingFooterText", "Grounded in the Quran • Authenticated Hadith • Verifiable Citations")}
        </p>
        <p className="text-gold-400/50 mt-1">
          {t("footerDisclaimer", "Not a fatwa-issuing system. For definitive rulings, consult a qualified scholar.")}
        </p>
      </footer>
    </div>
  );
}
