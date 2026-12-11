import { HttpResponse, http } from "msw";
import { describe, expect, it, vi } from "vitest";
import { ALICE } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
} from "@/test/test-utils";
import { SetInitialPasswordPage } from "./SetInitialPasswordPage";

const PASSWORD = "password123";

describe("SetInitialPasswordPage", () => {
  it("sets the chosen person's password once it is long enough and confirmed", async () => {
    let sent: unknown;
    server.use(
      http.post("/api/v1/auth/set-initial-password", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(ALICE);
      }),
    );
    const onSuccess = vi.fn();
    renderWithProviders(
      <SetInitialPasswordPage
        persons={[
          { name: "Alice", has_password: false },
          { name: "Bob", has_password: false },
        ]}
        onSuccess={onSuccess}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: /Alice/ }));
    expect(screen.getByText("Create a password for Alice")).toBeInTheDocument();
    const password = screen.getByLabelText("Password");
    expect(password).toHaveFocus();
    const submit = screen.getByRole("button", { name: "Set Password" });

    await userEvent.type(password, PASSWORD);
    await userEvent.type(screen.getByLabelText("Confirm password"), "other");
    expect(screen.getByText("Passwords don't match")).toBeInTheDocument();
    expect(submit).toBeDisabled();

    await userEvent.clear(screen.getByLabelText("Confirm password"));
    await userEvent.type(screen.getByLabelText("Confirm password"), PASSWORD);
    await userEvent.click(submit);
    await waitFor(() => expect(onSuccess).toHaveBeenCalledOnce());
    expect(sent).toEqual({ name: "Alice", new_password: PASSWORD });
  });

  it("offers only those without a password, and no way back when one is left", async () => {
    renderWithProviders(
      <SetInitialPasswordPage
        persons={[
          { name: "Alice", has_password: true },
          { name: "Bob", has_password: false },
        ]}
        onSuccess={() => {}}
      />,
    );
    expect(screen.queryByRole("button", { name: /Alice/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Bob/ }));
    expect(screen.queryByRole("button", { name: "Not Bob?" })).toBeNull();
  });
});
