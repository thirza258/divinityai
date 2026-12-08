import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mockApi } from "../library/test-utils";
import Learn from "./Learn";

describe("Learn page", () => {
  it("renders the public Arabic tools by default", async () => {
    mockApi({ "GET /learning/arabic/roots": { roots: ["كتب"], disclaimer: "test" } });
    render(<Learn />);
    expect(await screen.findByText("Analyze an Arabic word")).toBeInTheDocument();
    expect(screen.getByText("Root explorer")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "كتب" })).toBeInTheDocument();
  });
});