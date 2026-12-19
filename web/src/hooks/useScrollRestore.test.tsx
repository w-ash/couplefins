import { render } from "@testing-library/react";
import { useRef } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { useScrollRestore } from "./useScrollRestore";

function Pane({ ready = true }: { ready?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useScrollRestore(ref, "pane", ready);
  return <div ref={ref} data-testid="pane" />;
}

const at = (ready?: boolean) => (
  <MemoryRouter initialEntries={[{ pathname: "/home/tasks", key: "entry" }]}>
    <Pane ready={ready} />
  </MemoryRouter>
);

describe("useScrollRestore", () => {
  afterEach(() => sessionStorage.clear());

  it("puts a pane back where it was for the same history entry, once it is ready", () => {
    const first = render(at());
    const pane = first.getByTestId("pane");
    pane.scrollTop = 480;
    first.unmount();

    const second = render(at(false));
    expect(second.getByTestId("pane").scrollTop).toBe(0);
    second.rerender(at(true));
    expect(second.getByTestId("pane").scrollTop).toBe(480);
  });
});
