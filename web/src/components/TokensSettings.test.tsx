import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type {
  PersonResponse,
  RoleResponse,
  TokenResponse,
} from "@/api/generated/model";
import { getGetPersonsMockHandler } from "@/api/generated/persons/persons.msw";
import {
  getGetTokenRolesMockHandler,
  getGetTokensMockHandler,
} from "@/api/generated/tokens/tokens.msw";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";
import { TokensSettings } from "./TokensSettings";

const ALICE = "11111111-1111-4111-8111-111111111111";
const BOB = "22222222-2222-4222-8222-222222222222";

const persons: PersonResponse[] = [
  {
    id: ALICE,
    name: "Alice",
    adjustment_account: "",
    theme_preference: "system",
    chat_voice: "",
    apple_linked: false,
  },
  {
    id: BOB,
    name: "Bob",
    adjustment_account: "",
    theme_preference: "system",
    chat_voice: "",
    apple_linked: false,
  },
];

function token(overrides: Partial<TokenResponse>): TokenResponse {
  return {
    id: "t-live",
    name: "nightly-sync",
    role: "sync",
    scopes: ["tracker:read"],
    for_person_id: null,
    note: "",
    last_four: "a1b2",
    created_at: "2026-11-01T12:00:00Z",
    created_by_person_id: ALICE,
    expires_at: "2027-01-30T12:00:00Z",
    long_lived: false,
    state: "live",
    expiring_soon: false,
    last_used_at: null,
    last_used_route: null,
    rotated_from_id: null,
    overlap_ends_at: null,
    revoked_at: null,
    revoked_by_person_id: null,
    failed_uses: 0,
    last_failed_at: null,
    last_failed_reason: null,
    ...overrides,
  };
}

const tokens: TokenResponse[] = [
  token({
    last_used_at: "2026-12-08T09:30:00Z",
    last_used_route: "/api/ext/v1/token",
  }),
  token({
    id: "t-year",
    name: "backup-job",
    long_lived: true,
    created_by_person_id: null,
    expires_at: "2027-11-01T12:00:00Z",
  }),
  token({
    id: "t-overlap",
    name: "old-sync",
    state: "overlap",
    overlap_ends_at: "2026-12-12T12:00:00Z",
  }),
  token({
    id: "t-expired",
    name: "stale-job",
    state: "expired",
    failed_uses: 3,
    last_failed_at: "2026-12-07T08:00:00Z",
    last_failed_reason: "expired",
  }),
  token({
    id: "t-revoked",
    name: "gone-job",
    state: "revoked",
    revoked_at: "2026-12-01T08:00:00Z",
    revoked_by_person_id: BOB,
  }),
  token({ id: "t-super", name: "older-sync", state: "superseded" }),
];

const roles: RoleResponse[] = [
  {
    name: "sync",
    description: "The sync job",
    scopes: ["tracker:read", "notices:read", "finance:read"],
    for_person: false,
  },
  {
    name: "agent-read",
    description: "An agent that only reads",
    scopes: ["tracker:read"],
    for_person: true,
  },
];

const SECRET = "cfns_0123456789abcdefghijABCDEFGHIJ012345";

function row(name: string) {
  return screen.getByRole("listitem", { name });
}

describe("TokensSettings", () => {
  beforeEach(() => {
    server.use(
      getGetPersonsMockHandler(persons),
      getGetTokensMockHandler(tokens),
      getGetTokenRolesMockHandler(roles),
    );
  });

  it("lists each token with its state, creator, last use, and long-lived label", async () => {
    renderWithProviders(<TokensSettings />);

    const live = await screen.findByRole("listitem", { name: "nightly-sync" });
    expect(within(live).getByText("Live")).toBeInTheDocument();
    expect(within(live).getByText(/by Alice/)).toBeInTheDocument();
    expect(within(live).getByText("/api/ext/v1/token")).toBeInTheDocument();
    expect(within(live).queryByText("Long-lived")).not.toBeInTheDocument();

    const year = row("backup-job");
    expect(within(year).getByText("Long-lived")).toBeInTheDocument();
    expect(within(year).getByText(/by CLI/)).toBeInTheDocument();
    expect(within(year).getByText("Never")).toBeInTheDocument();

    const overlap = row("old-sync");
    expect(within(overlap).getByText("Overlap")).toBeInTheDocument();
    expect(
      within(overlap).getByRole("button", { name: "End Overlap" }),
    ).toBeInTheDocument();

    const expired = row("stale-job");
    expect(within(expired).getByText("Expired")).toBeInTheDocument();
    expect(within(expired).getByText("3 times")).toBeInTheDocument();

    expect(
      screen.queryByRole("listitem", { name: "gone-job" }),
    ).not.toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: /Revoked and superseded \(2\)/ }),
    );
    const revoked = row("gone-job");
    expect(within(revoked).getByText("Revoked")).toBeInTheDocument();
    expect(within(revoked).queryByRole("button")).not.toBeInTheDocument();

    expect(
      within(row("older-sync")).getByText("Superseded"),
    ).toBeInTheDocument();
  });

  it("creates a token with its role's fixed scopes and shows the secret once", async () => {
    let sent: Record<string, unknown> | undefined;
    server.use(
      http.post("/api/v1/tokens", async ({ request }) => {
        sent = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json(
          {
            token: token({ id: "t-new", name: "new-job" }),
            secret: SECRET,
          },
          { status: 201 },
        );
      }),
    );
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    renderWithProviders(<TokensSettings />);

    await userEvent.click(
      await screen.findByRole("button", { name: "Create Token" }),
    );
    const dialog = screen.getByRole("dialog");
    const scopes = within(dialog).getByRole("list", { name: "Scopes" });
    expect(
      within(scopes)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["tracker:read", "notices:read", "finance:read"]);
    expect(within(dialog).queryByRole("checkbox")).not.toBeInTheDocument();
    expect(
      within(dialog).getByRole("radio", { name: /90 days/ }),
    ).toBeChecked();
    expect(
      within(dialog).getByText("Long-lived, for unattended jobs"),
    ).toBeInTheDocument();

    await userEvent.type(within(dialog).getByLabelText("Name"), "new-job");
    await userEvent.type(
      within(dialog).getByLabelText("Where will this token be kept?"),
      "the home server keychain",
    );
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Create Token" }),
    );

    expect(await within(dialog).findByTestId("token-secret")).toHaveTextContent(
      SECRET,
    );
    expect(sent).toEqual({
      name: "new-job",
      role: "sync",
      expires: "90d",
      note: "the home server keychain",
      for_person_id: null,
    });
    expect(
      within(dialog).getByText("This token cannot be shown again"),
    ).toBeInTheDocument();

    await userEvent.click(
      within(dialog).getByRole("button", { name: "Copy Token" }),
    );
    expect(writeText).toHaveBeenCalledWith(SECRET);

    await userEvent.click(within(dialog).getByRole("button", { name: "Done" }));
    expect(screen.queryByText(SECRET)).not.toBeInTheDocument();
  });

  it("sends an agent role with the person it acts for", async () => {
    let sent: unknown;
    server.use(
      http.post("*/api/v1/tokens", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(
          { token: token({ id: "t-new", name: "helper" }), secret: "cfns_x" },
          { status: 201 },
        );
      }),
    );
    renderWithProviders(<TokensSettings />);
    await userEvent.click(
      await screen.findByRole("button", { name: "Create Token" }),
    );
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Name"), "helper");
    await userEvent.selectOptions(
      within(dialog).getByLabelText("Role"),
      "agent-read",
    );
    await userEvent.selectOptions(
      within(dialog).getByLabelText("Acts for"),
      "Bob",
    );
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Create Token" }),
    );
    await waitFor(() =>
      expect(sent).toEqual({
        name: "helper",
        role: "agent-read",
        expires: "90d",
        note: "",
        for_person_id: BOB,
      }),
    );
  });

  it("requires a person for a role that acts for one", async () => {
    renderWithProviders(<TokensSettings />);
    await userEvent.click(
      await screen.findByRole("button", { name: "Create Token" }),
    );
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Name"), "helper");
    await userEvent.selectOptions(
      within(dialog).getByLabelText("Role"),
      "agent-read",
    );
    const submit = within(dialog).getByRole("button", { name: "Create Token" });
    expect(submit).toBeDisabled();

    await userEvent.selectOptions(
      within(dialog).getByLabelText("Acts for"),
      "Bob",
    );
    expect(submit).toBeEnabled();
  });

  it("rotates into the role's current scopes, sending only the expiry", async () => {
    let sent: unknown;
    server.use(
      http.post("*/api/v1/tokens/:id/rotate", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(
          { token: token({ id: "t-next" }), secret: SECRET },
          { status: 201 },
        );
      }),
    );
    renderWithProviders(<TokensSettings />);
    const live = await screen.findByRole("listitem", { name: "nightly-sync" });
    await userEvent.click(within(live).getByRole("button", { name: "Rotate" }));
    const dialog = screen.getByRole("dialog");
    expect(
      within(within(dialog).getByRole("list", { name: "Scopes" }))
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["tracker:read", "notices:read", "finance:read"]);
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Rotate Token" }),
    );
    await waitFor(() => expect(sent).toEqual({ expires: null }));
  });

  it("asks to confirm before revoking", async () => {
    const revoked = vi.fn();
    server.use(
      http.post("/api/v1/tokens/:id/revoke", ({ params }) => {
        revoked(params.id);
        return HttpResponse.json(token({ state: "revoked" }));
      }),
    );
    renderWithProviders(<TokensSettings />);

    const live = await screen.findByRole("listitem", { name: "nightly-sync" });
    await userEvent.click(within(live).getByRole("button", { name: "Revoke" }));
    expect(revoked).not.toHaveBeenCalled();

    const dialog = screen.getByRole("dialog");
    expect(
      within(dialog).getByText("Revoke nightly-sync?"),
    ).toBeInTheDocument();
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Revoke Token" }),
    );
    await waitFor(() => expect(revoked).toHaveBeenCalledWith("t-live"));
  });

  it("says why no token can be created when no role is set up", async () => {
    server.use(getGetTokenRolesMockHandler([]));
    renderWithProviders(<TokensSettings />);
    expect(
      await screen.findByText(/No roles are set up yet/),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create Token" })).toBeDisabled();
  });
});
