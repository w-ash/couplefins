import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { CheckList, type CheckListOption } from "./CheckList";

const PEOPLE: CheckListOption[] = [
  { value: "alice", label: "Alice", count: 4 },
  { value: "bob", label: "Bob", count: 2 },
  { value: "firm", label: "Summit Roofing", note: "Firm" },
];

function Owners({
  options = PEOPLE,
  onToggle = () => {},
}: {
  options?: CheckListOption[];
  onToggle?: (value: string) => void;
}) {
  const [checked, setChecked] = useState(["bob"]);
  return (
    <>
      <h3 id="owner-heading">Owner</h3>
      <CheckList
        labelledBy="owner-heading"
        options={options}
        checked={checked}
        onToggle={(value) => {
          onToggle(value);
          setChecked((prev) =>
            prev.includes(value)
              ? prev.filter((v) => v !== value)
              : [...prev, value],
          );
        }}
        empty="Nothing to filter"
      />
    </>
  );
}

const box = (name: RegExp | string) => screen.getByRole("checkbox", { name });

describe("CheckList", () => {
  it("is a group named by its heading, with each option's label, count and note", () => {
    render(<Owners />);
    const group = screen.getByRole("group", { name: "Owner" });
    expect(within(group).getAllByRole("checkbox")).toHaveLength(3);
    expect(box(/Alice/)).not.toBeChecked();
    expect(box(/Bob/)).toBeChecked();
    expect(box(/Alice/).closest("label")).toHaveTextContent("Alice4");
    expect(box(/Summit/).closest("label")).toHaveTextContent(
      "Summit RoofingFirm",
    );
  });

  it("toggles an option on click and on Space", async () => {
    const onToggle = vi.fn();
    render(<Owners onToggle={onToggle} />);
    await userEvent.click(box(/Alice/));
    expect(onToggle).toHaveBeenLastCalledWith("alice");
    expect(box(/Alice/)).toBeChecked();
    box(/Bob/).focus();
    await userEvent.keyboard(" ");
    expect(onToggle).toHaveBeenLastCalledWith("bob");
    expect(box(/Bob/)).not.toBeChecked();
  });

  it("holds one Tab stop and moves with Up and Down, past a disabled option", () => {
    render(
      <Owners
        options={[
          {
            value: "title",
            label: "Title",
            note: "Always shown",
            disabled: true,
          },
          ...PEOPLE,
        ]}
      />,
    );
    const stops = screen
      .getAllByRole("checkbox")
      .filter((b) => !(b as HTMLInputElement).disabled && b.tabIndex === 0);
    expect(stops).toEqual([box(/Alice/)]);
    box(/Alice/).focus();
    fireEvent.keyDown(box(/Alice/), { key: "ArrowDown" });
    expect(box(/Bob/)).toHaveFocus();
    fireEvent.keyDown(box(/Bob/), { key: "ArrowUp" });
    fireEvent.keyDown(box(/Alice/), { key: "ArrowUp" });
    expect(box(/Alice/)).toHaveFocus();
  });

  it("says No matches, not the empty words, when a search matches nothing", async () => {
    const many = Array.from({ length: 9 }, (_, i) => ({
      value: `p${i}`,
      label: `Place ${i}`,
    }));
    render(<Owners options={[...many, { value: "gar", label: "Garage" }]} />);
    const search = screen.getByRole("searchbox", { name: "Search" });
    expect(search).toHaveAttribute("placeholder", "Search");
    await userEvent.type(search, "gar");
    expect(screen.getAllByRole("checkbox")).toHaveLength(1);
    await userEvent.type(search, "x");
    expect(screen.getByText("No matches")).toBeInTheDocument();
    expect(screen.queryByText("Nothing to filter")).not.toBeInTheDocument();
  });

  it("shows no search box at eight options or fewer", () => {
    render(<Owners />);
    expect(screen.queryByRole("searchbox")).not.toBeInTheDocument();
  });

  it("says its empty words when there are no options", () => {
    render(<Owners options={[]} />);
    expect(screen.getByText("Nothing to filter")).toBeInTheDocument();
  });
});
