import { describe, expect, it } from "vitest";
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
});
