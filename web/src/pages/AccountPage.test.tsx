import { describe, expect, it } from "vitest";
import { getHealthCheckMockHandler } from "@/api/generated/health/health.msw";
import { server } from "@/test/server";
import { renderWithProviders, screen, waitFor } from "@/test/test-utils";
import { AccountPage } from "./AccountPage";

const HEALTH = {
  status: "ok",
  version: "1.1.0",
  schema_version: "0004",
  schema_current: "0004",
  schema_ok: true,
  database_host: "localhost",
  database_mode: "Local PostgreSQL",
  tracker_open: true,
};

describe("AccountPage", () => {
  it("offers a chat personality only when the server has chat", async () => {
    server.use(getHealthCheckMockHandler({ ...HEALTH, chat_available: true }));
    const { unmount } = renderWithProviders(<AccountPage />);
    expect(
      await screen.findByRole("region", { name: "Chat personality" }),
    ).toBeInTheDocument();
    unmount();

    server.use(getHealthCheckMockHandler({ ...HEALTH, chat_available: false }));
    renderWithProviders(<AccountPage />);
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
});
