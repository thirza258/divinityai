import { useEffect, useState } from "react";
import { apiRequest } from "../api";
import AccountDialog from "../AccountDialog";
import { LibraryContext, useStoredState } from "./hooks";
import { useRoute } from "./routes";
import QuranIndex from "./QuranIndex";
import QuranReader from "./QuranReader";
import VersePage from "./VersePage";
import Search from "./Search";
import { HadithDetail, HadithExplorer } from "./Hadith";
import Bookmarks from "./Bookmarks";
import { Breadcrumbs, Empty } from "./ui";
import LanguageSelect from "../shared/LanguageSelect";
import { t } from "../shared/i18n";

const NAV = [
  ["/", "Home", null],
  ["#/quran", "Quran", "quran", "navQuran"],
  ["#/hadith", "Hadith", "hadith", "navHadith"],
  ["#/bookmarks", "Bookmarks", "bookmarks"],
  ["/chat.html", "AI Q&A", null, "navQA"],
  ["/research.html", "Research", null, "navResearch"],
  ["/learn.html", "Learn", null, "navLearn"],
  ["/tools.html", "Tools", null, "navTools"],
];
const SECTION = { quran: "quran", surah: "quran", juz: "quran", verse: "quran", search: "quran", hadith: "hadith", hadithDetail: "hadith", bookmarks: "bookmarks" };

function View({ route, user }) {
  switch (route.name) {
    case "quran": return <QuranIndex />;
    case "surah": return <QuranReader key={route.hash} surah={route.surah} startVerse={Number(route.query.verse) || null} />;
    case "juz": return <QuranReader key={route.hash} juz={route.juz} />;
    case "verse": return <VersePage key={route.hash} surah={route.surah} verse={route.verse} />;
    case "search": return <Search key={route.hash} query={route.query} />;
    case "hadith": return <HadithExplorer query={route.query} />;
    case "hadithDetail": return <HadithDetail key={route.hash} collection={route.collection} number={route.number} />;
    case "bookmarks": return <Bookmarks key={user?.id ?? "guest"} />;
    default: return <><Breadcrumbs items={[["Library", "#/quran"], ["Not found"]]} /><Empty>This page does not exist. <a className="underline" href="#/quran">Go to the Quran index</a>.</Empty></>;
  }
}

export default function Library() {
  const route = useRoute();
  const [user, setUser] = useState(null);
  const [sessionState, setSessionState] = useState("loading");
  const [accountMode, setAccountMode] = useState(null);
  const [focus, setFocus] = useState(false);
  const [theme, setTheme] = useStoredState("library.theme", null);
  const dark = theme ? theme === "dark" : Boolean(window.matchMedia?.("(prefers-color-scheme: dark)").matches);

  // Loads the user and the CSRF token that every write request needs.
  useEffect(() => {
    const controller = new AbortController();
    apiRequest("/auth/session", { signal: controller.signal }).then(
      (data) => { setUser(data.user || null); setSessionState("ready"); },
      () => { if (!controller.signal.aborted) setSessionState("error"); },
    );
    return () => controller.abort();
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  useEffect(() => {
    if (!focus) return undefined;
    const exit = (event) => { if (event.key === "Escape") setFocus(false); };
    window.addEventListener("keydown", exit);
    return () => window.removeEventListener("keydown", exit);
  }, [focus]);

  // Hash navigation keeps the scroll position; start each view at the top.
  useEffect(() => {
    if (!route.query.verse) window.scrollTo?.(0, 0);
  }, [route.hash, route.query.verse]);

  async function signOut() {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
      setUser(null);
    } catch {
      setSessionState("error");
    }
  }

  const section = SECTION[route.name];
  const context = { user, focus, setFocus, requireSignIn: () => setAccountMode("login") };

  return (
    <LibraryContext.Provider value={context}>
      <a href="#main" onClick={(event) => { event.preventDefault(); document.getElementById("main")?.focus(); }} className="sr-only focus:not-sr-only focus:absolute focus:p-2 focus:bg-dune-50">Skip to content</a>
      {!focus && (
        <header className="banner-pattern text-white">
          <div className="max-w-6xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
            <a href="#/quran" className="text-xl font-bold tracking-wide no-underline">DivinityAI <span className="text-gold-300 text-sm font-normal">Quran &amp; Hadith Library</span></a>
            <nav aria-label="Primary" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
              {NAV.map(([href, label, key, i18nKey]) => (
                <a key={label} href={href} aria-current={key && key === section ? "page" : undefined} className={`underline-offset-4 hover:underline ${key && key === section ? "text-white font-bold underline" : "text-gold-200"}`}>{i18nKey ? t(i18nKey, label) : label}</a>
              ))}
            </nav>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <LanguageSelect />
              <button type="button" className="account-button" onClick={() => setTheme(dark ? "light" : "dark")}>{dark ? "Switch to light theme" : "Switch to dark theme"}</button>
              {sessionState === "loading" ? <span role="status">{t("loadingAccount", "Loading account…")}</span> : user ? <>
                <span className="text-gold-100">{user.name}</span>
                <button type="button" className="account-button" onClick={signOut}>{t("signOut", "Sign out")}</button>
              </> : <button type="button" className="account-button" onClick={() => setAccountMode("login")}>{t("signIn", "Sign in")}</button>}
            </div>
          </div>
        </header>
      )}
      {focus && <button type="button" className="account-button fixed top-2 right-2 z-10" onClick={() => setFocus(false)}>Exit focus mode</button>}
      {sessionState === "error" && <p role="alert" className="account-error max-w-6xl mx-auto mt-3">Your account could not be loaded. Bookmarks and reading progress are unavailable until you reload the page.</p>}
      <main id="main" tabIndex={-1} className="max-w-6xl mx-auto w-full px-4 py-6 min-w-0 outline-none">
        <View route={route} user={user} />
      </main>
      {!focus && (
        <footer className="border-t border-dune-300 text-center text-xs text-dune-700 px-4 py-4">
          Texts are shown as published in the datasets credited on each page. DivinityAI does not issue rulings; for guidance, consult a qualified scholar.
        </footer>
      )}
      {accountMode && <AccountDialog user={null} initialMode={accountMode} onClose={() => setAccountMode(null)} onAccount={setUser} />}
    </LibraryContext.Provider>
  );
}
