import { afterEach, describe, expect, it } from "vitest";
import {
  currentRoute,
  HOME,
  lastTier,
  MONEY,
  menuPath,
  rememberTier,
  tierOf,
} from "./navigation";

describe("tierOf", () => {
  it.each([
    ["/", MONEY],
    ["/ownership", MONEY],
    ["/home", HOME],
    ["/home/projects/p1", HOME],
    ["/Home/Review", HOME],
    ["/home/phases/ph1", HOME],
    ["/homestead", undefined],
    ["/settings", undefined],
    ["/ask", undefined],
  ])("puts %s in its tier", (path, tier) => {
    expect(tierOf(path)).toBe(tier);
  });
});

describe("lastTier", () => {
  afterEach(() => sessionStorage.clear());

  it("is Money before any tier is remembered", () => {
    expect(lastTier()).toBe(MONEY);
  });

  it("is the tier remembered last", () => {
    rememberTier(HOME);
    expect(lastTier()).toBe(HOME);
    rememberTier(MONEY);
    expect(lastTier()).toBe(MONEY);
  });
});

describe("currentRoute", () => {
  it("picks the most specific route that holds the page", () => {
    expect(currentRoute(HOME.routes, "/home/review")?.label).toBe(
      "Agent changes",
    );
    expect(currentRoute(HOME.routes, "/home/decisions/d1")?.label).toBe(
      "Decisions",
    );
    expect(currentRoute(MONEY.routes, "/home")).toBeUndefined();
    expect(currentRoute(MONEY.routes, "/budget")?.label).toBe("Budget");
  });
});

describe("the Home menu", () => {
  it("a phase's page marks Projects", () => {
    expect(currentRoute(HOME.routes, menuPath("/home/phases/ph1"))?.label).toBe(
      "Projects",
    );
    expect(menuPath("/home/tasks/t1")).toBe("/home/tasks/t1");
  });
});

describe("rememberTier", () => {
  afterEach(() => sessionStorage.clear());

  it("keeps the tier in this tab's session storage", () => {
    rememberTier(HOME);
    expect(sessionStorage.getItem("couplefins:tier")).toBe(HOME.label);
  });
});
