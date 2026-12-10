import { HttpResponse, http } from "msw";
import { Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import type { AreaViewResponse } from "@/api/generated/model";
import { server } from "@/test/server";
import { renderWithProviders, screen, within } from "@/test/test-utils";
import { NO_AREAS, serveWork } from "@/test/work-fixtures";
import { makeAreaTrends } from "@/test/work-visual-fixtures";
import { WorkAreasPage } from "./WorkAreasPage";

function renderAreas(trends = makeAreaTrends()) {
  server.use(
    http.get("/api/v1/work/areas/trends", () => HttpResponse.json(trends)),
    http.get("/api/v1/work/areas", () => HttpResponse.json(NO_AREAS)),
  );
  return renderWithProviders(
    <Routes>
      <Route path="/work/areas" element={<WorkAreasPage />} />
    </Routes>,
    { routerProps: { initialEntries: ["/work/areas"] } },
  );
}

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
  it("lists one row per dated snapshot, with its figures", async () => {
    renderAreas();
    const yard = await screen.findByRole("region", { name: "Yard" });
    const rows = within(yard).getAllByRole("row", { hidden: true }).slice(1);
    expect(rows.map((r) => r.textContent)).toEqual([
      "Nov 1$10,000.00$1,000.00$9,800.00Within budget",
      "Nov 15$10,000.00$2,500.50$10,300.00Up to 5% over",
      "Dec 1$10,000.00$4,000.00$10,700.005–10% over",
    ]);
    expect(yard).toHaveTextContent("From the plan model, as of Dec 1");
  });

  it("puts a forecast 7% over budget in the 5-10% band", async () => {
    renderAreas();
    const yard = await screen.findByRole("region", { name: "Yard" });
    expect(yard).toHaveTextContent("Forecast 7.0% over budget");
    expect(within(yard).getAllByText("5–10% over")[0]).toBeInTheDocument();
    const kitchen = screen.getByRole("region", { name: "Kitchen" });
    expect(kitchen).toHaveTextContent("Within budget");
    expect(kitchen).toHaveTextContent("Forecast 4.0% under budget");
  });

  it("says when the plan model has sent nothing", async () => {
    renderAreas([]);
    expect(
      await screen.findByText(/No figures from the plan model yet/),
    ).toBeInTheDocument();
    expect(screen.getByText(/No trend yet/)).toBeInTheDocument();
  });
});

describe("WorkAreasPage plan figures", () => {
  it("shows each area's figures as the newest snapshot sends them, labeled with its date", async () => {
    serveWork({ areas: AREAS });
    server.use(
      http.get("/api/v1/work/areas/trends", () => HttpResponse.json([])),
    );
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
    server.use(
      http.get("/api/v1/work/areas/trends", () => HttpResponse.json([])),
    );
    renderWithProviders(<WorkAreasPage />);

    expect(
      await screen.findByText(/No figures from the plan model yet/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/as of/)).not.toBeInTheDocument();
    expect(
      screen.queryByRole("listitem", { name: "Yard" }),
    ).not.toBeInTheDocument();
  });
});
