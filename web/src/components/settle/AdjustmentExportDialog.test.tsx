import { HttpResponse, http } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AdjustmentPreviewResponse } from "@/api/generated/model";
import { useIdentityStore } from "@/lib/identity";
import { ALICE, ALICE_ID, BOB } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  within,
} from "@/test/test-utils";
import { AdjustmentExportDialog } from "./AdjustmentExportDialog";

const PREVIEW: AdjustmentPreviewResponse = {
  person_name: "Alice",
  adjustment_count: 2,
  adjustments: [
    {
      dedup_id: "d1",
      date: "2026-03-04",
      merchant: "Grocer",
      category: "Groceries",
      amount: 25,
    },
    {
      dedup_id: "d2",
      date: "2026-03-09",
      merchant: "Cinema",
      category: "Entertainment",
      amount: -12.5,
    },
  ],
};

const EXPORT_URL = `/api/v1/persons/${ALICE_ID}/export/2026/3`;

function serve({
  account = "Joint adjustments",
  preview = PREVIEW,
}: {
  account?: string;
  preview?: AdjustmentPreviewResponse;
} = {}) {
  server.use(
    http.get("/api/v1/persons/", () =>
      HttpResponse.json([{ ...ALICE, adjustment_account: account }, BOB]),
    ),
    http.get("/api/v1/persons/:personId/adjustments/:year/:month", () =>
      HttpResponse.json(preview),
    ),
  );
}

function renderDialog() {
  const onClose = vi.fn();
  renderWithProviders(
    <AdjustmentExportDialog open onClose={onClose} year={2026} month={3} />,
  );
  return onClose;
}

describe("AdjustmentExportDialog", () => {
  beforeEach(() => {
    useIdentityStore.setState({ currentPersonId: ALICE_ID });
    URL.createObjectURL = vi.fn(() => "blob:adjustments");
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("points to Settings when there is no adjustment account", async () => {
    serve({ account: "" });
    const onClose = renderDialog();
    const link = await screen.findByRole("link", { name: "Settings" });
    expect(link).toHaveAttribute("href", "/settings#settings-people");
    expect(screen.queryByRole("button", { name: /download csv/i })).toBeNull();
    await userEvent.setup().click(link);
    expect(onClose).toHaveBeenCalled();
  });

  it("previews the month's adjustments and downloads them", async () => {
    serve();
    server.use(
      http.get(
        EXPORT_URL,
        () =>
          new HttpResponse(
            "Date,Merchant\n2026-03-04,Grocer\n2026-03-09,Cinema\n",
            {
              headers: {
                "content-type": "text/csv",
                "content-disposition":
                  'attachment; filename="alice-2026-03.csv"',
              },
            },
          ),
      ),
    );
    renderDialog();

    expect(screen.getByText("March 2026")).toBeInTheDocument();
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Grocer")).toBeInTheDocument();
    expect(within(table).getByText("Cinema")).toBeInTheDocument();
    expect(
      screen.getByText("2 adjustments for your Monarch account"),
    ).toBeInTheDocument();

    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: /download csv/i }));
    expect(await screen.findByText("Downloaded 2 rows")).toBeInTheDocument();
    expect(HTMLAnchorElement.prototype.click).toHaveBeenCalled();
  });

  it("says so when the month has no adjustments", async () => {
    serve({
      preview: { person_name: "Alice", adjustment_count: 0, adjustments: [] },
    });
    renderDialog();
    expect(
      await screen.findByText("No adjustments for March 2026."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /download csv/i })).toBeNull();
  });

  it("shows the server's message when the preview fails", async () => {
    serve();
    server.use(
      http.get("/api/v1/persons/:personId/adjustments/:year/:month", () =>
        HttpResponse.json(
          { error: { code: "NOT_FOUND", message: "No upload for March." } },
          { status: 404 },
        ),
      ),
    );
    renderDialog();
    expect(await screen.findByText("No upload for March.")).toBeInTheDocument();
  });

  it("shows a fallback when the download fails without a JSON body", async () => {
    serve();
    server.use(
      http.get(
        EXPORT_URL,
        () => new HttpResponse("Bad gateway", { status: 502 }),
      ),
    );
    renderDialog();
    await userEvent
      .setup()
      .click(await screen.findByRole("button", { name: /download csv/i }));
    expect(await screen.findByText("Download failed")).toBeInTheDocument();
  });
});
