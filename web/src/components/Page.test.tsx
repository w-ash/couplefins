import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FolderKanban } from "lucide-react";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { Loaded, type QueryState } from "./Page";

function query<T>(state: Partial<QueryState<T>>): QueryState<T> {
  return {
    data: undefined,
    isLoading: false,
    error: null,
    refetch: vi.fn(),
    ...state,
  };
}

const notFound = {
  icon: <FolderKanban />,
  heading: "No such project",
  description: "It may have been merged.",
};

describe("Loaded", () => {
  it("shows the loading label while loading", () => {
    render(
      <Loaded query={query({ isLoading: true })} label="Loading the work...">
        {() => "body"}
      </Loaded>,
    );
    expect(screen.getByText("Loading the work...")).toBeInTheDocument();
    expect(screen.queryByText("body")).not.toBeInTheDocument();
  });

  it("renders the data", () => {
    render(
      <Loaded query={query({ data: "Alice" })} label="Loading...">
        {(name) => `Hello ${name}`}
      </Loaded>,
    );
    expect(screen.getByText("Hello Alice")).toBeInTheDocument();
  });

  it("keeps cached data on screen when a refetch fails", () => {
    render(
      <Loaded
        query={query({ data: "Alice", error: new Error("Offline") })}
        label="Loading..."
      >
        {(name) => `Hello ${name}`}
      </Loaded>,
    );
    expect(screen.getByText("Hello Alice")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows the server's message, and retries", async () => {
    const q = query<string>({
      error: new ApiError(404, "NOT_FOUND", "No such record."),
    });
    render(
      <Loaded query={q} label="Loading..." errorFallback="Failed to load.">
        {() => "body"}
      </Loaded>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("No such record.");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(q.refetch).toHaveBeenCalledOnce();
  });

  it("shows the fallback when the error has no message", () => {
    render(
      <Loaded
        query={query({ error: new Error("") })}
        label="Loading..."
        errorFallback="Failed to load."
      >
        {() => "body"}
      </Loaded>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Failed to load.");
  });

  it("shows not found when the query succeeded without the record", () => {
    render(
      <Loaded query={query({})} label="Loading..." notFound={notFound}>
        {() => "body"}
      </Loaded>,
    );
    expect(screen.getByText("No such project")).toBeInTheDocument();
  });

  it("shows the error, not not-found, when the query failed", () => {
    render(
      <Loaded
        query={query({ error: new Error("Offline") })}
        label="Loading..."
        notFound={notFound}
      >
        {() => "body"}
      </Loaded>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "An unexpected error occurred",
    );
    expect(screen.queryByText("No such project")).not.toBeInTheDocument();
  });

  it("renders null data, a saved answer", () => {
    render(
      <Loaded query={query<string | null>({ data: null })} label="Loading...">
        {(value) => (value === null ? "none yet" : value)}
      </Loaded>,
    );
    expect(screen.getByText("none yet")).toBeInTheDocument();
  });
});

describe("Loaded inline", () => {
  it("shows a failed load in the same error card as a page, with its default words", async () => {
    const refetch = vi.fn();
    render(
      <Loaded
        query={query({ error: new Error("down"), refetch })}
        label="Loading changes..."
        inline
      >
        {() => "body"}
      </Loaded>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "An unexpected error occurred",
    );
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(refetch).toHaveBeenCalledOnce();
  });
});
