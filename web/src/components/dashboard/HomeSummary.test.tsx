import { describe, expect, it } from "vitest";
import { getGetHomeSummaryMockHandler } from "@/api/generated/home/home.msw";
import { server } from "@/test/server";
import { renderWithProviders, screen } from "@/test/test-utils";
import { HomeSummary } from "./HomeSummary";

describe("HomeSummary", () => {
  it("counts what needs you and shows the line that leads, linked to Home", async () => {
    server.use(
      getGetHomeSummaryMockHandler({
        needs_you: 3,
        lead: {
          title: "Pour the pad",
          meta: "Build the shed · Due Dec 20",
          late: true,
        },
      }),
    );
    renderWithProviders(<HomeSummary />);
    const link = await screen.findByRole("link", { name: /Needs you · 3/ });
    expect(link).toHaveAttribute("href", "/home");
    expect(link).toHaveTextContent("Pour the pad");
    expect(link).toHaveTextContent("Build the shed · Due Dec 20");
    expect(link).toHaveTextContent("Late");
  });

  it("says when nothing needs you", async () => {
    renderWithProviders(<HomeSummary />);
    expect(
      await screen.findByRole("link", { name: /Nothing needs you/ }),
    ).toHaveAttribute("href", "/home");
  });
});
