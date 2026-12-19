import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import { invalidateEntity } from "./query-keys";

describe("invalidateEntity", () => {
  it("resolves once the active home reads have refetched", async () => {
    const client = new QueryClient();
    let reads = 0;
    let land: () => void = () => {};
    const observer = new QueryObserver(client, {
      queryKey: ["/api/v1/home/tasks"],
      queryFn: () => {
        reads += 1;
        if (reads === 1) return "first";
        return new Promise<string>((done) => (land = () => done("second")));
      },
    });
    const stop = observer.subscribe(() => {});
    await client.refetchQueries();

    let resolved = false;
    const refetch = invalidateEntity(client, "home").then(() => {
      resolved = true;
    });
    await Promise.resolve();
    expect(reads).toBe(2);
    expect(resolved).toBe(false);
    land();
    await refetch;
    expect(client.getQueryData(["/api/v1/home/tasks"])).toBe("second");
    stop();
  });
});
