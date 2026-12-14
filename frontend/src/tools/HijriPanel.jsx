import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api";
import { withQuery } from "../shared/useSession";
import { hijriMonthGrid } from "./logic";
import { t } from "../shared/i18n";

const ENGLISH_WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function weekdayLabels() {
  const labels = t("weekdays", ENGLISH_WEEKDAYS.join(" ")).split(" ");
  return labels.length === 7 ? labels : ENGLISH_WEEKDAYS;
}

function todayLocal() {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}

export default function HijriPanel({ config, onError }) {
  const conventions = config.hijri?.conventions || [];
  const [date, setDate] = useState(todayLocal());
  const [convention, setConvention] = useState("islamic-umalqura");
  const [adjustment, setAdjustment] = useState(0);
  const [today, setToday] = useState(null);
  const [month, setMonth] = useState(null);
  const [monthYear, setMonthYear] = useState(null);
  const [monthNumber, setMonthNumber] = useState(null);
  const [convertForm, setConvertForm] = useState({ year: 1447, month: 1, day: 1 });
  const [converted, setConverted] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadToday = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const data = await apiRequest(withQuery("/utilities/hijri", { date, convention, adjustment }));
      setToday(data);
      setMonthYear(data.hijri.year);
      setMonthNumber(data.hijri.month);
    } catch (err) {
      setError(err.message);
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }, [date, convention, adjustment, onError]);

  useEffect(() => { loadToday(); }, [loadToday]);

  const loadMonth = useCallback(async (year, monthValue) => {
    if (!year || !monthValue) return;
    setBusy(true);
    try {
      const data = await apiRequest(withQuery("/utilities/hijri/month", {
        year, month: monthValue, convention, adjustment,
      }));
      setMonth(data);
    } catch (err) {
      setError(err.message);
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }, [convention, adjustment, onError]);

  useEffect(() => {
    if (monthYear && monthNumber) loadMonth(monthYear, monthNumber);
  }, [monthYear, monthNumber, loadMonth]);

  async function convert(event) {
    event.preventDefault();
    setError("");
    try {
      const data = await apiRequest(withQuery("/utilities/hijri/convert", {
        direction: "h2g",
        year: convertForm.year,
        month: convertForm.month,
        day: convertForm.day,
        convention,
        adjustment,
      }));
      setConverted(data);
    } catch (err) {
      setError(err.message);
      onError(err.message);
    }
  }

  function shiftMonth(delta) {
    if (!monthYear || !monthNumber) return;
    let year = monthYear;
    let value = monthNumber + delta;
    if (value > 12) { value = 1; year += 1; }
    if (value < 1) { value = 12; year -= 1; }
    setMonthYear(year);
    setMonthNumber(value);
  }

  const cells = month ? hijriMonthGrid(month.days) : [];
  const WEEKDAYS = weekdayLabels();

  return (
    <div className="space-y-4">
      <section className="border border-dune-200 bg-white p-4 space-y-3">
        <h2 className="font-semibold">{t("gregorianToHijri", "Gregorian → Hijri")}</h2>
        <form onSubmit={(event) => { event.preventDefault(); loadToday(); }} className="flex flex-wrap gap-2 text-sm items-end">
          <label className="font-semibold">
            {t("gregorianDate", "Gregorian date")}
            <input
              type="date" value={date} onChange={(event) => setDate(event.target.value)}
              className="mt-1 block border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <label className="font-semibold">
            {t("convention", "Convention")}
            <select
              value={convention} onChange={(event) => setConvention(event.target.value)}
              className="mt-1 block border border-dune-300 bg-white px-2 py-2 font-normal"
            >
              {conventions.map((item) => (
                <option key={item.key} value={item.key} disabled={!item.available}>
                  {item.name}{item.available ? "" : " (unavailable)"}
                </option>
              ))}
            </select>
          </label>
          <label className="font-semibold">
            {t("localAdjustment", "Local adjustment")}
            <select
              value={adjustment} onChange={(event) => setAdjustment(Number(event.target.value))}
              className="mt-1 block border border-dune-300 bg-white px-2 py-2 font-normal"
            >
              {[-2, -1, 0, 1, 2].map((value) => (
                <option key={value} value={value}>{value > 0 ? `+${value}` : value} day(s)</option>
              ))}
            </select>
          </label>
          <button type="submit" className="account-button account-primary" disabled={busy}>{t("convert", "Convert")}</button>
        </form>
        {error && <p role="alert" className="account-error">{error}</p>}
        {today && (
          <div className="border border-islam-300 bg-islam-50 p-4">
            <p className="text-2xl font-bold" dir="rtl">{today.hijri.day} {today.hijri.month_name_ar} {today.hijri.year} هـ</p>
            <p className="font-semibold">{today.hijri.formatted} · {today.gregorian}</p>
            <p className="text-xs text-dune-600 mt-1">{t("method", "Method")}: {today.method}</p>
            <p className="text-xs text-dune-700 mt-1">{today.note}</p>
          </div>
        )}
      </section>

      <section className="border border-dune-200 bg-white p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">
            {month ? t("hijriMonthTitle", "{month_name} {year} AH", { month_name: month.month_name, year: month.year }) : t("hijriMonth", "Hijri month")}
          </h2>
          <div className="flex gap-1">
            <button type="button" className="account-button" onClick={() => shiftMonth(-1)}>← {t("previous", "Previous")}</button>
            <button type="button" className="account-button" onClick={() => loadMonth(monthYear, monthNumber)}>{t("refresh", "Refresh")}</button>
            <button type="button" className="account-button" onClick={() => shiftMonth(1)}>{t("next", "Next →")}</button>
          </div>
        </div>
        {month && (
          <>
            <p className="text-sm text-dune-700">{month.month_name_ar} · {month.day_count} days · {month.convention}</p>
            <div className="grid grid-cols-7 gap-1 text-center text-xs">
              {WEEKDAYS.map((day) => <div key={day} className="font-semibold p-1">{day}</div>)}
              {cells.map((cell, index) => (
                cell ? (
                  <div
                    key={cell.gregorian}
                    className={`border p-2 ${cell.hijri_day === today?.hijri.day && month.year === today?.hijri.year && month.month === today?.hijri.month ? "border-islam-500 bg-islam-50" : "border-dune-200"}`}
                  >
                    <div className="font-bold">{cell.hijri_day}</div>
                    <div className="text-[10px] text-dune-500">{cell.gregorian.slice(5)}</div>
                  </div>
                ) : <div key={`empty-${index}`} />
              ))}
            </div>
            {month.important_dates?.length > 0 && (
              <div>
                <h3 className="font-semibold text-sm">{t("importantDates", "Important dates this month")}</h3>
                <ul className="list-disc pl-5 text-sm">
                  {month.important_dates.map((entry) => (
                    <li key={`${entry.month}-${entry.day}-${entry.name}`}>
                      {entry.day} {month.month_name}: {entry.name}{entry.gregorian ? ` (${entry.gregorian})` : ""}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <p className="text-xs text-dune-600">{month.note}</p>
          </>
        )}
      </section>

      <section className="border border-dune-200 bg-white p-4 space-y-3">
        <h2 className="font-semibold">{t("hijriToGregorian", "Hijri → Gregorian")}</h2>
        <form onSubmit={convert} className="flex flex-wrap gap-2 text-sm items-end">
          <label className="font-semibold">
            {t("hijriYear", "Hijri year")}
            <input
              type="number" min={1} max={1600} value={convertForm.year}
              onChange={(event) => setConvertForm({ ...convertForm, year: Number(event.target.value) })}
              className="mt-1 block w-28 border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <label className="font-semibold">
            Month
            <input
              type="number" min={1} max={12} value={convertForm.month}
              onChange={(event) => setConvertForm({ ...convertForm, month: Number(event.target.value) })}
              className="mt-1 block w-20 border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <label className="font-semibold">
            Day
            <input
              type="number" min={1} max={30} value={convertForm.day}
              onChange={(event) => setConvertForm({ ...convertForm, day: Number(event.target.value) })}
              className="mt-1 block w-20 border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <button type="submit" className="account-button">{t("convert", "Convert")}</button>
        </form>
        {converted && (
          <p className="text-sm">
            {converted.hijri.day} {converted.hijri.month_name} {converted.hijri.year} AH ={" "}
            <strong>{converted.gregorian}</strong> ({converted.method})
          </p>
        )}
        <p className="text-xs text-dune-600">{config.hijri?.note}</p>
      </section>
    </div>
  );
}