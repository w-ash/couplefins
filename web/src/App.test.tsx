import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { ThemeProvider } from "@/components/ThemeProvider";
import { useIdentityStore } from "@/lib/identity";
import { ALICE } from "@/test/persons";
import { server } from "@/test/server";
import { createTestQueryClient } from "@/test/test-utils";
import { App } from "./App";

const meResponse = { ...ALICE, adjustment_account: "adj-1" };

const authPersons = [
  { name: "Alice", has_password: true },
  { name: "Bob", has_password: true },
];

function renderApp() {
  return render(
    <QueryClientProvider client={createTestQueryClient()}>
      <ThemeProvider>
        <App />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

function mockAuth401() {
  return http.get("/api/v1/auth/me", () =>
    HttpResponse.json(
      { error: { code: "AUTHENTICATION_ERROR", message: "Not authenticated" } },
      { status: 401 },
    ),
  );
}

describe("App auth gate", () => {
  beforeEach(() => {
    useIdentityStore.setState({
      currentPersonId: null,
      currentPersonName: null,
    });
  });

  it("shows SetupPage when no persons exist", async () => {
    server.use(
      mockAuth401(),
      http.get("/api/v1/auth/persons", () => HttpResponse.json([])),
    );
    renderApp();
    await waitFor(() => {
      expect(screen.getByText("Welcome to CoupleFins")).toBeInTheDocument();
    });
  });

  it("shows SetupPage when only one person exists", async () => {
    server.use(
      mockAuth401(),
      http.get("/api/v1/auth/persons", () =>
        HttpResponse.json([{ name: "Alice", has_password: true }]),
      ),
    );
    renderApp();
    await waitFor(() => {
      expect(screen.getByText("Welcome to CoupleFins")).toBeInTheDocument();
    });
  });

  it("shows LoginPage when persons exist with passwords", async () => {
    server.use(
      mockAuth401(),
      http.get("/api/v1/auth/persons", () => HttpResponse.json(authPersons)),
    );
    renderApp();
    await waitFor(() => {
      expect(screen.getByText("Welcome back")).toBeInTheDocument();
    });
    expect(screen.getByText("Alice")).toBeInTheDocument();
    expect(screen.getByText("Bob")).toBeInTheDocument();
  });

  it("keeps the login form and shows why a password was refused", async () => {
    server.use(
      mockAuth401(),
      http.get("/api/v1/auth/persons", () => HttpResponse.json(authPersons)),
      http.post("/api/v1/auth/login", () =>
        HttpResponse.json(
          {
            error: { code: "AUTHENTICATION_ERROR", message: "Wrong password" },
          },
          { status: 401 },
        ),
      ),
    );
    renderApp();
    await userEvent.click(await screen.findByRole("button", { name: /Alice/ }));
    await userEvent.type(
      screen.getByLabelText("Password", { exact: true }),
      "nope{Enter}",
    );
    expect(await screen.findByText("Wrong password")).toBeInTheDocument();
    expect(screen.getByText("Log in as Alice")).toBeInTheDocument();
  });

  it("shows SetInitialPasswordPage when persons have no passwords", async () => {
    server.use(
      mockAuth401(),
      http.get("/api/v1/auth/persons", () =>
        HttpResponse.json([
          { name: "Alice", has_password: false },
          { name: "Bob", has_password: false },
        ]),
      ),
    );
    renderApp();
    await waitFor(() => {
      expect(screen.getByText("Set Your Password")).toBeInTheDocument();
    });
  });

  it("shows app shell when authenticated", async () => {
    server.use(
      http.get("/api/v1/auth/me", () => HttpResponse.json(meResponse)),
      http.get("/api/v1/dashboard", () => HttpResponse.json({})),
      http.get("/api/v1/persons/", () => HttpResponse.json([])),
    );
    renderApp();
    await waitFor(() => {
      expect(screen.getByText("CoupleFins")).toBeInTheDocument();
    });
    expect(
      screen.getByRole("navigation", { name: "App navigation" }),
    ).toBeInTheDocument();
  });

  it("renders skip-to-content link in app shell", async () => {
    server.use(
      http.get("/api/v1/auth/me", () => HttpResponse.json(meResponse)),
      http.get("/api/v1/dashboard", () => HttpResponse.json({})),
      http.get("/api/v1/persons/", () => HttpResponse.json([])),
    );
    renderApp();
    await waitFor(() => {
      expect(screen.getByText("Skip to content")).toBeInTheDocument();
    });
    const link = screen.getByText("Skip to content");
    expect(link.tagName).toBe("A");
    expect(link).toHaveAttribute("href", "#main-content");
  });

  it("shows error state when /auth/me returns non-401 error", async () => {
    server.use(
      http.get("/api/v1/auth/me", () =>
        HttpResponse.json(
          {
            error: {
              code: "INTERNAL_ERROR",
              message: "Database unavailable",
            },
          },
          { status: 500 },
        ),
      ),
    );
    renderApp();
    await waitFor(() => {
      expect(
        screen.getByText("Could not connect to the server"),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Try Again")).toBeInTheDocument();
  });

  it("shows accessible loading state", () => {
    server.use(
      http.get("/api/v1/auth/me", async () => {
        await new Promise(() => {});
        return HttpResponse.json({});
      }),
    );
    renderApp();
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.getByText("Loading...")).toBeInTheDocument();
  });
});
