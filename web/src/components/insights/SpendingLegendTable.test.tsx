import { describe, expect, it, vi } from "vitest";
import {
  buildCategorySlices,
  buildGroupSlices,
  foldSlices,
} from "@/lib/spending-flow";
import { cell, MONTH_FLOW, makeFlowContext } from "@/test/insights-fixtures";
import { renderWithProviders, screen, userEvent } from "@/test/test-utils";
import { SpendingLegendTable } from "./SpendingLegendTable";

const ctx = makeFlowContext();

describe("SpendingLegendTable", () => {
  it("renders rows with amounts, shares, and links", () => {
    renderWithProviders(
      <SpendingLegendTable
        slices={buildGroupSlices(MONTH_FLOW.cells, ctx)}
        drill={() => null}
      />,
    );
    expect(screen.getByRole("link", { name: /Travel/ })).toHaveAttribute(
      "href",
      "/transactions?year=2026&month=2&scope=household&cat=Flights",
    );
    expect(screen.getByText("$200.00")).toBeInTheDocument();
    expect(screen.getByText("31%")).toBeInTheDocument();
  });

  it("drills a row that has a breakdown", async () => {
    const open = vi.fn();
    renderWithProviders(
      <SpendingLegendTable
        slices={buildGroupSlices(MONTH_FLOW.cells, ctx)}
        drill={(slice) => (slice.name === "Travel" ? open : null)}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: /Travel/ }));
    expect(open).toHaveBeenCalled();
    expect(screen.getByRole("link", { name: /Food & Dining/ })).toBeVisible();
  });

  it("expands Everything else to show its members and a link", async () => {
    const cells = Array.from({ length: 11 }, (_, i) =>
      cell({ category: `Cat ${i}`, amount: 100 - i }),
    );
    const slices = foldSlices(buildCategorySlices(cells, ctx), ctx);
    renderWithProviders(
      <SpendingLegendTable slices={slices} drill={() => null} />,
    );
    const toggle = screen.getByRole("button", {
      name: /Everything else \(3\)/,
    });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(toggle);
    expect(screen.getByText(/Cat 8, Cat 9, Cat 10/)).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "View transactions" }),
    ).toHaveAttribute(
      "href",
      "/transactions?year=2026&month=2&scope=household&cat=Cat+8&cat=Cat+9&cat=Cat+10",
    );
  });
});
