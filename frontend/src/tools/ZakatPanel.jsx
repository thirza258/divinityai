import { useState } from "react";
import { apiRequest } from "../api";
import { zakatPayload } from "./logic";
import { t } from "../shared/i18n";

function nowLocalInput() {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 16);
}

const EMPTY = {
  currency: "USD",
  cash: "",
  savings: "",
  gold_grams: "",
  gold_price_per_gram: "",
  silver_grams: "",
  silver_price_per_gram: "",
  business_assets: "",
  receivables: "",
  liabilities: "",
  nisab_basis: "gold",
  nisab_gold_grams: "85",
  nisab_silver_grams: "595",
  rate: "0.025",
  prices_as_of: nowLocalInput(),
};

export default function ZakatPanel({ config, onError }) {
  const defaults = config.zakat?.defaults || {};
  const [form, setForm] = useState({
    ...EMPTY,
    nisab_gold_grams: defaults.nisab_gold_grams || EMPTY.nisab_gold_grams,
    nisab_silver_grams: defaults.nisab_silver_grams || EMPTY.nisab_silver_grams,
    rate: defaults.rate || EMPTY.rate,
  });
  const [result, setResult] = useState(null);
  const [errors, setErrors] = useState(null);
  const [busy, setBusy] = useState(false);

  function update(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function calculate(event) {
    event.preventDefault();
    setBusy(true);
    setErrors(null);
    try {
      const payload = zakatPayload({
        ...form,
        prices_as_of: form.prices_as_of ? new Date(form.prices_as_of).toISOString() : null,
      });
      const data = await apiRequest("/utilities/zakat/calculate", { method: "POST", body: payload });
      setResult(data);
    } catch (err) {
      setErrors(err.data || { detail: err.message });
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <section className="border border-dune-200 bg-white p-4 space-y-3">
        <h2 className="font-semibold">{t("zakatOnWealth", "Zakat on wealth")}</h2>
        <p className="text-sm text-dune-700">
          Enter your assets and the metal prices you are using. Every line and intermediate result is shown.
          This is an educational aid, not a fatwa.
        </p>
        <form onSubmit={calculate} className="space-y-3 text-sm">
          <div className="grid md:grid-cols-4 gap-2">
            {[
              ["currency", "currencyLabel", "Currency (3 letters)"],
              ["cash", "cashLabel", "Cash on hand"],
              ["savings", "savingsLabel", "Savings / bank"],
              ["business_assets", "businessAssetsLabel", "Business assets"],
              ["receivables", "receivablesLabel", "Receivables"],
              ["liabilities", "liabilitiesLabel", "Liabilities due now"],
              ["gold_grams", "goldGramsLabel", "Gold grams"],
              ["gold_price_per_gram", "goldPricePerGramLabel", "Gold price / gram"],
              ["silver_grams", "silverGramsLabel", "Silver grams"],
              ["silver_price_per_gram", "silverPricePerGramLabel", "Silver price / gram"],
            ].map(([field, labelKey, label]) => (
              <label key={field} className="font-semibold">
                {t(labelKey, label)}
                <input
                  value={form[field]}
                  onChange={(event) => update(field, event.target.value)}
                  className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
                  placeholder="0"
                />
              </label>
            ))}
            <label className="font-semibold">
              {t("nisabBasisLabel", "Nisab basis")}
              <select
                value={form.nisab_basis} onChange={(event) => update("nisab_basis", event.target.value)}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              >
                <option value="gold">Gold</option>
                <option value="silver">Silver</option>
              </select>
            </label>
            <label className="font-semibold">
              {t("nisabGoldGramsLabel", "Nisab gold grams")}
              <input
                value={form.nisab_gold_grams} onChange={(event) => update("nisab_gold_grams", event.target.value)}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              />
            </label>
            <label className="font-semibold">
              {t("nisabSilverGramsLabel", "Nisab silver grams")}
              <input
                value={form.nisab_silver_grams} onChange={(event) => update("nisab_silver_grams", event.target.value)}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              />
            </label>
            <label className="font-semibold">
              {t("zakatRateLabel", "Zakat rate (decimal)")}
              <input
                value={form.rate} onChange={(event) => update("rate", event.target.value)}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              />
            </label>
            <label className="font-semibold md:col-span-2">
              {t("metalPricesRecorded", "Metal prices recorded at")}
              <input
                type="datetime-local" value={form.prices_as_of}
                onChange={(event) => update("prices_as_of", event.target.value)}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              />
            </label>
          </div>
          {errors && (
            <div role="alert" className="account-error">
              {errors.detail && <p>{typeof errors.detail === "string" ? errors.detail : JSON.stringify(errors.detail)}</p>}
              <ul className="list-disc pl-5">
                {Object.entries(errors).filter(([key]) => key !== "detail").map(([key, value]) => (
                  <li key={key}>{key}: {Array.isArray(value) ? value.join(" ") : String(value)}</li>
                ))}
              </ul>
            </div>
          )}
          <button type="submit" className="account-button account-primary" disabled={busy}>
            {busy ? t("calculating", "Calculating…") : t("calculateZakat", "Calculate zakat")}
          </button>
        </form>
      </section>

      {result && (
        <section className="border border-dune-200 bg-white p-4 space-y-3">
          <div className={`border p-3 ${result.meets_nisab ? "border-islam-300 bg-islam-50" : "border-gold-300 bg-gold-50"}`}>
            <p className="text-sm">{t("netWealth", "Net zakatable wealth")}</p>
            <p className="text-2xl font-bold">{result.net_wealth} {result.currency}</p>
            <p className="text-sm">{t("nisab", "Nisab ({basis}): {value} {currency}", { basis: result.nisab.basis, value: result.nisab.value, currency: result.currency })}</p>
            <p className="text-lg font-semibold mt-1">
              {t("zakatDue", "Zakat due: {zakat_due} {currency}", { zakat_due: result.zakat_due, currency: result.currency })}
            </p>
            <p className="text-xs mt-1">{result.meets_nisab ? t("meetsNisab", "Wealth is at or above nisab.") : t("belowNisab", "Wealth is below nisab, so no zakat is due under this calculation.")}</p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr>
                  <th className="text-left p-2 border-b border-dune-300">Line</th>
                  <th className="text-right p-2 border-b border-dune-300">{t("amountLabel", "Amount")}</th>
                  <th className="text-left p-2 border-b border-dune-300">{t("formula", "Formula")}</th>
                </tr>
              </thead>
              <tbody>
                {result.lines.map((line) => (
                  <tr key={line.key}>
                    <td className="p-2 border-b border-dune-200">{line.label}</td>
                    <td className="p-2 border-b border-dune-200 text-right">{line.value}</td>
                    <td className="p-2 border-b border-dune-200 text-dune-600">{line.formula || ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <details className="text-sm">
            <summary className="cursor-pointer font-semibold">{t("methodology", "Methodology and limitations")}</summary>
            <p className="mt-2">{result.methodology}</p>
            <h4 className="font-semibold mt-2">{t("assumptionsLabel", "Assumptions")}</h4>
            <ul className="list-disc pl-5">{result.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
            <h4 className="font-semibold mt-2">{t("limitationsLabel", "Limitations")}</h4>
            <ul className="list-disc pl-5">{result.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
            <h4 className="font-semibold mt-2">{t("sourcesLabel", "Sources")}</h4>
            <ul className="list-disc pl-5">{result.sources.map((item) => <li key={item}>{item}</li>)}</ul>
          </details>
        </section>
      )}
    </div>
  );
}