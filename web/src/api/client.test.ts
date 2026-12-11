import { HttpResponse, http } from "msw";
import { describe, expect, it, vi } from "vitest";
import { server } from "@/test/server";
import { ApiError, customFetch, errorText, setOnUnauthorized } from "./client";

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

describe("errorText", () => {
  it("gives the server's message for a refusal", () => {
    expect(
      errorText(new ApiError(404, "NOT_FOUND", "No such row."), "Failed"),
    ).toBe("No such row.");
  });

  it("puts a loop in words without refs", () => {
    const loop = errorText(
      new ApiError(422, "LOOP", "That would make a loop: W-1 -> W-3"),
      "x",
    );
    expect(loop).toMatch(/^That would make a loop/);
    expect(loop).not.toMatch(/W-\d/);
  });

  it("gives the fallback for a server failure or a network error", () => {
    expect(
      errorText(new ApiError(500, "INTERNAL", "Traceback"), "Could not save"),
    ).toBe("Could not save");
    expect(errorText(new TypeError("Failed to fetch"), "Could not save")).toBe(
      "Could not save",
    );
  });

  it("gives the fallback when the response had no error body", async () => {
    server.use(
      http.get("/api/v1/thing", () => HttpResponse.json(null, { status: 400 })),
    );
    const error = await customFetch("/api/v1/thing").catch((e: unknown) => e);
    expect(errorText(error, "Failed to load the thing.")).toBe(
      "Failed to load the thing.",
    );
  });
});
