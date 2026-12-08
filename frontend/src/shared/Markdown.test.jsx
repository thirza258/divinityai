import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import Markdown from "./Markdown";

describe("Markdown", () => {
  it("renders headings, bold text and bullets without raw HTML", () => {
    render(
      <Markdown text={"# Title\n\n## Section\n\nA **strong** claim [Q 1:1].\n\n- One\n- Two\n\n<script>alert(1)</script>"} />,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Title" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Section" })).toBeInTheDocument();
    expect(screen.getByText("strong").tagName).toBe("STRONG");
    expect(screen.getByText("[Q 1:1]")).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    // Raw HTML is text, never executed markup.
    expect(screen.getByText("<script>alert(1)</script>")).toBeInTheDocument();
    expect(document.querySelector("script")).toBeNull();
  });
});