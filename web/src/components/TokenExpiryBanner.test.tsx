import { describe, expect, it } from "vitest";
import { getGetTokenWarningsMockHandler } from "@/api/generated/tokens/tokens.msw";
import { server } from "@/test/server";
import { renderWithProviders, screen, waitFor } from "@/test/test-utils";
import { TokenExpiryBanner } from "./TokenExpiryBanner";

const expiring = {
  id: "t-1",
  name: "nightly-sync",
  role: "sync",
  scopes: ["tracker:read"],
  for_person_id: null,
  note: "",
  last_four: "a1b2",
  created_at: "2026-09-15T12:00:00Z",
  created_by_person_id: null,
  expires_at: "2026-12-14T12:00:00Z",
  long_lived: false,
  state: "live" as const,
  expiring_soon: true,
  last_used_at: null,
  last_used_route: null,
  rotated_from_id: null,
  overlap_ends_at: null,
  revoked_at: null,
  revoked_by_person_id: null,
  failed_uses: 0,
  last_failed_at: null,
  last_failed_reason: null,
};

describe("TokenExpiryBanner", () => {
  it("names each expiring token and its expiry date, with a link to rotate", async () => {
    server.use(getGetTokenWarningsMockHandler([expiring]));
    renderWithProviders(<TokenExpiryBanner />);

    expect(await screen.findByText("A token expires soon")).toBeInTheDocument();
    expect(screen.getByText("nightly-sync")).toBeInTheDocument();
    expect(screen.getByText("Dec 14, 2026")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Rotate" })).toHaveAttribute(
      "href",
      "/settings#settings-tokens",
    );
  });

  it("shows nothing when no token expires soon", async () => {
    let served = false;
    server.use(
      getGetTokenWarningsMockHandler(() => {
        served = true;
        return [];
      }),
    );
    const { container } = renderWithProviders(<TokenExpiryBanner />);
    await waitFor(() => expect(served).toBe(true));
    expect(container).toBeEmptyDOMElement();
  });
});
