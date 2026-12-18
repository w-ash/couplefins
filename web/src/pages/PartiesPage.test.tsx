import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import type {
  CreatePlaceRequest,
  PartyResponse,
  UpdatePartyRequest,
} from "@/api/generated/model";
import { IDS, makeHome, serveHome } from "@/test/home-fixtures";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";

function party(
  name: string,
  kind: PartyResponse["kind"],
  extra: Partial<PartyResponse> = {},
): PartyResponse {
  return {
    id: `party-${name}`,
    name,
    kind,
    other_names: [],
    member_of_id: null,
    reach_by_id: null,
    trade: null,
    license: null,
    referred_by_id: null,
    person_id: null,
    ...extra,
  };
}

import { PartiesPage } from "./PartiesPage";

describe("PartiesPage", () => {
  it("is a menu page, with no link back to Home", async () => {
    serveHome();
    renderWithProviders(<PartiesPage />);
    await screen.findByRole("heading", { level: 1, name: "People and firms" });
    expect(screen.queryByRole("link", { name: "Home" })).toBeNull();
  });

  it("groups the parties by kind, people first, and finds one by name, other name, or trade", async () => {
    const home = makeHome();
    home.parties = [
      ...home.parties,
      party("Acme Roofing", "firm", { trade: "Roofing" }),
      party("Alice", "person"),
      party("County permits office", "agency", { other_names: ["Permits"] }),
    ];
    serveHome({ home });
    const user = userEvent.setup();
    renderWithProviders(<PartiesPage />);

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "People and firms",
      }),
    ).toBeInTheDocument();
    const parties = await screen.findByRole("region", { name: "Parties" });
    const headings = within(parties)
      .getAllByRole("heading", { level: 3 })
      .map((h) => h.textContent);
    expect(headings).toEqual(["People · 1", "Firms · 2", "Agencies · 1"]);
    expect(
      within(
        within(parties).getByRole("region", { name: "Firms" }),
      ).getAllByRole("listitem"),
    ).toHaveLength(2);

    const search = within(parties).getByLabelText("Find a party");
    await user.type(search, "roof");
    expect(within(parties).getByText("Acme Roofing")).toBeInTheDocument();
    expect(within(parties).queryByText("Oak Fence Co")).toBeNull();
    expect(
      within(parties).queryByRole("region", { name: "People" }),
    ).toBeNull();

    await user.clear(search);
    await user.type(search, "permits");
    expect(
      within(parties).getByText("County permits office"),
    ).toBeInTheDocument();

    await user.clear(search);
    await user.type(search, "plumber");
    expect(parties).toHaveTextContent("No party matches “plumber”.");
  });

  it("adds a place", async () => {
    let created: CreatePlaceRequest | undefined;
    serveHome();
    server.use(
      http.post("/api/v1/home/places", async ({ request }) => {
        created = (await request.json()) as CreatePlaceRequest;
        return HttpResponse.json({}, { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<PartiesPage />);

    await user.click(
      await screen.findByRole("button", { name: "Add a place" }),
    );
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Name"), "Front porch");
    await user.selectOptions(
      within(dialog).getByLabelText("Part of"),
      "Back yard",
    );
    await user.click(
      within(dialog).getByRole("button", { name: "Add the place" }),
    );
    await waitFor(() =>
      expect(created).toEqual({
        name: "Front porch",
        fields: { other_names: [], part_of_id: IDS.yard, area_key: null },
        why: "Added on the Home page",
      }),
    );
  });

  it("changes a party, sending only what changed", async () => {
    let changed: UpdatePartyRequest | undefined;
    serveHome();
    server.use(
      http.patch("/api/v1/home/parties/:id", async ({ request }) => {
        changed = (await request.json()) as UpdatePartyRequest;
        return HttpResponse.json({});
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<PartiesPage />);

    const parties = await screen.findByRole("region", { name: "Parties" });
    await user.click(
      await within(parties).findByRole("button", {
        name: "Change: Oak Fence Co",
      }),
    );
    const dialog = screen.getByRole("dialog");
    const save = within(dialog).getByRole("button", { name: "Save changes" });
    expect(save).toBeDisabled();
    await user.clear(within(dialog).getByLabelText("Trade"));
    await user.type(within(dialog).getByLabelText("Trade"), "Fences and gates");
    await user.type(within(dialog).getByLabelText(/^Why/), "Their new sign");
    await user.click(save);
    await waitFor(() =>
      expect(changed).toEqual({
        changes: { trade: "Fences and gates" },
        why: "Their new sign",
      }),
    );
  });
});
