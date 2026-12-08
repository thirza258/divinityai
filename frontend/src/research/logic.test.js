import { describe, expect, it } from "vitest";
import {
  budgetPayload, formatCounts, isTaskActive, isTaskRunning, parseSubQuestions,
  planText, reportExportHref, shortExcerpt,
} from "./logic";

describe("research logic", () => {
  it("parses and caps sub-questions", () => {
    expect(parseSubQuestions(" one \n\n two\nthree\nfour\nfive\nsix\nseven ")).toEqual([
      "one", "two", "three", "four", "five", "six",
    ]);
    expect(planText({ sub_questions: ["a", "b"] })).toBe("a\nb");
  });

  it("normalises budget values", () => {
    expect(budgetPayload({ maxSeconds: "90", maxLlmCalls: "", maxSources: "0", maxSubquestions: "3" }))
      .toEqual({ max_seconds: 90, max_llm_calls: 4, max_sources: 24, max_subquestions: 3 });
  });

  it("describes task state", () => {
    expect(isTaskActive({ status: "running" })).toBe(true);
    expect(isTaskRunning({ status: "completed" })).toBe(false);
    expect(isTaskActive(null)).toBe(false);
  });

  it("builds export links and excerpts", () => {
    expect(reportExportHref("ws", "report", "pdf"))
      .toBe("/api/v1/research/reports/ws/report/export/?format=pdf");
    expect(shortExcerpt("a".repeat(300), 10)).toBe("aaaaaaaaa…");
    expect(formatCounts({ sources: 1, notes: 2, tasks: 3, reports: 4 }))
      .toBe("1 sources · 2 notes · 3 tasks · 4 reports");
  });
});