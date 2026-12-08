export function prayerParams(state) {
  return {
    date: state.date || "",
    latitude: state.latitude,
    longitude: state.longitude,
    timezone: state.timezone || "",
    method: state.method || "mwl",
    school: state.school || "standard",
    high_latitude: state.highLat || "",
    fajr_angle: state.method === "custom" ? state.fajrAngle : "",
    isha_angle: state.method === "custom" ? state.ishaAngle : "",
  };
}

export function monthlyParams(state, year, month) {
  const base = prayerParams({ ...state, date: "" });
  delete base.date;
  return { ...base, year, month };
}

export function compassRotation(bearing) {
  const numeric = Number(bearing);
  if (!Number.isFinite(numeric)) return 0;
  return ((numeric % 360) + 360) % 360;
}

export function nextPrayer(timesIso, now = new Date()) {
  if (!timesIso) return null;
  const entries = ["fajr", "dhuhr", "asr", "maghrib", "isha"]
    .map((key) => ({ key, date: timesIso[key] ? new Date(timesIso[key]) : null }))
    .filter((entry) => entry.date && !Number.isNaN(entry.date.getTime()));
  return entries.find((entry) => entry.date > now) || entries[0] || null;
}

export function zakatPayload(form) {
  return {
    currency: (form.currency || "USD").toUpperCase(),
    cash: form.cash || "0",
    savings: form.savings || "0",
    gold_grams: form.gold_grams || "0",
    gold_price_per_gram: form.gold_price_per_gram || null,
    silver_grams: form.silver_grams || "0",
    silver_price_per_gram: form.silver_price_per_gram || null,
    business_assets: form.business_assets || "0",
    receivables: form.receivables || "0",
    liabilities: form.liabilities || "0",
    nisab_basis: form.nisab_basis || "gold",
    nisab_gold_grams: form.nisab_gold_grams || "85",
    nisab_silver_grams: form.nisab_silver_grams || "595",
    rate: form.rate || "0.025",
    prices_as_of: form.prices_as_of || null,
  };
}

export function inheritancePayload(form) {
  const heirs = {};
  for (const key of ["husband", "wife", "son", "daughter", "father", "mother", "full_brother", "full_sister"]) {
    heirs[key] = Number.parseInt(form.heirs?.[key] ?? 0, 10) || 0;
  }
  const circumstances = {};
  for (const key of [
    "other_relatives", "disqualified_heir", "missing_person", "unborn_child",
    "multiple_deaths", "intersex_heir", "bequest_to_heir",
  ]) {
    circumstances[key] = Boolean(form.circumstances?.[key]);
  }
  return {
    currency: (form.currency || "USD").toUpperCase(),
    deceased_sex: form.deceased_sex || "male",
    heirs,
    circumstances,
    estate: form.estate || "0",
    funeral_expenses: form.funeral_expenses || "0",
    debts: form.debts || "0",
    bequest: form.bequest || "0",
  };
}

export function hijriMonthGrid(days) {
  const cells = [];
  const first = days[0];
  if (first) {
    for (let index = 0; index < (first.weekday_number ?? 0); index += 1) cells.push(null);
  }
  return [...cells, ...days];
}