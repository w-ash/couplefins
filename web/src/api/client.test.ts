import { HttpResponse, http } from "msw";
import { describe, expect, it, vi } from "vitest";
import { server } from "@/test/server";
import {
  ApiError,
  customFetch,
  errorMessage,
  setOnUnauthorized,
} from "./client";

describe("customFetch", () => {
  it("returns the body, or undefined for 204", async () => {
    server.use(
      http.get("/api/v1/thing", () => HttpResponse.json({ id: "t1" })),
      http.delete(
        "/api/v1/thing",
        () => new HttpResponse(null, { status: 204 }),
      ),
    );
    expect(await customFetch("/api/v1/thing")).toEqual({ id: "t1" });
    expect(
      await customFetch("/api/v1/thing", { method: "DELETE" }),
    ).toBeUndefined();
  });

  it("throws the API's error, and reports a 401", async () => {
    const onUnauthorized = vi.fn();
    setOnUnauthorized(onUnauthorized);
    server.use(
      http.get("/api/v1/thing", () =>
        HttpResponse.json(
          { error: { code: "AUTHENTICATION_ERROR", message: "Sign in." } },
          { status: 401 },
        ),
      ),
    );
    const error = await customFetch("/api/v1/thing").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 401,
      code: "AUTHENTICATION_ERROR",
      message: "Sign in.",
    });
    expect(onUnauthorized).toHaveBeenCalled();
  });

  it("throws the fallback error for a non-JSON failure", async () => {
    server.use(
      http.get(
        "/api/v1/thing",
        () => new HttpResponse("<html>Bad gateway</html>", { status: 502 }),
      ),
    );
    await expect(customFetch("/api/v1/thing")).rejects.toMatchObject({
      status: 502,
      code: "UNKNOWN_ERROR",
      message: "An unknown error occurred",
    });
  });
});

describe("errorMessage", () => {
  it("gives the server's message", () => {
    expect(
      errorMessage(new ApiError(404, "NOT_FOUND", "No such row."), "Failed"),
    ).toBe("No such row.");
  });

  it("gives the fallback when the response had no error body", async () => {
    server.use(
      http.get("/api/v1/thing", () => HttpResponse.json(null, { status: 500 })),
    );
    const error = await customFetch("/api/v1/thing").catch((e: unknown) => e);
    expect(errorMessage(error, "Failed to load the thing.")).toBe(
      "Failed to load the thing.",
    );
  });
});
