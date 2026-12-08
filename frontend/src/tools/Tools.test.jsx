import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mockApi } from "../library/test-utils";
import Tools from "./Tools";

describe("Tools page", () => {
  it("waits for configuration and then shows the prayer form", async () => {
    mockApi({
      "GET /utilities/config": {
        inheritance: { enabled: false, status: "disabled for review", review_status: "unreviewed" },
        prayer: { methods: [{ key: "mwl", name: "Muslim World League" }] },
        qibla: { note: "note" },
        hijri: { conventions: [{ key: "islamic-civil", name: "Tabular", available: true }] },
        zakat: { defaults: { nisab_gold_grams: "85", nisab_silver_grams: "595", rate: "0.025" } },
      },
    });
    render(<Tools />);
    expect(await screen.findByText("Daily prayer times")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Calculate times" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Inheritance" })).toBeInTheDocument();
  });
});