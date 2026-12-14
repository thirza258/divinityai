import { useCallback, useEffect, useRef, useState } from "react";
import { apiRequest } from "../api";
import AccountDialog from "../AccountDialog";
import AppHeader from "../shared/AppHeader";
import { t } from "../shared/i18n";
import { useSession } from "../shared/useSession";

function Notice({ kind = "info", children }) {
  if (!children) return null;
  const style = kind === "error"
    ? "account-error"
    : kind === "success"
      ? "border border-islam-300 bg-islam-50 text-islam-800 p-3 text-sm"
      : "border border-dune-300 bg-dune-50 text-dune-800 p-3 text-sm";
  return <p role={kind === "error" ? "alert" : "status"} className={style}>{children}</p>;
}

function PasswordResetRequest({ onDone }) {
  const [email, setEmail] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = await apiRequest("/auth/password/reset", { method: "POST", body: { email } });
      setStatus(data.detail);
      onDone?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <h2 className="text-lg font-semibold">Reset your password</h2>
      <p className="text-sm text-dune-700">
        Enter the email address on your account. If it exists, we will send a reset link.
      </p>
      <input
        type="email" required value={email} onChange={(event) => setEmail(event.target.value)}
        placeholder="you@example.com" autoComplete="email"
        className="w-full border border-dune-300 bg-white px-3 py-2"
      />
      <Notice kind="error">{error}</Notice>
      <Notice kind="success">{status}</Notice>
      <button type="submit" className="account-button account-primary" disabled={busy}>
        {busy ? "Sending…" : "Send reset link"}
      </button>
    </form>
  );
}

function ResetPassword({ uid, token }) {
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    if (password !== confirm) {
      setError("The two passwords do not match.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await apiRequest("/auth/password/reset/confirm", {
        method: "POST", body: { uid, token, password },
      });
      setDone(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <div className="space-y-3">
        <h2 className="text-lg font-semibold">Password updated</h2>
        <p>You can now sign in with your new password. All old sessions were revoked.</p>
        <a href="/chat.html" className="account-button inline-block">Continue to DivinityAI</a>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <h2 className="text-lg font-semibold">Choose a new password</h2>
      <input
        type="password" required minLength={8} value={password}
        onChange={(event) => setPassword(event.target.value)}
        placeholder="New password" autoComplete="new-password"
        className="w-full border border-dune-300 bg-white px-3 py-2"
      />
      <input
        type="password" required minLength={8} value={confirm}
        onChange={(event) => setConfirm(event.target.value)}
        placeholder="Repeat the new password" autoComplete="new-password"
        className="w-full border border-dune-300 bg-white px-3 py-2"
      />
      <Notice kind="error">{error}</Notice>
      <button type="submit" className="account-button account-primary" disabled={busy}>
        {busy ? "Saving…" : "Set password"}
      </button>
    </form>
  );
}

function SessionList({ onError }) {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiRequest("/auth/sessions");
      setSessions(data.sessions || []);
    } catch (err) {
      onError(err.message);
    } finally {
      setLoading(false);
    }
  }, [onError]);

  useEffect(() => { load(); }, [load]);

  async function revoke(id) {
    setBusy(true);
    setMessage("");
    try {
      await apiRequest(`/auth/sessions/${id}`, { method: "DELETE" });
      setMessage("Session revoked.");
      await load();
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function revokeOthers() {
    setBusy(true);
    try {
      const data = await apiRequest("/auth/sessions/revoke-others", { method: "POST" });
      setMessage(`Revoked ${data.revoked} other session${data.revoked === 1 ? "" : "s"}.`);
      await load();
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">Active sessions</h2>
        <button type="button" className="account-button" onClick={revokeOthers} disabled={busy}>
          Sign out all other sessions
        </button>
      </div>
      {message && <Notice kind="success">{message}</Notice>}
      {loading ? <p role="status">Loading sessions…</p> : (
        <ul className="space-y-2">
          {sessions.map((session) => (
            <li key={session.id} className="flex flex-wrap items-center justify-between gap-2 border border-dune-200 bg-white p-3 text-sm">
              <span>
                <strong>{session.current ? "This device" : "Other device"}</strong>
                <span className="block text-dune-600">
                  Expires {session.expires_at ? new Date(session.expires_at).toLocaleString() : "unknown"}
                </span>
              </span>
              <button type="button" className="account-button" onClick={() => revoke(session.id)} disabled={busy}>
                {session.current ? t("signOut", "Sign out") : "Revoke"}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function DeleteAccount({ onDeleted, onError }) {
  const [password, setPassword] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  async function remove() {
    setBusy(true);
    try {
      await apiRequest("/auth/account", { method: "DELETE", body: { password } });
      onDeleted();
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="border border-red-300 bg-red-50 p-4 space-y-3">
      <h2 className="text-lg font-semibold text-red-800">Delete account</h2>
      <p className="text-sm text-red-800">
        This permanently deletes your account, conversations, memories, bookmarks, research workspaces
        and learning progress. It cannot be undone.
      </p>
      {!confirming ? (
        <button type="button" className="account-button" onClick={() => setConfirming(true)}>
          Delete my account
        </button>
      ) : (
        <div className="space-y-2">
          <input
            type="password" value={password} onChange={(event) => setPassword(event.target.value)}
            placeholder="Enter your password to confirm" autoComplete="current-password"
            className="w-full border border-red-300 bg-white px-3 py-2"
          />
          <div className="flex gap-2">
            <button type="button" className="account-button" disabled={busy || !password} onClick={remove}>
              {busy ? "Deleting…" : "Permanently delete"}
            </button>
            <button type="button" className="account-button" onClick={() => setConfirming(false)}>Cancel</button>
          </div>
        </div>
      )}
    </section>
  );
}

export default function Account() {
  const { user, setUser, state, signOut } = useSession();
  const [accountMode, setAccountMode] = useState(null);
  const [error, setError] = useState("");
  const [verifyMessage, setVerifyMessage] = useState("");
  const [resendMessage, setResendMessage] = useState("");
  const [deleted, setDeleted] = useState(false);
  const verified = useRef(false);
  const params = new URLSearchParams(window.location.search);
  const verifyToken = params.get("verify");
  const uid = params.get("uid");
  const resetToken = params.get("token");

  useEffect(() => {
    if (!verifyToken || state !== "ready" || verified.current) return;
    verified.current = true;
    apiRequest("/auth/email/verify", { method: "POST", body: { token: verifyToken } })
      .then(() => {
        setVerifyMessage("Your email address is verified.");
        return apiRequest("/auth/session").then((data) => setUser(data.user || null));
      })
      .catch((err) => setVerifyMessage(err.message));
  }, [verifyToken, state, setUser]);

  async function resend() {
    setResendMessage("");
    setError("");
    try {
      const data = await apiRequest("/auth/email/resend", { method: "POST" });
      setResendMessage(data.detail);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSignOut() {
    try {
      await signOut();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <AppHeader
        section="account"
        user={user}
        sessionState={state}
        onSignIn={() => setAccountMode("login")}
        onSignOut={handleSignOut}
      />
      <main className="max-w-3xl w-full mx-auto px-4 py-8 space-y-6 flex-1">
        <h1 className="text-2xl font-bold">Account &amp; security</h1>
        <Notice kind="error">{error}</Notice>
        <Notice kind="success">{verifyMessage}</Notice>

        {deleted && <Notice kind="success">Your account has been deleted.</Notice>}

        {resetToken && uid ? <ResetPassword uid={uid} token={resetToken} /> : null}

        {state === "loading" && <p role="status">{t("loadingAccount", "Loading your account…")}</p>}
        {state === "error" && <Notice kind="error">Your account could not be loaded. Reload the page to try again.</Notice>}

        {state === "ready" && !user && !resetToken && !verifyToken && (
          <>
            <section className="border border-dune-200 bg-white p-4 space-y-3">
              <h2 className="text-lg font-semibold">Sign in or create an account</h2>
              <p className="text-sm text-dune-700">
                An account keeps conversations, bookmarks, research workspaces and learning progress private to you.
              </p>
              <button type="button" className="account-button account-primary" onClick={() => setAccountMode("login")}>
                {t("signIn", "Sign in")}
              </button>
            </section>
            <PasswordResetRequest onDone={() => {}} />
          </>
        )}

        {state === "ready" && user && (
          <>
            <section className="border border-dune-200 bg-white p-4 space-y-2">
              <h2 className="text-lg font-semibold">Profile</h2>
              <p><strong>Name:</strong> {user.name}</p>
              <p><strong>Email:</strong> {user.email}</p>
              <p>
                <strong>Email status:</strong>{" "}
                {user.email_verified
                  ? <span className="text-islam-700">Verified</span>
                  : <span className="text-gold-700">Not verified</span>}
              </p>
              {!user.email_verified && (
                <button type="button" className="account-button" onClick={resend}>
                  Resend verification email
                </button>
              )}
              {resendMessage && <Notice kind="info">{resendMessage}</Notice>}
            </section>
            <SessionList onError={setError} />
            <DeleteAccount
              onDeleted={() => { setDeleted(true); setUser(null); }}
              onError={setError}
            />
          </>
        )}

        {verifyToken && !verifyMessage && state === "ready" && (
          <p role="status">Verifying your email…</p>
        )}

        <p className="text-sm text-dune-600">
          <a href="/chat.html" className="underline">Return to the AI assistant</a>
          {" · "}
          <a href="/library.html#/quran" className="underline">Browse the library</a>
        </p>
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