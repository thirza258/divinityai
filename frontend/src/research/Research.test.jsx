import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mockApi } from "../library/test-utils";
import Research from "./Research";

describe("Research page", () => {
  it("asks an anonymous visitor to sign in and still renders navigation", async () => {
    mockApi();
    render(<Research />);
    expect(await screen.findByText(/Sign in to use research workspaces/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Learn" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Sign in" }).length).toBeGreaterThan(0);
  });
});