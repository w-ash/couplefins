import { describe, expect, it } from "vitest";
import type { AreaViewResponse } from "@/api/generated/model";
import { renderWithProviders, screen, within } from "@/test/test-utils";
import { serveWork } from "@/test/work-fixtures";
import { WorkAreasPage } from "./WorkAreasPage";

const AREAS: AreaViewResponse = {
  as_of: "2026-12-01",
  areas: [
    {
      area_key: "yard",
      name: "Yard",
      budget: "10000.00",
      committed: "2500.50",
      forecast: "10700.00",
      spent: null,
      open_items: 3,
    },
    {
      area_key: "kitchen",
      name: "Kitchen",
      budget: "24000.00",
      committed: null,
      forecast: "22000.00",
      spent: "1250.00",
      open_items: 1,
    },
  ],
};

function figure(area: HTMLElement, label: string): string | null {
  return within(area).getByText(label).nextElementSibling?.textContent ?? null;
}

describe("WorkAreasPage", () => {
  it("shows each area's figures as the newest snapshot sends them, labeled with its date", async () => {
    serveWork({ areas: AREAS });
    renderWithProviders(<WorkAreasPage />);

    const yard = await screen.findByRole("listitem", { name: "Yard" });
    expect(figure(yard, "Budget")).toBe("$10,000.00");
    expect(figure(yard, "Committed")).toBe("$2,500.50");
    expect(figure(yard, "Forecast")).toBe("$10,700.00");
    expect(within(yard).queryByText("Spent")).not.toBeInTheDocument();
    expect(yard).toHaveTextContent("3 open items");

    const kitchen = screen.getByRole("listitem", { name: "Kitchen" });
    expect(figure(kitchen, "Committed")).toBe("—");
    expect(figure(kitchen, "Spent")).toBe("$1,250.00");
    expect(kitchen).toHaveTextContent("1 open item");

    expect(
      screen.getByText("From the plan model, as of Dec 1, 2026"),
    ).toBeInTheDocument();
  });

  it("says so when the plan model has sent nothing yet", async () => {
    serveWork();
    renderWithProviders(<WorkAreasPage />);

    expect(
      await screen.findByText(/No figures from the plan model yet/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/as of/)).not.toBeInTheDocument();
    expect(screen.queryByRole("listitem")).not.toBeInTheDocument();
  });
});
