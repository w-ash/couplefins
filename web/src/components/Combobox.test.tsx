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
        noMatch="Nothing like that"
      />,
    );
    await userEvent.type(screen.getByRole("combobox"), "zz");
    expect(screen.getByText("Nothing like that")).toBeInTheDocument();
  });
});
