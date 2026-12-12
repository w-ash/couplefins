import { describe, expect, it } from "vitest";
import { makeChange } from "@/test/work-fixtures";
import {
  changeAuthor,
  changeState,
  changeWords,
  itemPath,
  settableStatuses,
} from "./work";

const names = new Map([
  ["p1", "Alice"],
  ["i1", "Build the shed"],
]);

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

describe("the decider in the change log", () => {
  const people = new Map([
    ["p1", "Alice"],
    ["p2", "Bob"],
  ]);

  it("words the rule in the change log", () => {
    expect(
      changeWords(
        { field: "decided_by", old_value: "both", new_value: "p1" },
        people,
      ),
    ).toBe("Who decides: both of us → Alice");
    expect(
      changeWords(
        { field: "decided_by", old_value: null, new_value: "not_recorded" },
        people,
      ),
    ).toBe("Who decides: not recorded");
  });
});

describe("changeState", () => {
  it("says who a held change waits on, and who settled one and how", () => {
    expect(changeState(makeChange(), names)).toBeNull();
    expect(
      changeState(makeChange({ state: "held", for_person_id: "p1" }), names),
    ).toBe("Held for Alice");
    expect(
      changeState(
        makeChange({
          state: "settled",
          settled_by_person_id: "p1",
          settled_outcome: "refused",
        }),
        names,
      ),
    ).toBe("Refused by Alice");
    expect(changeState(makeChange({ state: "undone" }), names)).toBe("Undone");
  });
});

describe("settableStatuses", () => {
  it("starts a new item Proposed, open, or on hold", () => {
    expect(settableStatuses("task", true)).toEqual([
      "proposed",
      "open",
      "on_hold",
    ]);
  });

  it("never offers done on a decision or an option", () => {
    expect(settableStatuses("decision", false)).toEqual([
      "proposed",
      "open",
      "on_hold",
      "dropped",
    ]);
    expect(settableStatuses("option", false)).not.toContain("done");
    expect(settableStatuses("task", false)).toContain("done");
  });
});
