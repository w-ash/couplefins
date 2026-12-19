import type { FirstViewLine } from "@/api/generated/model";

/** A first view line: a task due on a project. */
export function makeLine(
  overrides: Partial<FirstViewLine> = {},
): FirstViewLine {
  return {
    id: "10000000-0000-0000-0000-000000000002",
    type: "task",
    title: "Pour the pad",
    project_id: "10000000-0000-0000-0000-000000000001",
    status: "open",
    meta: "Build the shed · Due Dec 20",
    late: false,
    badge: null,
    waits: null,
    after: null,
    asked: null,
    flag: null,
    status_note: null,
    can_mark_done: true,
    can_answer: false,
    ...overrides,
  };
}
