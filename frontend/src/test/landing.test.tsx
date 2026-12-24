import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "../App";

describe("public landing page", () => {
  it("is shown at / to signed-out visitors", async () => {
    window.history.pushState({}, "", "/");
    render(<App />);
    expect(await screen.findByRole("heading", { level: 1, name: /show us the damage/i })).toBeInTheDocument();
    const startLinks = screen.getAllByRole("link", { name: /start a claim/i });
    expect(startLinks[0]).toHaveAttribute("href", "/login?mode=register");
    expect(screen.getByText(/never approve a claim on their own/i)).toBeInTheDocument();
  });

  it("sends signed-out visitors to sign in for any other page", async () => {
    window.history.pushState({}, "", "/claims/4");
    render(<App />);
    expect(await screen.findByRole("button", { name: /sign in/i })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/login");
  });

  it("opens the registration form from the landing call to action", async () => {
    window.history.pushState({}, "", "/login?mode=register");
    render(<App />);
    expect(await screen.findByLabelText(/full name|name/i)).toBeInTheDocument();
  });
});
