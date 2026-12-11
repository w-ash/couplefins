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
});
