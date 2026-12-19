import { describe, expect, it } from "vitest";
import { installApi } from "./home-api";

describe("the fake API", () => {
  it("answers an agent change's Undo as the server does", async () => {
    installApi();
    const reply = await fetch("/api/v1/home/changes/change-1/undo", {
      method: "POST",
    });
    expect(await reply.json()).toEqual({ undone: true });
  });
});
