const NAV = [
  ["/chat.html", "AI Assistant", "chat"],
  ["/library.html#/quran", "Library", "library"],
  ["/research.html", "Research", "research"],
  ["/learn.html", "Learn", "learn"],
  ["/tools.html", "Tools", "tools"],
];

export default function AppHeader({ section, user, sessionState, onSignIn, onSignOut }) {
  return (
    <header className="banner-pattern text-white">
      <div className="max-w-6xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <a href="/" className="text-xl font-bold tracking-wide no-underline">
          DivinityAI <span className="text-gold-300 text-sm font-normal">Knowledge &amp; Research</span>
        </a>
        <nav aria-label="Primary" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {NAV.map(([href, label, key]) => (
            <a
              key={key}
              href={href}
              aria-current={key === section ? "page" : undefined}
              className={`underline-offset-4 hover:underline ${
                key === section ? "text-white font-bold underline" : "text-gold-200"
              }`}
            >
              {label}
            </a>
          ))}
        </nav>
        <div className="flex items-center gap-2 text-sm">
          {sessionState === "loading" ? (
            <span role="status">Loading account…</span>
          ) : user ? (
            <>
              <a href="/account.html" className="text-gold-100 underline-offset-4 hover:underline">
                {user.name}
              </a>
              <button type="button" className="account-button" onClick={onSignOut}>Sign out</button>
            </>
          ) : (
            <button type="button" className="account-button" onClick={onSignIn}>Sign in</button>
          )}
        </div>
      </div>
    </header>
  );
}