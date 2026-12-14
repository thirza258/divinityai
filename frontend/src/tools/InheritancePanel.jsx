import { useState } from "react";
import { apiRequest } from "../api";
import { inheritancePayload } from "./logic";
import { t } from "../shared/i18n";

const HEIRS = [
  ["husband", "Husband"],
  ["wife", "Wives"],
  ["son", "Sons"],
  ["daughter", "Daughters"],
  ["father", "Father"],
  ["mother", "Mother"],
  ["full_brother", "Full brothers"],
  ["full_sister", "Full sisters"],
];

const EMPTY = {
  currency: "USD",
  deceased_sex: "male",
  estate: "",
  funeral_expenses: "0",
  debts: "0",
  bequest: "0",
  heirs: Object.fromEntries(HEIRS.map(([key]) => [key, 0])),
  circumstances: {
    other_relatives: false,
    disqualified_heir: false,
    missing_person: false,
    unborn_child: false,
    multiple_deaths: false,
    intersex_heir: false,
    bequest_to_heir: false,
  },
};

export default function InheritancePanel({ config, onError }) {
  const info = config.inheritance || {};
  const [form, setForm] = useState(EMPTY);
  const [result, setResult] = useState(null);
  const [errors, setErrors] = useState(null);
  const [busy, setBusy] = useState(false);

  if (!info.enabled) {
    return (
      <section className="border border-gold-300 bg-gold-50 p-4 space-y-2">
        <h2 className="font-semibold text-gold-900">Inheritance calculator is disabled</h2>
        <p className="text-sm text-gold-900">{info.status}</p>
        <p className="text-sm"><strong>Review status:</strong> {info.review_status}</p>
        {info.supported_scope && (
          <p className="text-sm"><strong>Planned supported scope:</strong> {info.supported_scope}</p>
        )}
        <p className="text-xs text-dune-700">
          A calculator that guesses at unsupported family situations would be unsafe. It remains disabled until
          the reference scenarios and specialist review are complete.
        </p>
      </section>
    );
  }

  function setHeir(key, value) {
    setForm((current) => ({
      ...current,
      heirs: { ...current.heirs, [key]: Math.max(0, Number.parseInt(value, 10) || 0) },
    }));
  }

  function setCircumstance(key, value) {
    setForm((current) => ({
      ...current,
      circumstances: { ...current.circumstances, [key]: value },
    }));
  }

  async function calculate(event) {
    event.preventDefault();
    setBusy(true);
    setErrors(null);
    try {
      const data = await apiRequest("/utilities/inheritance/calculate", {
        method: "POST", body: inheritancePayload(form),
      });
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
        <h2 className="font-semibold">{t("inheritanceCalculation", "Inheritance calculation")}</h2>
        <div className="border border-gold-300 bg-gold-50 p-3 text-sm text-gold-900">
          <p>{info.status}</p>
          <p className="mt-1"><strong>Review status:</strong> {info.review_status}</p>
          <p className="mt-1"><strong>Supported scope:</strong> {info.supported_scope}</p>
        </div>
        <form onSubmit={calculate} className="space-y-3 text-sm">
          <div className="grid md:grid-cols-5 gap-2">
            <label className="font-semibold">
              {t("currencyField", "Currency")}
              <input
                value={form.currency}
                onChange={(event) => setForm({ ...form, currency: event.target.value })}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              />
            </label>
            <label className="font-semibold">
              {t("deceasedSexLabel", "Deceased")}
              <select
                value={form.deceased_sex}
                onChange={(event) => setForm({ ...form, deceased_sex: event.target.value })}
                className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
              >
                <option value="male">{t("male", "Male")}</option>
                <option value="female">{t("female", "Female")}</option>
              </select>
            </label>
            {[
              ["estate", "estateLabel", "Gross estate"],
              ["funeral_expenses", "funeralExpensesLabel", "Funeral expenses"],
              ["debts", "debtsLabel", "Debts"],
              ["bequest", "bequestLabel", "Bequest (max 1/3)"],
            ].map(([field, labelKey, label]) => (
              <label key={field} className="font-semibold">
                {t(labelKey, label)}
                <input
                  value={form[field]}
                  onChange={(event) => setForm({ ...form, [field]: event.target.value })}
                  className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
                  placeholder="0"
                />
              </label>
            ))}
          </div>

          <fieldset className="border border-dune-200 p-3">
            <legend className="font-semibold px-1">{t("survivingHeirs", "Surviving heirs")}</legend>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
              {HEIRS.map(([key, label]) => (
                <label key={key} className="font-semibold">
                  {label}
                  <input
                    type="number" min={0} max={100} value={form.heirs[key]}
                    onChange={(event) => setHeir(key, event.target.value)}
                    className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
                  />
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset className="border border-dune-200 p-3">
            <legend className="font-semibold px-1">{t("circumstancesLabel", "Circumstances (answer every item)")}</legend>
            <div className="grid md:grid-cols-2 gap-2">
              {Object.entries(info.circumstances || {}).map(([key, description]) => (
                <label key={key} className="flex items-start gap-2 text-sm">
                  <input
                    type="checkbox" checked={form.circumstances[key]}
                    onChange={(event) => setCircumstance(key, event.target.checked)}
                    className="mt-1"
                  />
                  <span>{description}</span>
                </label>
              ))}
            </div>
            <p className="text-xs text-dune-600 mt-2">
              {t("noCircumstances", "Leaving every box unchecked confirms that none of these situations applies. If any does apply, the calculator will reject the case rather than guess.")}
            </p>
          </fieldset>

          {errors && (
            <div role="alert" className="account-error">
              {errors.detail && <p>{typeof errors.detail === "string" ? errors.detail : JSON.stringify(errors.detail)}</p>}
              {errors.reasons?.length > 0 && (
                <ul className="list-disc pl-5">{errors.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
              )}
              {errors.supported_scope && <p className="mt-1"><strong>Supported scope:</strong> {errors.supported_scope}</p>}
              <ul className="list-disc pl-5">
                {Object.entries(errors).filter(([key]) => !["detail", "reasons", "supported_scope"].includes(key)).map(([key, value]) => (
                  <li key={key}>{key}: {Array.isArray(value) ? value.join(" ") : typeof value === "string" ? value : JSON.stringify(value)}</li>
                ))}
              </ul>
            </div>
          )}
          <button type="submit" className="account-button account-primary" disabled={busy}>
            {busy ? t("calculating", "Calculating…") : t("calculateShares", "Calculate shares")}
          </button>
        </form>
      </section>

      {result && (
        <section className="border border-dune-200 bg-white p-4 space-y-3">
          <h2 className="font-semibold">{t("resultTitle", "Result")}</h2>
          <div className="grid md:grid-cols-4 gap-2 text-sm">
            {Object.entries(result.estate || {}).map(([key, value]) => (
              <div key={key} className="border border-dune-200 p-2">
                <div className="text-xs text-dune-600">{key.replace(/_/g, " ")}</div>
                <div className="font-bold">{value} {result.currency}</div>
              </div>
            ))}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr>
                  <th className="text-left p-2 border-b border-dune-300">{t("heirLabel", "Heir")}</th>
                  <th className="text-right p-2 border-b border-dune-300">{t("countLabel", "Count")}</th>
                  <th className="text-right p-2 border-b border-dune-300">{t("shareLabel", "Share")}</th>
                  <th className="text-right p-2 border-b border-dune-300">{t("amountLabel", "Amount")}</th>
                  <th className="text-left p-2 border-b border-dune-300">{t("basisReasonLabel", "Basis / reason")}</th>
                </tr>
              </thead>
              <tbody>
                {result.heirs.map((heir) => (
                  <tr key={heir.heir}>
                    <td className="p-2 border-b border-dune-200">{heir.label}</td>
                    <td className="p-2 border-b border-dune-200 text-right">{heir.count}</td>
                    <td className="p-2 border-b border-dune-200 text-right">{heir.share}</td>
                    <td className="p-2 border-b border-dune-200 text-right">{heir.amount}</td>
                    <td className="p-2 border-b border-dune-200 text-dune-600">{heir.basis}: {heir.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {result.steps?.length > 0 && (
            <details className="text-sm">
              <summary className="cursor-pointer font-semibold">{t("calculationSteps", "Calculation steps")}</summary>
              <ol className="list-decimal pl-5 mt-2 space-y-1">{result.steps.map((step) => <li key={step}>{step}</li>)}</ol>
            </details>
          )}
          <details className="text-sm">
            <summary className="cursor-pointer font-semibold">{t("methodologyAssumptions", "Method, assumptions and limitations")}</summary>
            <pre className="mt-2 whitespace-pre-wrap text-xs text-dune-700">{JSON.stringify(result.methodology, null, 2)}</pre>
            <h4 className="font-semibold mt-2">{t("assumptionsLabel", "Assumptions")}</h4>
            <ul className="list-disc pl-5">{result.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
            <h4 className="font-semibold mt-2">{t("limitationsLabel", "Limitations")}</h4>
            <ul className="list-disc pl-5">{result.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
            <h4 className="font-semibold mt-2">{t("sourcesLabel", "Sources")}</h4>
            <ul className="list-disc pl-5">{result.sources.map((item) => <li key={item}>{item}</li>)}</ul>
          </details>
          <p className="text-xs text-dune-600">
            {t("notAuthoritative", "This output is not an authoritative inheritance ruling. The review status is: {review_status}. Consult a qualified specialist for an actual estate.", { review_status: result.review_status })}
          </p>
        </section>
      )}
    </div>
  );
}