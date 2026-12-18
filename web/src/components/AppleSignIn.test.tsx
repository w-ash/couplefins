import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import {
  getGetMeMockHandler,
  getListAuthProvidersMockHandler,
} from "@/api/generated/auth/auth.msw";
import type { PersonResponse } from "@/api/generated/model";
import { LoginPage } from "@/pages/LoginPage";
import { ALICE } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  within,
} from "@/test/test-utils";
import { AccountSettings } from "./AccountSettings";

const persons = [{ name: "Alice" }, { name: "Bob" }];

function mockApple(enabled: boolean, me: PersonResponse = ALICE) {
  server.use(
    getListAuthProvidersMockHandler({ apple: enabled }),
    getGetMeMockHandler(me),
    http.get("*/api/v1/persons", () => HttpResponse.json([ALICE])),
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
      await screen.findByText(
        "That Apple ID isn't linked yet. Log in with your password, then link it in Settings, under Security.",
      ),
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
  it("links only after my password, then opens Apple", async () => {
    mockApple(true);
    let sent: unknown;
    server.use(
      http.post("/api/v1/auth/apple/link", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ url: "https://appleid.apple.com/auth" });
      }),
    );
    renderWithProviders(<AccountSettings />);
    const link = await screen.findByRole("button", { name: "Link Apple ID" });
    expect(link).toBeDisabled();
    const form = link.closest("form") as HTMLElement;
    await userEvent.type(
      within(form).getByLabelText("Your password"),
      "mine1234",
    );
    await userEvent.click(link);
    // jsdom does not navigate; the button stays busy while the window leaves.
    expect(await screen.findByText("Opening Apple...")).toBeInTheDocument();
    expect(sent).toEqual({ current_password: "mine1234" });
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
        HttpResponse.json({ ...ALICE, apple_linked: linked }),
      ),
      http.delete("*/api/v1/auth/apple", () => {
        linked = false;
        return HttpResponse.json({ ...ALICE, apple_linked: false });
      }),
      http.get("*/api/v1/persons", () => HttpResponse.json([ALICE])),
    );
    window.history.replaceState(null, "", "/settings?apple=linked");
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
    window.history.replaceState(null, "", "/settings?apple=taken");
    renderWithProviders(<AccountSettings />);
    expect(
      await screen.findByText(/already linked to your partner/),
    ).toBeInTheDocument();
  });
});
