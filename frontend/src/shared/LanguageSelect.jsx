import { LANGUAGES, getLanguage, setLanguage, t } from "./i18n";

export default function LanguageSelect({ className = "" }) {
  return (
    <select
      aria-label={t("languageLabel", "Language")}
      value={getLanguage()}
      onChange={(event) => setLanguage(event.target.value)}
      className={`rounded bg-white/10 px-1 py-0.5 text-sm ${className}`}
    >
      {LANGUAGES.map(([code, label]) => (
        <option key={code} value={code} className="text-black">{label}</option>
      ))}
    </select>
  );
}
