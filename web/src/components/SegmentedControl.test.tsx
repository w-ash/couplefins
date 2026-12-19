import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SegmentedControl } from "./SegmentedControl";

afterEach(cleanup);

const options = [
  { value: "a" as const, label: "Alpha" },
  { value: "b" as const, label: "Beta" },
  { value: "c" as const, label: "Gamma" },
];

/** Holds the value, as a page does. */
function Stateful({ onChange }: { onChange: (v: string) => void }) {
  const [value, setValue] = useState<"a" | "b" | "c">("b");
  return (
    <SegmentedControl
      options={options}
      value={value}
      onChange={(v) => {
        setValue(v);
        onChange(v);
      }}
    />
  );
}

/** The phone's view strip, holding the value. */
function Strip({ onChange }: { onChange: (v: string) => void }) {
  const [value, setValue] = useState<"a" | "b" | "c">("a");
  return (
    <SegmentedControl
      label="Views"
      variant="underline"
      options={options}
      value={value}
      onChange={(v) => {
        setValue(v);
        onChange(v);
      }}
    />
  );
}

describe("SegmentedControl", () => {
  it("renders all option labels", () => {
    render(
      <SegmentedControl options={options} value="a" onChange={() => {}} />,
    );
    expect(screen.getByText("Alpha")).toBeDefined();
    expect(screen.getByText("Beta")).toBeDefined();
    expect(screen.getByText("Gamma")).toBeDefined();
  });

  it("checks the active radio input", () => {
    render(
      <SegmentedControl options={options} value="b" onChange={() => {}} />,
    );
    const radios = screen.getAllByRole("radio");
    expect(radios[0]).not.toBeChecked();
    expect(radios[1]).toBeChecked();
    expect(radios[2]).not.toBeChecked();
  });

  it("calls onChange with the clicked option value", () => {
    const onChange = vi.fn();
    render(
      <SegmentedControl options={options} value="a" onChange={onChange} />,
    );
    fireEvent.click(screen.getByText("Beta"));
    expect(onChange).toHaveBeenCalledWith("b");
  });

  it("selects the next and previous option with the arrow keys", async () => {
    const onChange = vi.fn();
    render(<Stateful onChange={onChange} />);
    screen.getByRole("radio", { name: "Beta" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenLastCalledWith("c");
    expect(screen.getByRole("radio", { name: "Gamma" })).toBeChecked();
    await userEvent.keyboard("{ArrowLeft}");
    expect(onChange).toHaveBeenLastCalledWith("b");
    expect(screen.getByRole("radio", { name: "Beta" })).toBeChecked();
  });

  it("renders icons when provided", () => {
    const iconOptions = [
      {
        value: "x" as const,
        label: "Ex",
        icon: <span data-testid="icon-x" />,
      },
      { value: "y" as const, label: "Why" },
    ];
    render(
      <SegmentedControl options={iconOptions} value="x" onChange={() => {}} />,
    );
    expect(screen.getByTestId("icon-x")).toBeDefined();
  });

  it("uses radiogroup role on container", () => {
    render(
      <SegmentedControl options={options} value="a" onChange={() => {}} />,
    );
    expect(screen.getByRole("radiogroup")).toBeDefined();
  });

  it("draws each count after its label, in the muted figure style", () => {
    render(
      <SegmentedControl
        label="Views"
        options={[
          { value: "open", label: "Open", count: 24 },
          { value: "done", label: "Done", count: "99+" },
          { value: "all", label: "All" },
        ]}
        value="open"
        onChange={() => {}}
      />,
    );
    expect(screen.getByRole("radiogroup", { name: "Views" })).toBeDefined();
    const open = screen.getByRole("radio", { name: "Open 24" });
    expect(open).toBeChecked();
    expect(screen.getByRole("radio", { name: "Done 99+" })).toBeDefined();
    expect(screen.getByRole("radio", { name: "All" })).toBeDefined();
    expect(screen.getByText("24")).toHaveClass(
      "text-xs",
      "font-medium",
      "tabular-nums",
      "text-muted-foreground",
    );
  });

  it("calls onChange with a counted option's value when it is clicked", () => {
    const onChange = vi.fn();
    render(
      <SegmentedControl
        label="Views"
        options={[
          { value: "open", label: "Open", count: 24 },
          { value: "done", label: "Done", count: 3 },
        ]}
        value="open"
        onChange={onChange}
      />,
    );
    fireEvent.click(screen.getByRole("radio", { name: "Done 3" }));
    expect(onChange).toHaveBeenCalledWith("done");
  });

  it("lifts the selected pill in dark and keeps its count readable on it", () => {
    const { container } = render(
      <SegmentedControl
        options={[
          { value: "open", label: "Open", count: 24 },
          { value: "done", label: "Done", count: 3 },
        ]}
        value="open"
        onChange={() => {}}
      />,
    );
    expect(container.querySelector("[aria-hidden]")).toHaveClass(
      "bg-card",
      "dark:bg-input",
    );
    expect(screen.getByText("24")).toHaveClass(
      "dark:text-secondary-foreground",
    );
    expect(screen.getByText("3")).not.toHaveClass(
      "dark:text-secondary-foreground",
    );
  });

  it("underline: the same radiogroup and keys, a line under the choice, 44 px options", async () => {
    const onChange = vi.fn();
    const { container } = render(<Strip onChange={onChange} />);
    const group = screen.getByRole("radiogroup", { name: "Views" });
    expect(group).toHaveClass("border-b", "border-border", "overflow-x-auto");
    expect(group).not.toHaveClass("bg-muted/50");
    expect(screen.getByText("Alpha").closest("label")).toHaveClass(
      "min-h-11",
      "shrink-0",
    );
    screen.getByRole("radio", { name: "Alpha" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenLastCalledWith("b");
    expect(container.querySelector("[aria-hidden].absolute")).toHaveClass(
      "bottom-0",
      "h-0.5",
      "bg-primary",
    );
  });

  it("underline: fades its right edge only while tabs run past it", () => {
    const sizes = (scrollWidth: number) => {
      Object.defineProperty(HTMLElement.prototype, "scrollWidth", {
        configurable: true,
        get: () => scrollWidth,
      });
      Object.defineProperty(HTMLElement.prototype, "clientWidth", {
        configurable: true,
        get: () => 200,
      });
    };
    const fade =
      "[mask-image:linear-gradient(to_right,black_calc(100%-24px),transparent)]";
    sizes(320);
    const { unmount } = render(<Strip onChange={() => {}} />);
    expect(screen.getByRole("radiogroup")).toHaveClass(fade);
    unmount();
    sizes(200);
    render(<Strip onChange={() => {}} />);
    expect(screen.getByRole("radiogroup")).not.toHaveClass(fade);
    // @ts-expect-error: back to jsdom's own getters
    delete HTMLElement.prototype.scrollWidth;
    // @ts-expect-error: back to jsdom's own getters
    delete HTMLElement.prototype.clientWidth;
  });
});
