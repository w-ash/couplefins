import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { fakeTextLines, LINE } from "@/test/home/text-lines";
import { LongText } from "./LongText";

let lines = 0;
fakeTextLines(() => lines);

const button = () =>
  screen.queryByRole("button", { name: /^Show (more|less)$/ });

describe("LongText", () => {
  it("makes a paragraph of each line and drops empty lines", () => {
    lines = 3;
    const { container } = render(
      <LongText
        onPress={() => {}}
        text={"First line.\nSecond line.\n\n\nDone when: third."}
      />,
    );
    expect(
      [...container.querySelectorAll("p")].map((p) => p.textContent),
    ).toEqual(["First line.", "Second line.", "Done when: third."]);
  });

  it("shows a text of 12 lines whole, with no button", () => {
    lines = 12;
    render(<LongText onPress={() => {}} text="Twelve lines." />);
    expect(button()).toBeNull();
  });

  it("counts the lines of text, not the space between paragraphs: 10 lines in 5 paragraphs show whole", () => {
    lines = 2;
    render(
      <LongText onPress={() => {}} text={"One.\nTwo.\nThree.\nFour.\nFive."} />,
    );
    expect(button()).toBeNull();
  });

  it("folds a text over 12 lines to its first 10, its button collapsed and naming the text", () => {
    lines = 13;
    const { container } = render(
      <LongText onPress={() => {}} text="Thirteen lines." />,
    );
    const toggle = button();
    expect(toggle).toHaveTextContent("Show more");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    const text = container.querySelector(
      `[id="${toggle?.getAttribute("aria-controls")}"]`,
    );
    expect(text).toHaveTextContent("Thirteen lines.");
    expect(text).toHaveClass("overflow-hidden");
    expect(text).toHaveStyle({ maxHeight: `${10 * LINE}px` });
  });

  it("shows all on Show more and folds again on Show less, the focus left on the button", () => {
    lines = 30;
    const { container } = render(
      <LongText onPress={() => {}} text="Thirty lines." />,
    );
    const toggle = screen.getByRole("button", { name: "Show more" });
    const text = container.querySelector(
      `[id="${toggle.getAttribute("aria-controls")}"]`,
    );
    toggle.focus();
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveTextContent("Show less");
    expect(text).not.toHaveClass("overflow-hidden");
    expect(text).not.toHaveStyle({ maxHeight: `${10 * LINE}px` });
    expect(toggle).toHaveFocus();

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveTextContent("Show more");
    expect(text).toHaveStyle({ maxHeight: `${10 * LINE}px` });
    expect(toggle).toHaveFocus();
  });
});
