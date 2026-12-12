import { describe, expect, it } from "vitest";
import { getHealthCheckMockHandler } from "@/api/generated/health/health.msw";
import { getGetWorkSummaryMockHandler } from "@/api/generated/work/work.msw";
import { server } from "@/test/server";
import { renderWithProviders, screen } from "@/test/test-utils";
import { makeLine } from "@/test/work-fixtures";
import { WorkSummary } from "./WorkSummary";

describe("WorkSummary", () => {
  it("counts what needs you and shows the line that leads, linked to Work", async () => {
    server.use(
      getGetWorkSummaryMockHandler({
        needs_you: 3,
        lead: makeLine({ late: true, badge: "Late" }),
      }),
    );
    renderWithProviders(<WorkSummary />);
    const link = await screen.findByRole("link", { name: /Needs you · 3/ });
    expect(link).toHaveAttribute("href", "/work");
    expect(link).toHaveTextContent("Pour the pad");
    expect(link).toHaveTextContent("Build the shed · Due Dec 20");
    expect(link).toHaveTextContent("Late");
  });

  it("says when nothing needs you", async () => {
    renderWithProviders(<WorkSummary />);
    expect(
      await screen.findByRole("link", { name: /Nothing needs you/ }),
    ).toHaveAttribute("href", "/work");
  });

  it("is absent while the tracker is closed", async () => {
    server.use(
      getHealthCheckMockHandler({
        status: "ok",
        version: "1.1.0",
        schema_version: "0004",
        schema_current: "0004",
        schema_ok: true,
        database_host: "localhost",
        database_mode: "Local PostgreSQL",
        chat_available: false,
        tracker_open: false,
      }),
    );
    renderWithProviders(<WorkSummary />);
    // Give the health check time to answer before checking Work stays out.
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByRole("region", { name: "Work" })).toBeNull();
  });
});
