import { describe, expect, it } from "vitest";
import {
  compassRotation, hijriMonthGrid, inheritancePayload, monthlyParams,
  nextPrayer, prayerParams, zakatPayload,
} from "./logic";

describe("tools logic", () => {
  const state = {
    date: "2026-03-20", latitude: "0", longitude: "0", timezone: "UTC",
    method: "mwl", school: "standard", highLat: "", fajrAngle: "18", ishaAngle: "17",
  };

  it("builds prayer queries and omits date from monthly requests", () => {
    expect(prayerParams(state)).toMatchObject({ date: "2026-03-20", method: "mwl", latitude: "0" });
    const monthly = monthlyParams(state, 2026, 3);
    expect(monthly).not.toHaveProperty("date");
    expect(monthly).toMatchObject({ year: 2026, month: 3, timezone: "UTC" });
  });

  it("rotates compass bearings into 0–360", () => {
    expect(compassRotation(-10)).toBe(350);
    expect(compassRotation(370)).toBe(10);
    expect(compassRotation("bad")).toBe(0);
  });

  it("finds the next prayer from ISO times", () => {
    const now = new Date("2026-03-20T10:00:00Z");
    const next = nextPrayer({
      fajr: "2026-03-20T05:00:00+00:00",
      dhuhr: "2026-03-20T12:10:00+00:00",
      asr: "2026-03-20T15:20:00+00:00",
      maghrib: "2026-03-20T18:10:00+00:00",
      isha: "2026-03-20T19:20:00+00:00",
    }, now);
    expect(next.key).toBe("dhuhr");
  });

  it("builds zakat and inheritance payloads with explicit defaults", () => {
    const zakat = zakatPayload({ currency: "usd", cash: "100", nisab_basis: "gold" });
    expect(zakat.currency).toBe("USD");
    expect(zakat.cash).toBe("100");
    expect(zakat.gold_price_per_gram).toBeNull();
    expect(zakat.rate).toBe("0.025");

    const inheritance = inheritancePayload({
      currency: "usd", deceased_sex: "female",
      heirs: { son: "2", daughter: "1" },
      circumstances: { other_relatives: true },
      estate: "1000",
    });
    expect(inheritance.currency).toBe("USD");
    expect(inheritance.heirs).toMatchObject({ son: 2, daughter: 1, husband: 0 });
    expect(inheritance.circumstances.other_relatives).toBe(true);
    expect(inheritance.circumstances.missing_person).toBe(false);
  });

  it("pads the Hijri month grid by weekday", () => {
    const cells = hijriMonthGrid([
      { hijri_day: 1, weekday_number: 2 },
      { hijri_day: 2, weekday_number: 3 },
    ]);
    expect(cells.slice(0, 2)).toEqual([null, null]);
    expect(cells[2].hijri_day).toBe(1);
  });
});