import { useEffect, useState } from "react";
import { apiRequest } from "../api";
import AccountDialog from "../AccountDialog";
import AppHeader from "../shared/AppHeader";
import { useSession } from "../shared/useSession";
import PrayerPanel from "./PrayerPanel";
import QiblaPanel from "./QiblaPanel";
import HijriPanel from "./HijriPanel";
import ZakatPanel from "./ZakatPanel";
import InheritancePanel from "./InheritancePanel";
import { t } from "../shared/i18n";

const TABS = [
  ["prayer", "tabPrayer", "Prayer times"],
  ["qibla", "tabQibla", "Qibla"],
  ["hijri", "tabHijri", "Hijri calendar"],
  ["zakat", "tabZakat", "Zakat"],
  ["inheritance", "tabInheritance", "Inheritance"],
];

export default function Tools() {
  const { user, setUser, state, signOut } = useSession();
  const [accountMode, setAccountMode] = useState(null);
  const [tab, setTab] = useState("prayer");
  const [config, setConfig] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest("/utilities/config").then(setConfig, (err) => setError(err.message));
  }, []);

  async function handleSignOut() {
    try { await signOut(); } catch (err) { setError(err.message); }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <AppHeader
        section="tools"
        user={user}
        sessionState={state}
        onSignIn={() => setAccountMode("login")}
        onSignOut={handleSignOut}
      />
      <main className="max-w-5xl w-full mx-auto px-4 py-6 flex-1">
        <div className="mb-4">
          <h1 className="text-2xl font-bold">{t("toolsTitle", "Islamic tools")}</h1>
          <p className="text-sm text-dune-700">
            {t("toolsDescription", "Calculations show the method, inputs and assumptions. Prayer times, Hijri dates and compass readings are estimates; follow your local authority and a qualified scholar.")}
          </p>
        </div>
        {error && <p role="alert" className="account-error mb-3">{error}</p>}

        <nav className="flex flex-wrap gap-1 mb-4" aria-label={t("navTools", "Tools")}>
          {TABS.map(([key, labelKey, label]) => (
            <button
              key={key} type="button" onClick={() => setTab(key)}
              aria-current={tab === key ? "page" : undefined}
              className={`account-button ${tab === key ? "account-primary" : ""}`}
            >
              {t(labelKey, label)}
            </button>
          ))}
        </nav>

        {!config ? (
          <p role="status">{t("loadingSettings", "Loading calculation settings…")}</p>
        ) : (
          <>
            {tab === "prayer" && <PrayerPanel config={config} onError={setError} />}
            {tab === "qibla" && <QiblaPanel config={config} onError={setError} />}
            {tab === "hijri" && <HijriPanel config={config} onError={setError} />}
            {tab === "zakat" && <ZakatPanel config={config} onError={setError} />}
            {tab === "inheritance" && <InheritancePanel config={config} onError={setError} />}
          </>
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