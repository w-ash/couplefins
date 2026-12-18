import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { getHealthCheckMockHandler } from "@/api/generated/health/health.msw";
import { useIdentityStore } from "@/lib/identity";
import { ALICE, ALICE_ID, BOB } from "@/test/persons";
import { server } from "@/test/server";
import { renderWithProviders, screen, waitFor } from "@/test/test-utils";
import { SettingsPage } from "./SettingsPage";

const persons = [{ ...ALICE, adjustment_account: "Alice Adj" }, BOB];

const HEALTH = {
  status: "ok",
  version: "1.1.0",
  schema_version: "0004",
  schema_current: "0004",
  schema_ok: true,
  database_host: "localhost",
  database_mode: "Local PostgreSQL",
};

describe("SettingsPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({
      currentPersonId: ALICE_ID,
      currentPersonName: "Alice",
    });
    server.use(
      http.get("/api/v1/persons/", () => HttpResponse.json(persons)),
      getHealthCheckMockHandler({ ...HEALTH, chat_available: false }),
    );
  });

  it("renders the settings heading", () => {
    renderWithProviders(<SettingsPage />);
    expect(
      screen.getByRole("heading", { name: "Settings" }),
    ).toBeInTheDocument();
  });

  it("holds the account, the people, the tokens, and the system, in that order", async () => {
    renderWithProviders(<SettingsPage />);

    await waitFor(() => {
      expect(
        screen
          .getAllByRole("region")
          .map((section) => section.getAttribute("aria-labelledby")),
      ).toEqual([
        "account-appearance",
        "account-security",
        "account-export",
        "settings-people",
        "settings-tokens",
        "settings-system",
      ]);
    });
  });

  it("renders the people section with adjustment account settings", async () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByRole("heading", { name: "People" })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText("Alice").length).toBeGreaterThan(0);
      expect(screen.getAllByText("Bob").length).toBeGreaterThan(0);
    });
  });

  it("offers a chat personality only when the server has chat", async () => {
    server.use(getHealthCheckMockHandler({ ...HEALTH, chat_available: true }));
    const { unmount } = renderWithProviders(<SettingsPage />);
    expect(
      await screen.findByRole("region", { name: "Chat personality" }),
    ).toBeInTheDocument();
    unmount();

    server.use(getHealthCheckMockHandler({ ...HEALTH, chat_available: false }));
    renderWithProviders(<SettingsPage />);
    await waitFor(() =>
      expect(
        screen.getByRole("region", { name: "Security" }),
      ).toBeInTheDocument(),
    );
    // Give the health check time to answer before checking it stays out.
    await new Promise((r) => setTimeout(r, 50));
    expect(
      screen.queryByRole("region", { name: "Chat personality" }),
    ).toBeNull();
  });

  it("shows database info in system section", async () => {
    renderWithProviders(<SettingsPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "System" }),
      ).toBeInTheDocument();
      expect(screen.getByText("Local PostgreSQL")).toBeInTheDocument();
      expect(screen.getByText("localhost")).toBeInTheDocument();
    });
  });
});
