import { describe, expect, it } from "vitest";
import { currentRoute, HOME, MONEY, tierOf } from "./navigation";

describe("tierOf", () => {
  it.each([
    ["/", MONEY],
    ["/ownership", MONEY],
    ["/settings", MONEY],
    ["/ask", MONEY],
    ["/work", HOME],
    ["/work/projects/p1", HOME],
    ["/Work/Review", HOME],
    ["/workshop", MONEY],
  ])("puts %s in its tier", (path, tier) => {
    expect(tierOf(path)).toBe(tier);
  });
});

describe("currentRoute", () => {
  it("picks the most specific route that holds the page", () => {
    expect(currentRoute(HOME.routes, "/work/review")?.label).toBe(
      "Agent changes",
    );
    expect(currentRoute(HOME.routes, "/work/decisions/d1")?.label).toBe(
      "Overview",
    );
    expect(currentRoute(MONEY.routes, "/work")).toBeUndefined();
    expect(currentRoute(MONEY.routes, "/budget")?.label).toBe("Budget");
  });
});
