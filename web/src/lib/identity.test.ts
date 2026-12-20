import { beforeEach, describe, expect, it, vi } from "vitest";
import { signedIn, useIdentityStore } from "./identity";
import { useTypedAdds } from "./typed-adds";

const ALICE = { id: "abc-123", name: "Alice" };

describe("identity store", () => {
  beforeEach(() => {
    useIdentityStore.setState({
      currentPersonId: null,
      currentPersonName: null,
    });
  });

  it("starts with no one signed in", () => {
    expect(useIdentityStore.getState().currentPersonId).toBeNull();
  });

  it("sets from auth response, and clears", () => {
    useIdentityStore.getState().setFromAuthResponse(ALICE);
    expect(useIdentityStore.getState().currentPersonId).toBe("abc-123");
    expect(useIdentityStore.getState().currentPersonName).toBe("Alice");

    useIdentityStore.getState().clearIdentity();
    expect(useIdentityStore.getState().currentPersonId).toBeNull();
    expect(useIdentityStore.getState().currentPersonName).toBeNull();
  });

  it("holds the person a sign-in returns, then runs onSuccess", () => {
    const onSuccess = vi.fn();
    signedIn(onSuccess).mutation.onSuccess(ALICE);
    expect(useIdentityStore.getState().currentPersonId).toBe("abc-123");
    expect(onSuccess).toHaveBeenCalledOnce();
  });

  it("keeps a half typed Add for the same person after a session ends, and for no other", () => {
    const { setFromAuthResponse, clearIdentity } = useIdentityStore.getState();
    setFromAuthResponse(ALICE);
    const typed = { "/home/tasks add": ["Order tiles"] };
    useTypedAdds.setState(typed, true);
    clearIdentity();
    setFromAuthResponse(ALICE);
    expect(useTypedAdds.getState()).toEqual(typed);
    clearIdentity();
    setFromAuthResponse({ id: "def-456", name: "Bob" });
    expect(useTypedAdds.getState()).toEqual({});
  });

  it("does not persist to localStorage", () => {
    useIdentityStore.getState().setFromAuthResponse(ALICE);
    expect(localStorage.length).toBe(0);
  });
});
