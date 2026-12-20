import { describe, expect, it } from "vitest";
import type { RowOut } from "@/api/generated/model";
import { listRead } from "@/test/home/builders";
import { rowTitle } from "./cells";
import {
  blockOf,
  type DrawnGroup,
  dropMove,
  placeOf,
  rowMoves,
} from "./reorder";

/** A list of the house as the table draws it at rest: its leaf groups that have rows. */
function drawn(
  kind: "projects" | "tasks",
  folded: string[] = [],
  empties = false,
): DrawnGroup[] {
  const { groups, rows } = listRead(kind);
  const label = (key: string | null) =>
    groups.find((g) => g.key === key)?.label ?? "";
  return groups
    .filter((g) => kind === "tasks" || g.parent_key)
    .map((group) => ({
      group,
      name: group.parent_key
        ? `${label(group.parent_key)} · ${group.label}`
        : group.label,
      rows: rows.filter((r) => r.group_key === group.key),
      folded: folded.includes(label(group.parent_key) || group.label),
    }))
    .filter((g) => empties || g.rows.length > 0);
}

const projects = drawn("projects", [], true);
const tasks = drawn("tasks");

function at(groups: DrawnGroup[], title: string): [RowOut, DrawnGroup] {
  for (const group of groups) {
    const row = group.rows.find((r) => rowTitle(r) === title);
    if (row) return [row, group];
  }
  throw new Error(`no row ${title}`);
}
const named = (groups: DrawnGroup[], name: string) => {
  const group = groups.find((g) => g.name === name);
  if (!group) throw new Error(`no group ${name}`);
  return group;
};

describe("a drop", () => {
  const [roof] = at(projects, "Roof");
  const [kitchen, should] = at(projects, "Kitchen");
  const [utilities] = at(projects, "Utilities and accounts");

  it("a drop on a row's upper half sends before_id, on its lower half after_id", () => {
    expect(dropMove(roof, should, kitchen, true)).toEqual({
      request: { group: kitchen.reorder_group, before_id: kitchen.id },
      to: { group: should.group.key, beforeId: kitchen.id },
      into: "Move-in · Should",
    });
    expect(dropMove(roof, should, kitchen, false)).toEqual({
      request: { group: kitchen.reorder_group, after_id: kitchen.id },
      to: { group: should.group.key, beforeId: utilities.id },
      into: "Move-in · Should",
    });
  });

  it("on a header goes last in its group, an empty one too", () => {
    const wont = named(projects, "Close · Won't");
    expect(dropMove(roof, wont)).toEqual({
      request: { group: wont.group.reorder_group },
      to: { group: wont.group.key },
      into: "Close · Won't",
    });
  });

  it("a step dropped on a project row sends its child_reorder_group", () => {
    const [step] = at(tasks, "Book a start date");
    expect(dropMove(step, should, kitchen, true)).toEqual({
      request: { group: kitchen.child_reorder_group },
      to: { group: kitchen.id },
      into: "Kitchen",
    });
  });

  it("a step is not taken by a priority group, nor a project by a step", () => {
    const [step, steps] = at(tasks, "Book a start date");
    expect(dropMove(step, should)).toBeNull();
    expect(dropMove(roof, steps, step, true)).toBeNull();
    expect(dropMove(roof, steps)).toBeNull();
  });

  it("is none on the row itself, or on a settled step", () => {
    const [step, steps] = at(tasks, "Book a start date");
    const [done] = at(tasks, "Get three roof quotes");
    expect(dropMove(step, steps, step, true)).toBeNull();
    expect(dropMove(step, steps, done, true)).toBeNull();
  });

  it("after a step with steps of its own shows under them, where the server puts it", () => {
    const [first, group] = at(tasks, "Pack the books and the kitchen");
    const [beside, under, next] = group.rows.slice(1);
    const nested = { ...under, reorder_group: null };
    const rows = [first, beside, nested, next];
    expect(dropMove(first, { ...group, rows }, beside, false)?.to).toEqual({
      group: group.group.key,
      beforeId: next.id,
    });
    expect(blockOf(beside.id, rows)).toEqual([beside.id, nested.id]);
    expect(blockOf(next.id, rows)).toEqual([next.id]);
    expect(placeOf(beside, { ...group, rows })).toEqual({
      group: group.group.key,
      beforeId: next.id,
    });
  });
});

describe("Move up and Move down", () => {
  const list = { groups: drawn("projects") };
  const moves = (title: string, groups = list.groups, project?: string) =>
    rowMoves(at(groups, title)[0], { groups, project });

  it("go past the next row of the group", () => {
    const [roof, must] = at(list.groups, "Roof");
    const { up, down } = moves("Move in");
    expect(up).toEqual({
      line: "Before Roof",
      said: "Move in: before Roof",
      move: dropMove(at(list.groups, "Move in")[0], must, roof, true),
    });
    expect(down.line).toBe("Move-in · Should");
  });

  it("a row at its group's edge moves into the next drawn group", () => {
    const [kitchen, should] = at(list.groups, "Kitchen");
    const { up, down } = moves("Kitchen");
    // Up, last in the previous group; its neighbours in the group are passed first.
    expect(up.said).toBe("Kitchen: last in Move-in · Must");
    expect(up.move?.request).toEqual({
      group: named(projects, "Move-in · Must").group.reorder_group,
    });
    expect(down.line).toBe("After Utilities and accounts");
    // Down, first in the next: No Won't or No priority project shows, so the next phase's.
    const paint = moves("Paint the bedrooms").down;
    const [windows] = at(list.groups, "Windows");
    expect(paint.said).toBe(
      "Paint the bedrooms: first in After the refinance · Should",
    );
    expect(paint.move?.request).toEqual({
      group: windows.reorder_group,
      before_id: windows.id,
    });
    expect(should.rows[0]).toBe(kitchen);
  });

  it("stop at the first and last of the list", () => {
    const { up } = moves("Insurance fixes");
    expect(up).toEqual({
      line: "First",
      said: "Insurance fixes: first",
      move: null,
    });
    expect(moves("Garden beds").down.line).toBe("Last");
  });

  it("a step stops at its project's edge", () => {
    const steps = [at(tasks, "Book a start date")[1]];
    const { up } = moves("Book a start date", steps, "Roof");
    expect(up).toEqual({
      line: "First in Roof",
      said: "Book a start date: first in Roof",
      move: null,
    });
    const last = moves(
      "Photograph the attic before work starts",
      steps,
      "Roof",
    );
    expect(last.down.line).toBe("Last in Roof");
  });

  it("a folded next group stops the move", () => {
    const folded = drawn("projects", ["After the refinance"]);
    expect(moves("Paint the bedrooms", folded).down).toEqual({
      line: "Group below folded",
      said: "Paint the bedrooms: last in Move-in · Could; next group folded",
      move: null,
    });
  });
});
