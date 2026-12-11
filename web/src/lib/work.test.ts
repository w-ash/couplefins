import { describe, expect, it } from "vitest";
import { ApiError } from "@/api/client";
import {
  changeAuthor,
  changeWords,
  itemPath,
  refusalText,
  staleText,
  statusText,
} from "./work";

const names = new Map([
  ["p1", "Alice"],
  ["i1", "Build the shed"],
]);

describe("statusText", () => {
  it("names who set a status, from what, and when", () => {
    expect(
      statusText({
        status_by: "Alice",
        status_source: "email",
        status_at: "2026-12-03T12:00:00Z",
      }),
    ).toBe("Alice · email · Dec 3");
  });

  it("leaves out what it does not know", () => {
    expect(
      statusText({ status_by: "Bob", status_source: null, status_at: null }),
    ).toBe("Bob");
  });
});

describe("staleText", () => {
  it("says a stale status is so, in words", () => {
    expect(staleText(["no_news", "waiting_overdue"])).toBe(
      "May be out of date: no news for two weeks; waiting longer than expected",
    );
    expect(staleText([])).toBeNull();
  });
});

describe("changeWords", () => {
  it("hides refs: the ref field, and the values of a blocker link", () => {
    expect(
      changeWords({ field: "ref", old_value: null, new_value: "W-4" }, names),
    ).toBeNull();
    expect(
      changeWords(
        { field: "blocked_by", old_value: null, new_value: "W-2" },
        names,
      ),
    ).toBe("Blocker added");
    expect(
      changeWords(
        { field: "blocked_by", old_value: "W-2", new_value: null },
        names,
      ),
    ).toBe("Blocker removed");
  });

  it("names ids, labels statuses, and formats dates", () => {
    expect(
      changeWords(
        { field: "owner_person_id", old_value: null, new_value: "p1" },
        names,
      ),
    ).toBe("Owner: Alice");
    expect(
      changeWords(
        { field: "status", old_value: "open", new_value: "on_hold" },
        names,
      ),
    ).toBe("Status: Open → On hold");
    expect(
      changeWords(
        { field: "finish", old_value: "2026-12-20", new_value: "2027-01-05" },
        names,
      ),
    ).toBe("Finish date: Dec 20 → Jan 5");
  });

  it("skips the empty fields a new record lists", () => {
    expect(
      changeWords({ field: "notes", old_value: null, new_value: "" }, names),
    ).toBeNull();
  });
});

describe("changeAuthor", () => {
  it("is a person's name, else the agent's token name", () => {
    expect(
      changeAuthor(
        {
          person_id: "p1",
          token_name: null,
          agent_label: null,
          actor_kind: "person",
        },
        names,
      ),
    ).toBe("Alice");
    expect(
      changeAuthor(
        {
          person_id: null,
          token_name: "checker",
          agent_label: null,
          actor_kind: "agent",
        },
        names,
      ),
    ).toBe("checker");
  });

  it("names an agent's label beside its token as self-declared", () => {
    expect(
      changeAuthor(
        {
          person_id: null,
          token_name: "agents",
          agent_label: "morning-check",
          actor_kind: "agent",
        },
        names,
      ),
    ).toBe("agents (self-declared: morning-check)");
  });
});

describe("refusalText", () => {
  it("shows a rule's message, and a loop in words without refs", () => {
    expect(
      refusalText(
        new ApiError(
          422,
          "CONSTRAINT",
          "An open project or decision needs an owner",
        ),
        "x",
      ),
    ).toBe("An open project or decision needs an owner");
    const loop = refusalText(
      new ApiError(422, "LOOP", "That would make a loop: W-1 -> W-3"),
      "x",
    );
    expect(loop).toMatch(/^That would make a loop/);
    expect(loop).not.toMatch(/W-\d/);
    expect(refusalText(new Error("boom"), "Could not save")).toBe(
      "Could not save",
    );
  });
});

describe("itemPath", () => {
  it("opens projects and decisions on their pages, other work at its row on its project's", () => {
    expect(itemPath({ id: "a", type: "project" })).toBe("/work/projects/a");
    expect(itemPath({ id: "b", type: "decision" })).toBe("/work/decisions/b");
    expect(itemPath({ id: "c", type: "task", project_id: "a" })).toBe(
      "/work/projects/a#item-c",
    );
    expect(itemPath({ id: "d", type: "task" })).toBeNull();
  });
});
