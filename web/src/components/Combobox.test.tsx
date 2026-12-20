import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Combobox } from "./Combobox";

const options = [{ value: "shared", label: "shared" }];

function renderInForm(allowCreate: boolean) {
  const onChange = vi.fn();
  const onSubmit = vi.fn((e: React.FormEvent) => e.preventDefault());
  render(
    <form onSubmit={onSubmit}>
      <Combobox
        mode="multi"
        options={options}
        value={[]}
        onChange={onChange}
        allowCreate={allowCreate}
      />
      <button type="submit">Save</button>
    </form>,
  );
  return { onChange, onSubmit };
}

describe("Combobox", () => {
  it("adds typed text on Enter and keeps the form from submitting", async () => {
    const { onChange, onSubmit } = renderInForm(true);
    await userEvent.type(screen.getByRole("combobox"), "trip{Enter}");
    expect(onChange).toHaveBeenCalledWith(["trip"]);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("adds the option typed text names", async () => {
    const { onChange } = renderInForm(true);
    await userEvent.type(screen.getByRole("combobox"), "Shared{Enter}");
    expect(onChange).toHaveBeenCalledWith(["shared"]);
  });

  it("without new values, Enter submits the form and adds nothing", async () => {
    const { onChange, onSubmit } = renderInForm(false);
    await userEvent.type(screen.getByRole("combobox"), "trip{Enter}");
    expect(onChange).not.toHaveBeenCalled();
    expect(onSubmit).toHaveBeenCalled();
  });

  it("inline, shows every option with the current one marked, and typing makes the first match active", async () => {
    const onChange = vi.fn();
    const list = (options: { value: string; label: string }[]) => (
      <Combobox
        mode="single"
        inline
        allowCreate={false}
        options={options}
        value="garage"
        onChange={onChange}
      />
    );
    const all = [
      { value: "garden", label: "Garden" },
      { value: "garage", label: "Garage" },
      { value: "attic", label: "Attic" },
    ];
    const { rerender } = render(list(all));
    const input = screen.getByRole("combobox");
    expect(input).toHaveValue("");
    expect(screen.getAllByRole("option")).toHaveLength(3);
    const current = screen.getByRole("option", { name: "Garage" });
    expect(current).toHaveAttribute("aria-selected", "true");
    // None is active, so Enter picks nothing unasked.
    expect(input).not.toHaveAttribute("aria-activedescendant");
    await userEvent.type(input, "{Enter}");
    expect(onChange).not.toHaveBeenCalled();
    await userEvent.type(input, "ga");
    expect(input).toHaveAttribute(
      "aria-activedescendant",
      screen.getByRole("option", { name: "Garden" }).id,
    );
    rerender(list([...all]));
    await userEvent.keyboard("{Enter}");
    expect(onChange).toHaveBeenCalledWith("garden");
  });

  it("inline, what was typed before the options load has its first match active once they do", async () => {
    const onChange = vi.fn();
    const list = (options: { value: string; label: string }[]) => (
      <Combobox
        mode="single"
        inline
        allowCreate={false}
        options={options}
        value="garage"
        onChange={onChange}
      />
    );
    const { rerender } = render(list([]));
    await userEvent.type(screen.getByRole("combobox"), "att");
    rerender(list([{ value: "attic", label: "Attic" }]));
    await userEvent.keyboard("{Enter}");
    expect(onChange).toHaveBeenCalledWith("attic");
  });

  it("highlights the active option as a menu item does", async () => {
    render(
      <Combobox
        mode="single"
        options={[
          { value: "garden", label: "Garden" },
          { value: "garage", label: "Garage" },
        ]}
        value=""
        onChange={() => {}}
      />,
    );
    await userEvent.type(screen.getByRole("combobox"), "ga{ArrowDown}");
    const active = screen
      .getAllByRole("option")
      .find((o) => o.className.includes("bg-muted"));
    expect(active).toHaveClass("bg-muted", "text-foreground");
    expect(active).not.toHaveClass("bg-accent");
  });

  it("says its no-match words when the typed words match nothing", async () => {
    render(
      <Combobox
        mode="single"
        options={[{ value: "garden", label: "Garden" }]}
        value=""
        onChange={() => {}}
        allowCreate={false}
      />,
    );
    // The region is there before its words, so a screen reader says them.
    const region = document.querySelector("[aria-live]");
    expect(region).toBeEmptyDOMElement();
    await userEvent.type(screen.getByRole("combobox"), "zz");
    expect(region).toHaveTextContent("No matches");
  });

  it("finds the options that hold every typed word", async () => {
    render(
      <Combobox
        mode="single"
        allowCreate={false}
        options={["Close · Must", "Move-in · Must", "Move-in · Should"].map(
          (label) => ({ value: label, label }),
        )}
        value=""
        onChange={() => {}}
      />,
    );
    const shown = () =>
      screen.queryAllByRole("option").map((o) => o.textContent);
    const box = screen.getByRole("combobox");
    await userEvent.type(box, "close must");
    expect(shown()).toEqual(["Close · Must"]);
    await userEvent.clear(box);
    await userEvent.type(box, "move-in sh");
    expect(shown()).toEqual(["Move-in · Should"]);
    await userEvent.type(box, " close");
    expect(shown()).toEqual([]);
  });

  it("inline, keeps its list open and leaves Escape to the surface around it", async () => {
    const onEscape = vi.fn();
    render(
      // biome-ignore lint/a11y/noStaticElementInteractions: stands in for a popover.
      <div onKeyDown={(e) => e.key === "Escape" && onEscape()}>
        <Combobox
          mode="single"
          inline
          options={options}
          value=""
          onChange={() => {}}
        />
      </div>,
    );
    expect(screen.getByRole("listbox")).toBeVisible();
    await userEvent.type(screen.getByRole("combobox"), "{Escape}");
    expect(onEscape).toHaveBeenCalled();
    expect(screen.getByRole("listbox")).toBeVisible();
  });
});
