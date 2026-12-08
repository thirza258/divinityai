import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import AppHeader from "./AppHeader";

describe("AppHeader", () => {
  it("shows platform navigation and marks the current section", () => {
    render(<AppHeader section="research" user={null} sessionState="ready" onSignIn={() => {}} onSignOut={() => {}} />);
    const links = screen.getAllByRole("link").map((link) => link.getAttribute("href"));
    expect(links).toEqual(expect.arrayContaining([
      "/chat.html", "/library.html#/quran", "/research.html", "/learn.html", "/tools.html",
    ]));
    expect(screen.getByRole("link", { name: "Research" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });

  it("offers sign out for a signed-in user", async () => {
    const onSignOut = vi.fn();
    const user = userEvent.setup();
    render(
      <AppHeader
        section="learn" user={{ id: 1, name: "Test Reader" }} sessionState="ready"
        onSignIn={() => {}} onSignOut={onSignOut}
      />,
    );
    expect(screen.getByRole("link", { name: "Test Reader" })).toHaveAttribute("href", "/account.html");
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(onSignOut).toHaveBeenCalledOnce();
  });
});