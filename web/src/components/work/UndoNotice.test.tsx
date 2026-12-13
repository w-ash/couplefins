import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import { UndoDone } from "@/components/work/UndoNotice";
import { server } from "@/test/server";
import { renderWithProviders, screen, userEvent } from "@/test/test-utils";

describe("UndoDone", () => {
  it.each([
    [{ status: "on_hold", reopened: true }, "Pour the pad is on hold again."],
    [
      { status: "open", reopened: false },
      "Pour the pad changed since; it is open.",
    ],
  ])("words %o", async (body, words) => {
    server.use(
      http.post("/api/v1/work/items/:id/undo-done", () =>
        HttpResponse.json(body),
      ),
    );
    renderWithProviders(
      <UndoDone
        item={{ id: "i1", title: "Pour the pad", status: "done" }}
        onClose={() => {}}
      />,
    );
    await userEvent.setup().click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByRole("status")).toHaveTextContent(words);
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
    expect(screen.getByRole("button", { name: "Close" })).toHaveFocus();
  });

  it("keeps Undo with an error when the undo fails", async () => {
    server.use(
      http.post("/api/v1/work/items/:id/undo-done", () =>
        HttpResponse.json(
          { error: { code: "X", message: "nope" } },
          { status: 500 },
        ),
      ),
    );
    renderWithProviders(
      <UndoDone
        item={{ id: "i1", title: "Pour the pad", status: "done" }}
        onClose={() => {}}
      />,
    );
    await userEvent.setup().click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByRole("button", { name: "Undo" })).toBeEnabled();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Marked done: Pour the pad.",
    );
  });
});
