import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { InlineError } from "./InlineError";

describe("InlineError", () => {
  it("says what failed, with no button of its own", () => {
    render(<InlineError>Could not save</InlineError>);
    expect(screen.getByRole("alert")).toHaveTextContent("Could not save");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("with onRetry, retries on Try again", async () => {
    const onRetry = vi.fn();
    render(<InlineError onRetry={onRetry}>Could not load</InlineError>);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});
