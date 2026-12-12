import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getListAuthProvidersMockHandler } from "@/api/generated/auth/auth.msw";
import { useIdentityStore } from "@/lib/identity";
import { ALICE } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
} from "@/test/test-utils";
import { LoginPage } from "./LoginPage";

const persons = [
  { name: "Alice", has_password: true },
  { name: "Bob", has_password: true },
];

describe("LoginPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({
      currentPersonId: null,
      currentPersonName: null,
    });
    server.use(getListAuthProvidersMockHandler({ apple: false }));
  });

  it("logs in as the chosen person, then holds who they are", async () => {
    let sent: unknown;
    server.use(
      http.post("/api/v1/auth/login", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(ALICE);
      }),
    );
    const onSuccess = vi.fn();
    renderWithProviders(<LoginPage persons={persons} onSuccess={onSuccess} />);

    expect(screen.getByText("Welcome back")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Alice/ }));
    expect(screen.getByText("Log in as Alice")).toBeInTheDocument();
    const password = screen.getByLabelText("Password");
    expect(password).toHaveFocus();
    expect(screen.getByRole("button", { name: "Log In" })).toBeDisabled();

    await userEvent.type(password, "password123{Enter}");
    await waitFor(() => expect(onSuccess).toHaveBeenCalledOnce());
    expect(sent).toEqual({ name: "Alice", password: "password123" });
    expect(useIdentityStore.getState().currentPersonId).toBe(ALICE.id);
  });

  it("shows the server's refusal with focus back in the password, and goes back to the choice", async () => {
    server.use(
      http.post("/api/v1/auth/login", () =>
        HttpResponse.json(
          {
            error: { code: "AUTHENTICATION_ERROR", message: "Wrong password" },
          },
          { status: 401 },
        ),
      ),
    );
    renderWithProviders(<LoginPage persons={persons} onSuccess={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: /Bob/ }));
    await userEvent.type(screen.getByLabelText("Password"), "nope{Enter}");
    expect(await screen.findByText("Wrong password")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveFocus();
    expect(screen.getByLabelText("Password")).toHaveValue("nope");

    await userEvent.click(screen.getByRole("button", { name: "Not Bob?" }));
    expect(screen.getByText("Welcome back")).toBeInTheDocument();
    expect(screen.queryByText("Wrong password")).not.toBeInTheDocument();
  });
});
