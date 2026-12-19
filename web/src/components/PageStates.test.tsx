import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Upload } from "lucide-react";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { InlineLoading, PageEmpty, PageError, PageLoading } from "./PageStates";

describe("PageLoading", () => {
  it("renders spinner and label", () => {
    render(<PageLoading label="Loading dashboard..." />);
    expect(screen.getByText("Loading dashboard...")).toBeInTheDocument();
    const svg = document.querySelector("svg.animate-spin");
    expect(svg).toBeInTheDocument();
  });
});

describe("PageError", () => {
  it("renders error message and Try again button", () => {
    const onRetry = vi.fn();
    render(
      <PageError
        error={new ApiError(404, "NOT_FOUND", "Something broke")}
        onRetry={onRetry}
      />,
    );
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("Something broke")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Try again" }),
    ).toBeInTheDocument();
  });

  it("calls onRetry when Try again is clicked", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(<PageError error={new Error("fail")} onRetry={onRetry} />);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});

describe("PageEmpty", () => {
  it("renders icon, heading, description, and action", () => {
    render(
      <PageEmpty
        icon={<Upload data-testid="icon" />}
        heading="No data"
        description="Nothing to show."
        action={<button type="button">Do something</button>}
      />,
    );
    expect(screen.getByTestId("icon")).toBeInTheDocument();
    expect(screen.getByText("No data")).toBeInTheDocument();
    expect(screen.getByText("Nothing to show.")).toBeInTheDocument();
    expect(screen.getByText("Do something")).toBeInTheDocument();
  });

  it("renders without action slot", () => {
    render(
      <PageEmpty icon={<Upload />} heading="Empty" description="No items." />,
    );
    expect(screen.getByText("Empty")).toBeInTheDocument();
    expect(screen.getByText("No items.")).toBeInTheDocument();
  });
});

describe("PageEmpty sizes", () => {
  it.each([
    ["default", "py-16", "[&>svg]:size-10", "text-lg"],
    ["compact", "py-8", "[&>svg]:size-8", "text-base"],
  ] as const)("%s: %s, icon %s, heading %s", (size, box, icon, heading) => {
    const { container } = render(
      <PageEmpty
        size={size}
        icon={<Upload />}
        heading="No tasks here"
        description="Add a task to start."
      />,
    );
    expect(container.firstElementChild).toHaveClass(box);
    expect(container.querySelector("svg")?.parentElement).toHaveClass(icon);
    expect(screen.getByRole("heading", { name: "No tasks here" })).toHaveClass(
      heading,
    );
  });
});

describe("quiet loading", () => {
  it.each([
    ["PageLoading", PageLoading],
    ["InlineLoading", InlineLoading],
  ])("%s shows the spinner alone, named for readers", (_, Loading) => {
    render(<Loading label="Loading" quiet />);
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Loading");
    expect(screen.getByText("Loading")).toHaveClass("sr-only");
  });
});

describe("PageEmpty with no description", () => {
  it("is one line", () => {
    const { container } = render(
      <PageEmpty icon={<Upload />} heading="No open tasks" />,
    );
    expect(container.querySelectorAll("p")).toHaveLength(0);
  });
});
