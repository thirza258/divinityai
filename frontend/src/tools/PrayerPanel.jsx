import { useState } from "react";
import { apiRequest } from "../api";
import { withQuery } from "../shared/useSession";
import { monthlyParams, nextPrayer, prayerParams } from "./logic";

const PRAYER_LABELS = {
  fajr: "Fajr",
  sunrise: "Sunrise",
  dhuhr: "Dhuhr",
  asr: "Asr",
  maghrib: "Maghrib",
  isha: "Isha",
};

function todayLocal() {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}

export default function PrayerPanel({ config, onError }) {
  const methods = config.prayer?.methods || [];
  const [state, setState] = useState({
    latitude: "-6.2088",
    longitude: "106.8456",
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
    method: "mwl",
    school: "standard",
    highLat: "",
    date: todayLocal(),
    fajrAngle: "18",
    ishaAngle: "17",
  });
  const [data, setData] = useState(null);
  const [month, setMonth] = useState(null);
  const [busy, setBusy] = useState("");
  const [locationMessage, setLocationMessage] = useState("");
  const [error, setError] = useState("");

  function update(field, value) {
    setState((current) => ({ ...current, [field]: value }));
  }

  async function calculate(event) {
    event?.preventDefault();
    setBusy("day");
    setError("");
    try {
      const result = await apiRequest(withQuery("/utilities/prayer-times", prayerParams(state)));
      setData(result);
    } catch (err) {
      setError(err.message);
      onError(err.message);
    } finally {
      setBusy("");
    }
  }

  async function calculateMonth() {
    if (!data) return;
    setBusy("month");
    setError("");
    try {
      const [year, monthNumber] = data.date.split("-").map(Number);
      const result = await apiRequest(withQuery("/utilities/prayer-times/month", monthlyParams(state, year, monthNumber)));
      setMonth(result);
    } catch (err) {
      setError(err.message);
      onError(err.message);
    } finally {
      setBusy("");
    }
  }

  function locate() {
    setLocationMessage("");
    if (!navigator.geolocation) {
      setLocationMessage("This browser does not support geolocation. Enter coordinates manually.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const { latitude, longitude } = position.coords;
        setState((current) => ({
          ...current,
          latitude: latitude.toFixed(5),
          longitude: longitude.toFixed(5),
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || current.timezone,
        }));
        setLocationMessage(`Using ${latitude.toFixed(4)}, ${longitude.toFixed(4)} from this device.`);
      },
      (geolocationError) => {
        setLocationMessage(`Location unavailable: ${geolocationError.message}. Enter coordinates manually.`);
      },
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  const upcoming = data ? nextPrayer(data.times_iso) : null;

  return (
    <div className="space-y-4">
      <section className="border border-dune-200 bg-white p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">Daily prayer times</h2>
          <button type="button" className="account-button" onClick={locate}>Use my location</button>
        </div>
        {locationMessage && <p className="text-xs text-dune-600">{locationMessage}</p>}
        <form onSubmit={calculate} className="grid md:grid-cols-3 gap-2 text-sm">
          <label className="font-semibold">
            Latitude
            <input
              required value={state.latitude} onChange={(event) => update("latitude", event.target.value)}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <label className="font-semibold">
            Longitude
            <input
              required value={state.longitude} onChange={(event) => update("longitude", event.target.value)}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <label className="font-semibold">
            Time zone (IANA)
            <input
              value={state.timezone} onChange={(event) => update("timezone", event.target.value)}
              placeholder="Asia/Jakarta"
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <label className="font-semibold">
            Date
            <input
              type="date" value={state.date} onChange={(event) => update("date", event.target.value)}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <label className="font-semibold">
            Calculation method
            <select
              value={state.method} onChange={(event) => update("method", event.target.value)}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
            >
              {methods.map((method) => <option key={method.key} value={method.key}>{method.name}</option>)}
            </select>
          </label>
          <label className="font-semibold">
            Asr calculation
            <select
              value={state.school} onChange={(event) => update("school", event.target.value)}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
            >
              <option value="standard">Standard (Shafi‘i, Maliki, Hanbali)</option>
              <option value="hanafi">Hanafi</option>
            </select>
          </label>
          <label className="font-semibold">
            High-latitude rule
            <select
              value={state.highLat} onChange={(event) => update("highLat", event.target.value)}
              className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
            >
              <option value="">Method default</option>
              <option value="none">None</option>
              <option value="middle_of_night">Middle of the night</option>
              <option value="one_seventh">One seventh of the night</option>
              <option value="angle_based">Angle based</option>
            </select>
          </label>
          {state.method === "custom" && (
            <>
              <label className="font-semibold">
                Fajr angle
                <input
                  value={state.fajrAngle} onChange={(event) => update("fajrAngle", event.target.value)}
                  className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
                />
              </label>
              <label className="font-semibold">
                Isha angle
                <input
                  value={state.ishaAngle} onChange={(event) => update("ishaAngle", event.target.value)}
                  className="mt-1 w-full border border-dune-300 bg-white px-2 py-2 font-normal"
                />
              </label>
            </>
          )}
          <div className="flex items-end gap-2 md:col-span-3">
            <button type="submit" className="account-button account-primary" disabled={busy === "day"}>
              {busy === "day" ? "Calculating…" : "Calculate times"}
            </button>
            <button type="button" className="account-button" onClick={calculateMonth} disabled={!data || busy === "month"}>
              {busy === "month" ? "Loading month…" : "Show month"}
            </button>
          </div>
        </form>
        {error && <p role="alert" className="account-error">{error}</p>}
      </section>

      {data && (
        <section className="border border-dune-200 bg-white p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold">{data.date} · {data.timezone}</h2>
            {upcoming && (
              <p className="text-sm">
                Next: <strong>{PRAYER_LABELS[upcoming.key]}</strong> at{" "}
                {upcoming.date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
              </p>
            )}
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
            {Object.entries(PRAYER_LABELS).map(([key, label]) => (
              <div key={key} className={`border p-3 text-center ${key === upcoming?.key ? "border-islam-400 bg-islam-50" : "border-dune-200"}`}>
                <div className="text-xs uppercase tracking-wide text-dune-600">{label}</div>
                <div className="text-xl font-bold">{data.times[key] || "—"}</div>
              </div>
            ))}
          </div>
          <details className="text-sm">
            <summary className="cursor-pointer font-semibold">Calculation details</summary>
            <ul className="mt-2 space-y-1 text-dune-700">
              <li>Method: {data.method.name} ({data.method.key})</li>
              <li>Fajr angle: {data.method.fajr_angle}° · Isha angle: {data.method.isha_angle ?? "—"}{data.method.isha_minutes ? ` · Isha ${data.method.isha_minutes} min after Maghrib` : ""}</li>
              <li>Asr school: {data.method.asr_school} · High-latitude rule: {data.method.high_latitude}{data.method.high_latitude_applied ? " (applied)" : ""}</li>
              <li>Coordinates: {data.latitude}, {data.longitude} · UTC offset: {data.calculation.utc_offset_hours}h</li>
              {data.method.maghrib_angle != null && <li>Maghrib angle: {data.method.maghrib_angle}°</li>}
            </ul>
            {data.warnings?.length > 0 && (
              <ul className="mt-2 list-disc pl-5 text-gold-800">
                {data.warnings.map((warning) => <li key={warning}>{warning}</li>)}
              </ul>
            )}
            <p className="mt-2 text-xs text-dune-600">{data.note}</p>
          </details>
        </section>
      )}

      {month && (
        <section className="border border-dune-200 bg-white p-4 space-y-2 overflow-x-auto">
          <h2 className="font-semibold">{month.year}-{String(month.month).padStart(2, "0")} · {month.timezone}</h2>
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr>
                <th className="text-left p-2 border-b border-dune-300">Date</th>
                {Object.entries(PRAYER_LABELS).map(([key, label]) => (
                  <th key={key} className="text-left p-2 border-b border-dune-300">{label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {month.days.map((day) => (
                <tr key={day.date}>
                  <td className="p-2 border-b border-dune-200 whitespace-nowrap">{day.date}</td>
                  {Object.keys(PRAYER_LABELS).map((key) => (
                    <td key={key} className="p-2 border-b border-dune-200">{day.times[key] || "—"}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-xs text-dune-600">{month.note}</p>
        </section>
      )}
    </div>
  );
}