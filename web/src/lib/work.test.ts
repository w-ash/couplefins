import { describe, expect, it } from "vitest";
import { makeChange, makeItem } from "@/test/work-fixtures";
import {
  changeAuthor,
  changeWords,
  deciderText,
  itemPath,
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

describe("deciderText", () => {
  const people = new Map([
    ["p1", "Alice"],
    ["p2", "Bob"],
  ]);
  const decision = (
    status: "open" | "decided" | "final",
    decided_by: string | null,
  ) => makeItem({ type: "decision", pick: "one", status, decided_by });
  const settled = (person_id: string | null, new_value = "final") =>
    makeChange({
      field: "status",
      new_value,
      person_id,
      actor_kind: person_id ? "person" : "import",
    });

  it("says who decides an open decision, by its rule", () => {
    expect(deciderText(decision("open", null), [], people)).toBe(
      "Either of us decides",
    );
    expect(deciderText(decision("open", "both"), [], people)).toBe(
      "Both of us decide",
    );
    expect(deciderText(decision("open", "p2"), [], people)).toBe("Bob decides");
    expect(deciderText(decision("open", "not_recorded"), [], people)).toBe(
      "Either of us decides",
    );
  });

  it("says who decided a settled decision, from its history", () => {
    expect(deciderText(decision("final", null), [settled("p1")], people)).toBe(
      "Decided by Alice",
    );
    expect(
      deciderText(
        decision("final", "both"),
        [settled("p2"), settled("p1", "decided")],
        people,
      ),
    ).toBe("Decided by both of us");
    expect(
      deciderText(
        decision("decided", null),
        [settled("p2", "decided"), settled("p1", "open"), settled("p1")],
        people,
      ),
    ).toBe("Decided by Bob");
  });

  it("says the decider was not recorded when no person's choice is on record", () => {
    expect(
      deciderText(decision("final", "not_recorded"), [settled(null)], people),
    ).toBe("Decider not recorded");
    expect(deciderText(decision("decided", null), [], people)).toBe(
      "Decider not recorded",
    );
  });

  it("waits for the history of a settled decision", () => {
    expect(deciderText(decision("final", null), undefined, people)).toBeNull();
  });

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
