import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import {
  getGetMeMockHandler,
  getListAuthProvidersMockHandler,
} from "@/api/generated/auth/auth.msw";
import type { PersonResponse } from "@/api/generated/model";
import { LoginPage } from "@/pages/LoginPage";
import { server } from "@/test/server";
import { renderWithProviders, screen, userEvent } from "@/test/test-utils";
import { AccountSettings } from "./AccountSettings";

const alice: PersonResponse = {
  id: "p1",
  name: "Alice",
  adjustment_account: "",
  theme_preference: "system",
  chat_voice: "fiona",
  apple_linked: false,
};

const persons = [
  { name: "Alice", has_password: true },
  { name: "Bob", has_password: true },
];

function mockApple(enabled: boolean, me: PersonResponse = alice) {
  server.use(
    getListAuthProvidersMockHandler({ apple: enabled }),
    getGetMeMockHandler(me),
    http.get("*/api/v1/persons", () => HttpResponse.json([alice])),
  );
}

afterEach(() => {
  window.history.replaceState(null, "", "/");
});

describe("LoginPage with Sign in with Apple", () => {
  it("offers Apple when the server has it configured", async () => {
    mockApple(true);
    renderWithProviders(<LoginPage persons={persons} onSuccess={() => {}} />);
    expect(
      await screen.findByRole("button", { name: "Sign in with Apple" }),
    ).toBeInTheDocument();
  });

  it("hides Apple when the server does not have it", async () => {
    mockApple(false);
    renderWithProviders(<LoginPage persons={persons} onSuccess={() => {}} />);
    await screen.findByText("Alice");
    expect(
      screen.queryByRole("button", { name: "Sign in with Apple" }),
    ).not.toBeInTheDocument();
  });

  it("explains an Apple ID that is not linked, then clears the URL", async () => {
    mockApple(true);
    window.history.replaceState(null, "", "/?apple=not_linked");
    renderWithProviders(<LoginPage persons={persons} onSuccess={() => {}} />);
    expect(
      await screen.findByText(/That Apple ID isn't linked yet/),
    ).toBeInTheDocument();
    expect(window.location.search).toBe("");
  });

  it("says nothing when the person cancelled at Apple", async () => {
    mockApple(true);
    window.history.replaceState(null, "", "/?apple=cancelled");
    renderWithProviders(<LoginPage persons={persons} onSuccess={() => {}} />);
    await screen.findByRole("button", { name: "Sign in with Apple" });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByText(/Apple ID isn't linked/)).not.toBeInTheDocument();
  });
});

describe("AccountSettings Apple ID section", () => {
  it("offers to link when no Apple ID is linked", async () => {
    mockApple(true);
    renderWithProviders(<AccountSettings />);
    expect(
      await screen.findByRole("button", { name: "Link Apple ID" }),
    ).toBeInTheDocument();
  });

  it("is absent when Apple is not configured", async () => {
    mockApple(false);
    renderWithProviders(<AccountSettings />);
    await screen.findByText("Change my password");
    expect(screen.queryByText("Sign in with Apple")).not.toBeInTheDocument();
  });

  it("confirms a fresh link and unlinks on request", async () => {
    let linked = true;
    server.use(
      getListAuthProvidersMockHandler({ apple: true }),
      http.get("*/api/v1/auth/me", () =>
        HttpResponse.json({ ...alice, apple_linked: linked }),
      ),
      http.delete("*/api/v1/auth/apple", () => {
        linked = false;
        return HttpResponse.json({ ...alice, apple_linked: false });
      }),
      http.get("*/api/v1/persons", () => HttpResponse.json([alice])),
    );
    window.history.replaceState(null, "", "/account?apple=linked");
    renderWithProviders(<AccountSettings />);

    expect(await screen.findByText("Apple ID linked.")).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Unlink Apple ID" }),
    );
    expect(
      await screen.findByRole("button", { name: "Link Apple ID" }),
    ).toBeInTheDocument();
  });

  it("explains an Apple ID already linked to the partner", async () => {
    mockApple(true);
    window.history.replaceState(null, "", "/account?apple=taken");
    renderWithProviders(<AccountSettings />);
    expect(
      await screen.findByText(/already linked to your partner/),
    ).toBeInTheDocument();
  });
});
