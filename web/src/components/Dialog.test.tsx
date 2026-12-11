import { render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { Dialog } from "./Dialog";

function renderDialog(body: ReactNode) {
  const view = render(
    <Dialog open={false} onClose={() => {}} title="Add tag">
      {body}
    </Dialog>,
  );
  view.rerender(
    <Dialog open onClose={() => {}} title="Add tag">
      {body}
    </Dialog>,
  );
}

describe("Dialog", () => {
  it("focuses the first field on open, not a button before it", () => {
    renderDialog(
      <>
        <button type="button">Help</button>
        <input aria-label="Name" />
        <input aria-label="Note" />
      </>,
    );
    expect(screen.getByLabelText("Name")).toHaveFocus();
  });

  it("focuses the element marked for it over the first field", () => {
    renderDialog(
      <>
        <input aria-label="Name" />
        <input aria-label="Amount" data-autofocus />
      </>,
    );
    expect(screen.getByLabelText("Amount")).toHaveFocus();
  });

  it("puts the close button last in focus order", () => {
    renderDialog(<button type="button">Help</button>);
    expect(screen.getAllByRole("button").at(-1)).toHaveAccessibleName("Close");
  });
});
