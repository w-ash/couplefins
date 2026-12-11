import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getListAuthProvidersMockHandler } from "@/api/generated/auth/auth.msw";
import { getGetPersonsMockHandler } from "@/api/generated/persons/persons.msw";
import { useIdentityStore } from "@/lib/identity";
import { ALICE_ID, PERSONS } from "@/test/persons";
import { server } from "@/test/server";
import {
  act,
  renderWithProviders,
  screen,
  userEvent,
  within,
} from "@/test/test-utils";
import { AccountSettings } from "./AccountSettings";

const OLD = "old-password";
const NEW = "new-password";

function part(title: string) {
  return screen.getByRole("heading", { name: title })
    .parentElement as HTMLElement;
}

describe("AccountSettings", () => {
  beforeEach(() => {
    useIdentityStore.setState({
      currentPersonId: ALICE_ID,
      currentPersonName: "Alice",
    });
    server.use(
      getListAuthProvidersMockHandler({ apple: false }),
      getGetPersonsMockHandler(PERSONS),
    );
  });

  it("changes my password, clears the fields, and says so for a moment", async () => {
    let sent: unknown;
    server.use(
      http.post("/api/v1/auth/change-password", async ({ request }) => {
        sent = await request.json();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderWithProviders(<AccountSettings />);
    const mine = part("Change my password");
    const submit = within(mine).getByRole("button", {
      name: "Change Password",
    });
    await userEvent.type(within(mine).getByLabelText("Current password"), OLD);
    await userEvent.type(within(mine).getByLabelText("New password"), NEW);
    expect(submit).toBeDisabled();
    await userEvent.type(within(mine).getByLabelText("Confirm password"), NEW);

    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      await userEvent.click(submit);
      expect(
        await within(mine).findByText("Password changed"),
      ).toBeInTheDocument();
      expect(sent).toEqual({ current_password: OLD, new_password: NEW });
      expect(within(mine).getByLabelText("New password")).toHaveValue("");
      await act(() => vi.advanceTimersByTimeAsync(2500));
      expect(within(mine).queryByText("Password changed")).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("resets the partner's password and shows a refusal", async () => {
    let sent: unknown;
    server.use(
      http.post("/api/v1/auth/reset-partner-password", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(
          { error: { code: "VALIDATION_ERROR", message: "Too common" } },
          { status: 422 },
        );
      }),
    );
    renderWithProviders(<AccountSettings />);
    const partner = part("Reset partner's password");
    await userEvent.type(
      await within(partner).findByLabelText("New password for Bob"),
      NEW,
    );
    await userEvent.type(
      within(partner).getByLabelText("Confirm password"),
      NEW,
    );
    await userEvent.click(
      within(partner).getByRole("button", { name: "Reset Password" }),
    );
    expect(await within(partner).findByText("Too common")).toBeInTheDocument();
    expect(sent).toEqual({ new_password: NEW });
  });
});
