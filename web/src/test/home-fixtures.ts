import type { FirstViewLine } from "@/api/generated/model";

/** A first view line: a task due on a project. */
export function makeLine(
  overrides: Partial<FirstViewLine> = {},
): FirstViewLine {
  return {
    title: "Pour the pad",
    meta: "Build the shed · Due Dec 20",
    late: false,
    ...overrides,
  };
}
